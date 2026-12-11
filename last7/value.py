"""`last7 value`: a personal value receipt from LOCAL data only. Measured values, estimates and projections never mix; no savings are inferred.

Measured: optimized operations and exact original bytes (retained spill files, re-hashed), delivered bytes where the gateway recorded them, recovery reads,
and the account-wide usage readings seen. Not computed: personal token, cost or quota savings (there is no baseline for your own sessions).
Human-facing terminal output only: nothing here is ever placed in model-facing tool output. No network, no identifiers, no uploads.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

from . import store, usage

INVITE_MIN_OPS = 10
INVITE_URL = "https://vasabiiagent.github.io/last7/#early-believer"


def collect(root: Path) -> dict:
    spill = root / ".last7" / "runtime" / "spill"
    files = [f for f in spill.glob("*.txt") if f.is_file() and not f.is_symlink()] if spill.is_dir() and not spill.is_symlink() else []
    sizes, bad = [], 0
    for f in files:
        data = f.read_bytes()
        sizes.append(len(data))
        bad += hashlib.sha256(data).hexdigest()[:24] != f.stem
    try:
        ev = store.all_events(root)
    except (OSError, store.StoreError):
        ev = []
    gw = [e for e in ev if e.get("opt") == "gateway"]
    try:
        smp = [s for s in usage.samples(root) if isinstance(s, dict)]
    except (OSError, store.StoreError):
        smp = []
    five = [(s["t"], s["five_hour"]["used_pct"]) for s in smp if isinstance(s.get("five_hour"), dict) and isinstance(s["five_hour"].get("used_pct"), (int, float))]
    return {"measured": {"optimized_operations_with_retained_original": len(files), "original_bytes_retained": sum(sizes),
                         "recovery_integrity": {"checked": len(files), "failed": bad},
                         "gateway_results_recorded": len(gw), "delivered_bytes_of_recorded_gateway_results": sum(e.get("out", 0) for e in gw if isinstance(e.get("out"), int)),
                         "recovery_reads": sum(1 for e in ev if e.get("rec")),
                         "observed_five_hour_readings": {"count": len(five), "first_pct": five[0][1] if five else None, "last_pct": five[-1][1] if five else None,
                                                         "note": "account-wide, not attributable to LAST7"}},
            "ai_requests_made_by_the_optimizer": 0,
            "estimates": "none",
            "projections": "none",
            "not_computed": "personal token, cost or quota savings: no baseline exists for your own sessions (see docs/ECONOMICS.md for the controlled benchmark)"}


def _state_file() -> Path:
    return Path(os.environ.get("LAST7_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".config", "last7")) / "invite.json"


def _state() -> dict:
    try:
        d = json.loads(_state_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    try:
        f = _state_file(); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass


def invitation(rep: dict, stream) -> list:
    """At most ONE optional line, only after demonstrated value, only on an interactive terminal, never after dismissal or an installed receipt."""
    from . import believer
    m = rep["measured"]
    st = _state()
    if (m["optimized_operations_with_retained_original"] < INVITE_MIN_OPS or m["recovery_integrity"]["failed"] or st.get("shown") or st.get("dismissed")
            or os.environ.get("CI") or not getattr(stream, "isatty", lambda: False)() or believer.load()):
        return []
    _save({**st, "shown": True})
    return [f"Optional, once: if LAST7 earns its place, the $5 one-time Early Believer Edition is a receipt and a badge; every feature is already yours. {INVITE_URL}   Hide for good: `last7 value --dismiss-invite`"]


def run(argv) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="last7 value", description="Personal value receipt from local data (measured only).")
    p.add_argument("--path", default=".")
    p.add_argument("--json", action="store_true")
    p.add_argument("--dismiss-invite", action="store_true", help="permanently hide the single optional purchase invitation")
    a = p.parse_args(argv)
    if a.dismiss_invite:
        _save({**_state(), "dismissed": True})
        print("Invitation hidden permanently.")
        return 0
    root = Path(a.path).expanduser().resolve()
    rep = collect(root)
    if a.json:
        print(json.dumps(rep, indent=1))
        return 0
    from . import believer
    m = rep["measured"]
    b = believer.badge_line()
    print(b or "LAST7 value receipt (local; nothing leaves this machine)")
    print("\nMEASURED")
    print(f"  optimized operations with a retained original : {m['optimized_operations_with_retained_original']} (spill files expire after 7 days)")
    print(f"  original output bytes retained                : {m['original_bytes_retained']:,}")
    print(f"  exact recovery integrity (re-hashed)          : {m['recovery_integrity']['checked'] - m['recovery_integrity']['failed']}/{m['recovery_integrity']['checked']} intact")
    print(f"  gateway results recorded / delivered bytes    : {m['gateway_results_recorded']} / {m['delivered_bytes_of_recorded_gateway_results']:,}")
    print(f"  recovery reads                                : {m['recovery_reads']}")
    o = m["observed_five_hour_readings"]
    print(f"  usage readings seen (5-hour, account-wide)    : {o['count']}" + (f", first {o['first_pct']}% last {o['last_pct']}%" if o["count"] else ""))
    print(f"  additional AI requests made by LAST7          : {rep['ai_requests_made_by_the_optimizer']}")
    print("\nESTIMATES: none.   PROJECTIONS: none.")
    print("NOT COMPUTED: " + rep["not_computed"])
    for line in invitation(rep, sys.stdout):
        print("\n" + line)
    return 0
