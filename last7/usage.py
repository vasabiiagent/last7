"""Interpret Claude Code statusline JSON as *measurements*.

Rules: absent is None (never zero); a reading is stale when its window has
reset or the sample is old; context tokens are the size of the current
context window, not cumulative usage; rate-limit percentages are
account-wide, so they are never attributed to one mission or session.
"""
import json
import os
import time
from pathlib import Path
from typing import Optional

from . import store
from .privacy import sanitize

STALE_AFTER_S = 600
MIN_SAMPLE_GAP_S = 30


def _num(v, lo=None, hi=None) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if v != v or v in (float("inf"), float("-inf")):
        return None
    if lo is not None and v < lo:
        return None
    if hi is not None and v > hi:
        return None
    return float(v)


def _window(rl: object, name: str) -> Optional[dict]:
    w = rl.get(name) if isinstance(rl, dict) else None
    if not isinstance(w, dict):
        return None
    pct = _num(w.get("used_percentage"), 0)
    reset = _num(w.get("resets_at"), 0)
    if pct is None and reset is None:
        return None
    return {"used_pct": pct, "resets_at": int(reset) if reset is not None else None}


def parse_statusline(payload: object, now: Optional[float] = None) -> Optional[dict]:
    """Return a measurement dict, or None if the payload is not statusline JSON."""
    if not isinstance(payload, dict) or not isinstance(payload.get("session_id"), str):
        return None
    now = time.time() if now is None else now
    cw = payload.get("context_window") if isinstance(payload.get("context_window"), dict) else {}
    cost = payload.get("cost") if isinstance(payload.get("cost"), dict) else {}
    rl = payload.get("rate_limits")
    model = payload.get("model")
    return {
        "t": round(now, 3),
        "sid": store.sid_key(payload["session_id"]),
        "version": sanitize(str(payload.get("version") or ""))[:20] or None,
        "model": sanitize(str(model.get("display_name") or ""))[:40] if isinstance(model, dict) else None,
        "five_hour": _window(rl, "five_hour"),
        "seven_day": _window(rl, "seven_day"),
        "rate_limits_present": isinstance(rl, dict),
        "context_pct": _num(cw.get("used_percentage"), 0, 100),
        "context_tokens": _num(cw.get("total_input_tokens"), 0),
        "context_size": _num(cw.get("context_window_size"), 0),
        "cost_usd": _num(cost.get("total_cost_usd"), 0),
    }


def window_state(w: Optional[dict], sample_t: float, now: float) -> str:
    """'absent' | 'stale' | 'fresh' for one rate-limit window of a sample."""
    if not w or w.get("used_pct") is None:
        return "absent"
    if w.get("resets_at") is not None and w["resets_at"] <= now:
        return "stale"
    return "stale" if now - sample_t > STALE_AFTER_S else "fresh"


def record(root: Path, m: dict) -> bool:
    """Append a sample if it changed or enough time passed. Returns True if written."""
    d = store._make(root, "usage")
    path = d / f"{m['sid']}.jsonl"
    last = (store.read_events(path) or [None])[-1]
    if last:
        same = all(last.get(k) == m.get(k) for k in
                   ("five_hour", "seven_day", "context_pct", "cost_usd"))
        if same and m["t"] - last["t"] < MIN_SAMPLE_GAP_S:
            return False
    line = json.dumps(m, separators=(",", ":")) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)
    if path.stat().st_size > store.COMPACT_BYTES:
        keep = store.read_events(path)[-300:]
        store.atomic_write(path, "".join(json.dumps(e, separators=(",", ":")) + "\n" for e in keep))
    return True


def samples(root: Path) -> list:
    """All stored samples, oldest first."""
    out = []
    for p in store.sample_files(root):
        out += store.read_events(p)
    out.sort(key=lambda s: s["t"])
    return out


def latest(root: Path) -> Optional[dict]:
    s = samples(root)
    return s[-1] if s else None


def fmt_pct(w: Optional[dict], sample_t: float, now: float) -> str:
    st = window_state(w, sample_t, now)
    if st == "absent":
        return "n/a"
    return f"{w['used_pct']:.0f}%" + (" (stale)" if st == "stale" else "")


def statusline_text(m: dict, now: Optional[float] = None) -> str:
    now = time.time() if now is None else now
    parts = [f"5h {fmt_pct(m['five_hour'], m['t'], now)}", f"7d {fmt_pct(m['seven_day'], m['t'], now)}"]
    parts.append("ctx " + (f"{m['context_pct']:.0f}%" if m["context_pct"] is not None else "n/a"))
    if m["cost_usd"] is not None:
        parts.append(f"~${m['cost_usd']:.2f}")
    return "LAST7 " + " | ".join(parts)
