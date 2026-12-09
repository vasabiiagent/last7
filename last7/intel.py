"""Intelligence status: deterministic health classification and next actions.

Pure local computation over measurements LAST7 already retains (statusline
samples, tool-event fingerprints). No AI requests, no network. Missing, stale
or malformed observations are never treated as healthy: they yield UNKNOWN.
"""
import os
import sys
import time
from pathlib import Path
from typing import Optional

from . import checkpoint, store, ui, usage, waste
from .handoff import clean
from .receipt import _iso

HEALTHY, CAUTION, CRITICAL, UNKNOWN = "HEALTHY", "CAUTION", "CRITICAL", "UNKNOWN"
_RANK = {HEALTHY: 0, CAUTION: 1, CRITICAL: 2}

# Percent remaining at or below these values; context percent used at or above.
DEFAULTS = {"quota_caution": 30.0, "quota_critical": 10.0,
            "context_caution": 60.0, "context_critical": 85.0}


def thresholds(overrides: Optional[dict] = None) -> dict:
    """Defaults, then LAST7_<NAME> environment values, then explicit overrides."""
    out = dict(DEFAULTS)
    for key in DEFAULTS:
        raw = os.environ.get("LAST7_" + key.upper())
        try:
            value = float(raw) if raw is not None else None
        except ValueError:
            value = None
        if value is not None and 0 <= value <= 100:
            out[key] = value
    for key, value in (overrides or {}).items():
        if key in out and usage._num(value, 0, 100) is not None:
            out[key] = float(value)
    return out


def _valid(sample: object) -> Optional[dict]:
    """A sample whose fields are all well-typed, else None (malformed)."""
    if not isinstance(sample, dict) or usage._num(sample.get("t"), 0) is None:
        return None
    for key in ("five_hour", "seven_day"):
        w = sample.get(key)
        if w is None:
            continue
        if not isinstance(w, dict):
            return None
        for field in ("used_pct", "resets_at"):
            if w.get(field) is not None and usage._num(w[field], 0) is None:
                return None
    if sample.get("context_pct") is not None and usage._num(sample["context_pct"], 0, 100) is None:
        return None
    return sample


def collect(root: Path) -> dict:
    """Read retained local observations. Never raises on bad stored data."""
    sample, malformed = None, 0
    try:
        files = store.sample_files(root)
        rows = [s for p in files for s in store.read_events(p)]
        good = [s for s in rows if _valid(s)]
        malformed = len(rows) - len(good)
        sample = max(good, key=lambda s: s["t"]) if good else None
        events = store.all_events(root)
    except (OSError, store.StoreError):
        events = []
    sessions: dict = {}
    for e in events:
        sessions.setdefault(e.get("sid"), []).append(e)
    findings = [f for rec in sessions.values() for f in waste.analyze(rec)]
    try:
        cps, _ = checkpoint.list_all(root)
        n_cp = len(cps)
    except (checkpoint.CheckpointError, OSError):
        n_cp = None
    return {"sample": sample, "malformed": malformed, "findings": findings,
            "tool_calls": waste.totals(events)["tool_calls"], "checkpoints": n_cp, "demo": False}


def _quota(sample: Optional[dict], key: str, now: float) -> dict:
    w = (sample or {}).get(key)
    state = usage.window_state(w, sample["t"], now) if sample else "absent"
    used = w.get("used_pct") if state != "absent" else None
    return {"state": state, "used": used, "left": None if used is None else max(0.0, 100 - used),
            "resets_at": (w or {}).get("resets_at")}


def evaluate(data: dict, now: Optional[float] = None, limits: Optional[dict] = None) -> dict:
    """Classify health and derive recommendations. Pure function of `data`."""
    now = time.time() if now is None else now
    th = thresholds(limits)
    sample = _valid(data.get("sample"))
    five, week = _quota(sample, "five_hour", now), _quota(sample, "seven_day", now)
    ctx_state = "absent"
    ctx = sample.get("context_pct") if sample else None
    if ctx is not None:
        ctx_state = "stale" if now - sample["t"] > usage.STALE_AFTER_S else "fresh"
    levels, recs = [], []

    def quota_rule(name: str, q: dict) -> None:
        if q["state"] != "fresh":
            return
        reset = ""
        if q["resets_at"] is not None:
            try:
                reset = f" Resets {_iso(q['resets_at'])}."
            except (ValueError, OverflowError, OSError):
                pass
        if q["left"] <= th["quota_critical"]:
            levels.append(CRITICAL)
            recs.append((CRITICAL, f"{name} quota is critically low ({q['left']:g}% remaining).",
                         "A large task may be cut off before it finishes.",
                         f"Run `last7 preserve` to save progress, and defer large tasks.{reset}"))
        elif q["left"] <= th["quota_caution"]:
            levels.append(CAUTION)
            recs.append((CAUTION, f"{name} quota is running low ({q['left']:g}% remaining).",
                         "Remaining headroom limits how much work fits before the reset.",
                         f"Prefer small, focused tasks; run `last7 preserve` before large ones.{reset}"))
        else:
            levels.append(HEALTHY)

    quota_rule("5-hour", five)
    quota_rule("Weekly", week)
    if ctx_state == "fresh":
        if ctx >= th["context_critical"]:
            levels.append(CRITICAL)
            recs.append((CRITICAL, f"Context window is {ctx:g}% used.",
                         "The session is close to its limit and may compact or lose detail.",
                         "Run `last7 preserve`, start a fresh session, then `last7 continue`."))
        elif ctx >= th["context_caution"]:
            levels.append(CAUTION)
            recs.append((CAUTION, f"Context window is {ctx:g}% used.",
                         "Less room remains for large files and long outputs.",
                         "Finish the current step, then consider `last7 preserve` and a fresh session."))
        else:
            levels.append(HEALTHY)

    for f in data.get("findings") or []:
        n = f["count"]
        if f["kind"] == "repeated_failure":
            levels.append(CAUTION)
            recs.append((CAUTION, f"An identical call failed {n} times with no edit in between.",
                         "Retrying the same call without a change is unlikely to succeed.",
                         "Read the error and change the approach before retrying."))
        elif f["kind"] == "repeated_read":
            levels.append(CAUTION)
            recs.append((CAUTION, f"The same file was read {n} times with no observed change.",
                         "Re-reads add context without new information (suspected, not confirmed).",
                         "Reuse what was already read; note key findings with `last7 preserve`."))
        elif f["kind"] in ("repeated_operation", "excessive_retries"):
            levels.append(CAUTION)
            recs.append((CAUTION, waste.describe(f).capitalize() + ".",
                         "This pattern can indicate an execution loop.",
                         "Check whether the agent is looping; redirect it if so."))

    fresh_measured = any(q["state"] == "fresh" for q in (five, week)) or ctx_state == "fresh"
    if not levels:
        state = UNKNOWN
    else:
        state = max(levels, key=lambda lv: _RANK[lv])
    if not fresh_measured:
        if sample is None:
            recs.append((UNKNOWN, "No usage observation is available.",
                         "Without a measurement LAST7 cannot judge quota or context.",
                         "Run `last7 init` to record Claude Code usage locally (or try `last7 status --demo`)."))
        else:
            recs.append((UNKNOWN, "The latest usage observation is stale.",
                         "Old readings do not describe the current state.",
                         "Keep Claude Code running with the LAST7 statusline for a fresh reading."))
    elif state == HEALTHY:
        recs.append((HEALTHY, "Quota and context look sufficient.", "No pressure observed.",
                     "No action needed."))
    recs.sort(key=lambda r: -_RANK.get(r[0], -1))
    return {"state": state, "five": five, "week": week, "context": ctx, "context_state": ctx_state,
            "recommendations": recs, "sample": sample, "thresholds": th}


def _age(sample: Optional[dict], now: float) -> str:
    if not sample:
        return "unavailable (no observation)"
    secs = max(0, int(now - sample["t"]))
    text = f"{secs}s" if secs < 120 else f"{secs // 60}m" if secs < 7200 else f"{secs // 3600}h"
    return f"observed {text} ago" + (" [stale]" if secs > usage.STALE_AFTER_S else " [fresh]")


def _quota_line(label: str, q: dict, plain: bool) -> list:
    if q["state"] == "absent":
        return [f"{label:<9}unavailable (not reported by the agent)"]
    bar = "" if plain or q["state"] != "fresh" else ui.meter(q["used"]) + " "
    tag = "[measured, account-wide]" if q["state"] == "fresh" else "[stale, not current]"
    out = [f"{label:<9}{bar}{q['used']:g}% used / {q['left']:g}% left {tag}"]
    if q["resets_at"] is not None:
        try:
            out.append(f"{'':<9}resets {_iso(q['resets_at'])}")
        except (ValueError, OverflowError, OSError):
            pass
    return out


def render(data: dict, now: Optional[float] = None, *, plain: bool = False, stream=None) -> str:
    now = time.time() if now is None else now
    r = evaluate(data, now)
    sample = r["sample"]
    style = {HEALTHY: "ok", CAUTION: "warn", CRITICAL: "fail", UNKNOWN: "dim"}[r["state"]]
    out = [ui.banner(stream).split("\n")[0]]
    out += ["Limited Usage. Unlimited Ambition.", "Make every token count.", ""]
    if data.get("demo"):
        out += [ui.paint("DEMO DATA: synthetic fixture, not your usage.", "warn", stream), ""]
    out.append("Status   " + ui.paint(r["state"], style, stream))
    model = clean(sample.get("model") or "", 40) if sample else ""
    out.append("Agent    " + (f"Claude Code{' / ' + model if model else ''} [from statusline]"
                              if sample else "not detected (no Claude Code observation)"))
    out.append("Codex    unavailable (no verified local usage source)")
    out += _quota_line("5-hour", r["five"], plain) + _quota_line("Weekly", r["week"], plain)
    if r["context_state"] == "absent":
        out.append(f"{'Context':<9}unavailable")
    else:
        stale = "" if r["context_state"] == "fresh" else " [stale, not current]"
        out.append(f"{'Context':<9}{r['context']:g}% used [measured, session]{stale}")
    out.append(f"{'Data':<9}{_age(sample, now)}")
    cost = sample.get("cost_usd") if sample else None
    if cost is not None:
        out.append(f"{'Cost':<9}~${cost:.2f} [estimated, session]")
    n_rep = sum(f["count"] - 1 for f in data.get("findings") or []
                if f["kind"] in ("repeated_read", "repeated_operation", "repeated_failure"))
    out.append(f"{'Repeats':<9}" + (f"{n_rep} extra repeated operation(s) [historical, observed]"
                                    if data.get("tool_calls") else "no tool events recorded"))
    if data.get("malformed"):
        out.append(f"{'Skipped':<9}{data['malformed']} malformed observation(s) ignored")
    out.append("")
    for level, what, why, nxt in r["recommendations"][:4]:
        out += [f"Observation:    {what}", f"Why it matters: {why}", f"Next:           {nxt}", ""]
    out.append("Details: last7 live | last7 preserve | last7 continue | last7 share")
    return ui.wrap(out, 79)


def run(argv: list) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="last7 status", description="Intelligence status and next action.")
    p.add_argument("--path", default=".")
    p.add_argument("--demo", action="store_true", help="show synthetic demo data")
    p.add_argument("--plain", action="store_true", help="no meters")
    a = p.parse_args(argv)
    now = None
    if a.demo:
        from . import demo
        _, live, _ = demo.fixture()
        now = demo.NOW
        data = {"sample": live["sample"], "malformed": 0, "tool_calls": live["operations"]["tool_calls"],
                "findings": [{"kind": "repeated_read", "level": "suspected", "count": 5,
                              "key": "repeated_read:demo", "scope": ""}],
                "checkpoints": 0, "demo": True}
    else:
        root = Path(a.path).expanduser()
        if not root.is_dir():
            print(f"error: not a directory: {a.path}", file=sys.stderr)
            return 2
        data = collect(root.resolve())
    print(render(data, now, plain=a.plain or not ui.terminal_enabled()))
    return 0
