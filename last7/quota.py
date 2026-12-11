"""Quota intelligence: awareness, rate and forecast of the account's 5-hour and weekly Claude Code limits, from measurements LAST7 already stores.

Data source: the statusline payload (`rate_limits.five_hour|seven_day.used_percentage` and `resets_at`, interactive sessions), as retained by
last7.usage. Nothing is fetched, nothing is guessed: a value that cannot be established is UNKNOWN or UNMEASURABLE. Percentages are account-wide
(other sessions, devices and clients count too), so a rate here is the ACCOUNT's consumption, never the effect of any LAST7 setting; token
reduction is never converted into quota savings. Recommendations are text only: LAST7 does not change models, effort, permissions or tasks.
"""
import json
import sys
import time
from pathlib import Path
from typing import Optional

from . import intel, reduce, store, usage

MIN_STEPS = 3             # a delta must span this many resolution steps to count (same rule as the benchmark quota gate)
MIN_SPAN_S = 600          # and at least this much time
LOOKBACK_S = 3 * 3600     # only the recent past describes the current rate
LARGE_OUTPUT_MIN = 3      # large Bash results before an efficiency option is mentioned
KEYS = {"five_hour": "5-hour", "seven_day": "weekly"}


def resolution(samples: list, key: str) -> float:
    """Whole percent unless a stored reading is fractional (then 0.1); this is the quantization step, assumed, not reported by the host."""
    vals = [s[key]["used_pct"] for s in samples if isinstance(s.get(key), dict) and s[key].get("used_pct") is not None]
    return 1.0 if all(float(v).is_integer() for v in vals) else 0.1


def _points(samples: list, key: str) -> list:
    return sorted((s["t"], s[key]["used_pct"], s[key].get("resets_at"), s.get("sid")) for s in samples
                  if isinstance(s.get(key), dict) and s[key].get("used_pct") is not None and isinstance(s.get("t"), (int, float)))


def view(samples: list, key: str, now: float) -> dict:
    """Current reading of one window: state fresh|stale|reset|absent, used and remaining as intervals (quantization), time to reset."""
    pts = _points(samples, key)
    if not pts:
        return {"window": key, "state": "absent", "reason": "no rate-limit reading has been recorded"}
    t, used, reset, _ = pts[-1]
    w = {"used_pct": used, "resets_at": reset}
    state = usage.window_state(w, t, now)
    if state == "stale" and reset is not None and reset <= now:
        state = "reset"     # the window ended after the last reading: the new window's use is unknown (not zero)
    res = resolution(samples, key)
    out = {"window": key, "state": state, "sample_age_s": round(now - t, 1), "resets_at": reset, "resolution_pts": res,
           "seconds_to_reset": None if reset is None or reset <= now else round(reset - now)}
    if state in ("fresh", "stale"):
        lo, hi = max(0.0, used - res), min(100.0, used + res)
        out.update({"used_pct": used, "remaining_pct": [round(100 - hi, 2), round(100 - lo, 2)]})
    return out


def rate(samples: list, key: str, now: float) -> dict:
    """Consumption rate (points/hour) over the current window, as an interval; UNMEASURABLE unless the delta is trustworthy."""
    pts = _points(samples, key)
    if not pts:
        return {"verdict": "UNMEASURABLE", "reasons": ["no readings"]}
    reset = pts[-1][2]
    cur = [p for p in pts if p[2] == reset and p[0] >= now - LOOKBACK_S]
    res = resolution(samples, key)
    reasons = []
    if reset is not None and reset <= now:
        reasons.append("window has reset since the last reading")
    if len(cur) < 2:
        reasons.append("fewer than two readings in the current window")
    else:
        (t0, u0, _, _), (t1, u1, _, _) = cur[0], cur[-1]
        span, delta = t1 - t0, u1 - u0
        if any(b[1] < a[1] for a, b in zip(cur, cur[1:])):
            reasons.append("utilization decreased inside one window (another reporter or clock/identity change)")
        if span < MIN_SPAN_S:
            reasons.append(f"readings span {span:.0f}s (< {MIN_SPAN_S}s)")
        if delta < MIN_STEPS * res:
            reasons.append(f"delta {delta:g} pts is below {MIN_STEPS} resolution steps ({res:g} pt each)")
    if reasons:
        return {"verdict": "UNMEASURABLE", "reasons": reasons}
    sids = {p[3] for p in cur}
    env = max((b[1] - a[1] + 2 * res) / (b[0] - a[0]) * 3600 for i, a in enumerate(cur) for b in cur[i + 1:] if b[0] - a[0] >= MIN_SPAN_S)
    return {"verdict": "MEASURED", "pts_per_hour": [round(max(0.0, delta - 2 * res) / span * 3600, 3), round((delta + 2 * res) / span * 3600, 3)],
            "burst_envelope_pts_per_hour": round(env, 3),
            "span_s": round(span), "delta_pts": delta, "readings": len(cur), "last7_sessions_seen": len(sids),
            "attribution": "account-wide: other sessions, devices and clients are not observable, so this is not LAST7's consumption"}


def forecast(v: dict, r: dict) -> dict:
    """Run-out versus reset. Use is bursty and a quantization-only interval was measured to be badly calibrated (see evidence), so:
    LASTS_UNTIL_RESET only if even the highest rate seen in this window would not exhaust it; AT_RISK if the recent mean rate would (bursts or idle
    time can change that); UNCERTAIN otherwise; UNKNOWN when the inputs are not reliable. A stronger burst than any seen is always possible."""
    if v.get("state") != "fresh":
        return {"verdict": "UNKNOWN", "reason": f"window reading is {v.get('state')}"}
    if r.get("verdict") != "MEASURED":
        return {"verdict": "UNKNOWN", "reason": "rate " + "; ".join(r.get("reasons", ["unmeasurable"]))}
    if v["seconds_to_reset"] is None:
        return {"verdict": "UNKNOWN", "reason": "reset time unknown"}
    rem_lo, rem_hi = v["remaining_pct"]
    rate_lo, rate_hi = r["pts_per_hour"]
    env = r["burst_envelope_pts_per_hour"]
    h_floor = rem_lo / env if env > 0 else float("inf")
    h_mean_hi = rem_hi / rate_lo if rate_lo > 0 else float("inf")
    reset_h = v["seconds_to_reset"] / 3600
    verdict = "LASTS_UNTIL_RESET" if h_floor > reset_h else "AT_RISK" if h_mean_hi < reset_h else "UNCERTAIN"
    return {"verdict": verdict, "hours_to_exhaustion_if_burst_rate": None if h_floor == float("inf") else round(h_floor, 2),
            "hours_to_exhaustion_at_mean_rate": [round(rem_lo / rate_hi, 2) if rate_hi > 0 else None, None if h_mean_hi == float("inf") else round(h_mean_hi, 2)],
            "hours_to_reset": round(reset_h, 2), "assumption": "recent account-wide rates persist; a stronger burst than any seen, or idle time, changes this"}


def large_outputs(events: list) -> dict:
    big = [e.get("out", 0) for e in events if e.get("ev") == "tool" and e.get("tool") == "Bash" and isinstance(e.get("out"), int) and e["out"] >= reduce.MIN_CHARS]
    return {"count": len(big), "bytes": sum(big)}


def report(samples: list, events: list, now: Optional[float] = None) -> dict:
    now = time.time() if now is None else now
    out = {"windows": {}, "recommendations": []}
    for key in KEYS:
        v = view(samples, key, now)
        r = rate(samples, key, now)
        out["windows"][key] = {"view": v, "rate": r, "forecast": forecast(v, r)}
    th = intel.thresholds()
    for key, name in KEYS.items():
        w = out["windows"][key]
        left = w["view"].get("remaining_pct")
        if w["forecast"]["verdict"] == "AT_RISK" or (left and left[1] <= th["quota_critical"]):
            out["recommendations"].append(f"{name} window may run out before it resets: run `last7 preserve` before large work and defer large tasks. "
                                          "LAST7 never changes your model, effort, permissions or task.")
    big = large_outputs(events)
    if big["count"] >= LARGE_OUTPUT_MIN:
        out["recommendations"].append(f"{big['count']} Bash results of {reduce.MIN_CHARS}+ chars ({big['bytes'] // 1024} KB) were recorded: opt-in `last7 guard install --claude --reduce` "
                                      "(add `--gateway` for git diff/log and pytest) can shrink what the model reads. Effect on quota: UNMEASURED; fewer tokens is not proven fewer quota points.")
    out["limits"] = ["percentages are account-wide and quantized", "UNKNOWN/UNMEASURABLE means no reliable value exists; none is invented"]
    return out


def budget(rep: dict, pts_per_task: Optional[float]) -> dict:
    """How much of each window is left and, only if the USER supplies a per-task cost in points, how many such tasks fit. LAST7 has no
    measured per-task quota cost (UNMEASURABLE), so it never supplies one."""
    out = {}
    for key, name in KEYS.items():
        v = rep["windows"][key]["view"]
        if "remaining_pct" not in v or v["state"] != "fresh":
            out[key] = {"verdict": "UNKNOWN", "reason": f"window reading is {v['state']}"}
            continue
        lo, hi = v["remaining_pct"]
        o = {"verdict": "OK", "remaining_pct": [lo, hi], "resets_in_h": None if v["seconds_to_reset"] is None else round(v["seconds_to_reset"] / 3600, 2)}
        o["tasks_that_fit"] = None if not pts_per_task or pts_per_task <= 0 else [int(lo // pts_per_task), int(hi // pts_per_task)]
        o["note"] = "per-task quota cost is user-supplied" if pts_per_task else "per-task quota cost is UNMEASURED; pass --pts-per-task from your own observations"
        out[key] = o
    return out


def render(rep: dict) -> str:
    lines = []
    for key, name in KEYS.items():
        w = rep["windows"][key]
        v, r, f = w["view"], w["rate"], w["forecast"]
        if v["state"] == "absent":
            lines.append(f"{name}: UNKNOWN ({v['reason']})")
            continue
        used = f"{v['used_pct']:g}% used (remaining {v['remaining_pct'][0]:g}-{v['remaining_pct'][1]:g}%)" if "used_pct" in v else "used: UNKNOWN (window reset since the last reading)"
        lines.append(f"{name}: {used} [{v['state']}, reading {v['sample_age_s']:.0f}s old]" + (f", resets in {v['seconds_to_reset'] / 3600:.1f} h" if v["seconds_to_reset"] else ""))
        lines.append("   rate: " + (f"{r['pts_per_hour'][0]:g}-{r['pts_per_hour'][1]:g} pts/h (account-wide)" if r["verdict"] == "MEASURED" else "UNMEASURABLE - " + "; ".join(r["reasons"])))
        lines.append("   forecast: " + (f["verdict"] + (f", reset in {f['hours_to_reset']:g} h; run-out at the mean rate in {f['hours_to_exhaustion_at_mean_rate'][0]}-{f['hours_to_exhaustion_at_mean_rate'][1] if f['hours_to_exhaustion_at_mean_rate'][1] is not None else 'inf'} h, at the highest rate seen in {f['hours_to_exhaustion_if_burst_rate'] if f['hours_to_exhaustion_if_burst_rate'] is not None else 'inf'} h" if f["verdict"] != "UNKNOWN" else f" - {f['reason']}")))
    lines += ["", *[f"- {x}" for x in rep["recommendations"]]]
    return "\n".join(lines)


WINDOW_S = {"five_hour": 5 * 3600, "seven_day": 7 * 86400}
OUTCOMES = ("success", "failure")


def validate_statusline(samples: list) -> dict:
    """Do stored statusline readings behave as documented? Units, time, reset semantics; what could not be checked is said so."""
    out = {"readings": len(samples), "windows": {}}
    for key, span in WINDOW_S.items():
        pts = _points(samples, key)
        checks = {"readings": len(pts),
                  "percent_in_0_100": sum(1 for _, u, _, _ in pts if 0 <= u <= 100),
                  "whole_numbers": sum(1 for _, u, _, _ in pts if float(u).is_integer()),
                  "reset_after_reading": sum(1 for t, _, r, _ in pts if r is not None and r > t),
                  "reset_within_window_length": sum(1 for t, _, r, _ in pts if r is not None and 0 < r - t <= span + 60),
                  "monotone_within_window": all(b[1] >= a[1] for a, b in zip(pts, pts[1:]) if a[2] == b[2])}
        resets = sorted({p[2] for p in pts if p[2] is not None})
        checks["distinct_resets"] = len(resets)
        checks["weekly_reset_spacing_ok"] = None if key != "seven_day" or len(resets) < 2 else all((b - a) % 604800 == 0 for a, b in zip(resets, resets[1:]))
        checks["not_checked"] = ([] if len(resets) >= 2 else ["behaviour across a reset (needs readings from two windows)"]) + ["unit scale against an independent source", "other clients' usage"]
        checks["reliable_for_use"] = bool(pts) and checks["percent_in_0_100"] == len(pts) and checks["reset_after_reading"] == len(pts) and checks["reset_within_window_length"] == len(pts)
        out["windows"][key] = checks
    return out


def _outcomes(root: Path) -> dict:
    out = {}
    try:
        for e in store.read_events(store.runtime_dir(root) / "quota-outcomes.jsonl"):
            if isinstance(e, dict) and e.get("outcome") in OUTCOMES and isinstance(e.get("sid"), str):
                out[e["sid"]] = e["outcome"]
    except (OSError, store.StoreError):
        pass
    return out


def session_evidence(samples: list, events: list, outcomes: dict) -> list:
    """One OBSERVATIONAL record per session: quota readings first/last, optimizer engagement, recovery reads, duration. Numbers and hashes only.
    Account-wide quota changes are never attributed to LAST7 or to the session: other sessions' readings are counted and other clients cannot be excluded."""
    by_sid = {}
    for sm in samples:
        by_sid.setdefault(sm.get("sid"), []).append(sm)
    recs = []
    for sid, rows in sorted(by_sid.items(), key=lambda kv: kv[1][0]["t"]):
        rows.sort(key=lambda x: x["t"])
        t0, t1 = rows[0]["t"], rows[-1]["t"]
        ev = [e for e in events if e.get("sid") == sid]
        rec = {"session": sid, "evidence_class": "observational", "readings": len(rows), "first_reading_t": t0, "last_reading_t": t1, "observed_span_s": round(t1 - t0)}
        for key in WINDOW_S:
            pts = _points(rows, key)
            res = resolution(samples, key)
            if len(pts) < 2:
                rec[key] = {"verdict": "UNMEASURABLE", "reason": "fewer than two readings in this session"}
                continue
            same = pts[0][2] == pts[-1][2]
            d = pts[-1][1] - pts[0][1]
            rec[key] = {"before_pct": pts[0][1], "after_pct": pts[-1][1], "delta_pts": d if same else None, "delta_uncertainty_pts": 2 * res, "same_window": same,
                        "verdict": "OBSERVED_ACCOUNT_WIDE" if same else "UNMEASURABLE", **({} if same else {"reason": "window reset during the session"})}
        rec["cost_estimate_usd"] = rows[-1].get("cost_usd")
        rec["provider_tokens"] = "UNKNOWN (the statusline does not report cumulative provider tokens)"
        rec["session_duration_ms"] = rows[-1].get("session_duration_ms")
        rec["tool_calls"] = sum(1 for e in ev if e.get("ev") in ("tool", "fail"))
        rec["optimizer_engagement"] = {"gateway_results": sum(1 for e in ev if e.get("opt") == "gateway"), "reducer_results": sum(1 for e in ev if e.get("opt") == "reducer"),
                                       "large_bash_outputs": sum(1 for e in ev if e.get("tool") == "Bash" and isinstance(e.get("out"), int) and e["out"] >= reduce.MIN_CHARS)}
        rec["recovery_reads"] = sum(1 for e in ev if e.get("rec")) if ev else "UNKNOWN (no tool events recorded for this session)"
        rec["task_outcome"] = outcomes.get(sid, "UNKNOWN (record one with `last7 quota outcome success|failure`)")
        others = sum(1 for o, orows in by_sid.items() if o != sid and orows[0]["t"] <= t1 and orows[-1]["t"] >= t0)
        rec["concurrency"] = {"other_sessions_with_overlapping_readings": others, "other_clients_and_devices": "not observable"}
        rec["models"] = sorted({r["model"] for r in rows if r.get("model")})
        rec["window_resets_during_session"] = [k for k in WINDOW_S if isinstance(rec.get(k), dict) and rec[k].get("same_window") is False]
        rec["eligible_for_controlled_comparison"] = (len(rec["models"]) == 1 and not rec["window_resets_during_session"] and others == 0
                                                     and rec["task_outcome"] in OUTCOMES and len(rows) >= 2)
        rec["quota_delta_attributable_to_session_or_last7"] = False
        rec["attribution_note"] = "account-wide percentages: concurrent activity cannot be excluded, so no quota change is attributed to this session or to any LAST7 setting"
        recs.append(rec)
    return recs


def export(root: Path) -> dict:
    samples = [s for s in usage.samples(root) if intel._valid(s)]
    try:
        events = store.all_events(root)
    except (OSError, store.StoreError):
        events = []
    recs = session_evidence(samples, events, _outcomes(root))
    return {"schema": 2, "evidence_class": "observational", "records": recs, "statusline_validation": validate_statusline(samples),
            "consistency": {"sessions": len(recs), "models": sorted({m for r in recs for m in r["models"]}),
                            "eligible_for_controlled_comparison": sum(1 for r in recs if r["eligible_for_controlled_comparison"]),
                            "with_window_reset": sum(1 for r in recs if r["window_resets_during_session"]),
                            "note": "eligibility is necessary, not sufficient: a controlled comparison also needs randomized arm order and an idle account (benchmarks/evidence/mission-14-3-5/weekly-protocol.md)"},
            "review": "inspect this file before sharing; nothing is uploaded and no network call is made",
            "controlled_evidence": "kept separately (benchmarks/evidence); never merged with observational records",
            "privacy": "hashed session ids, counts, percentages and times only: no prompts, code, paths or credentials",
            "never": "subscription savings are not inferred from token reduction or from these records"}


def run(argv: list) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="last7 quota", description="5-hour and weekly quota awareness, rate and forecast (local; UNKNOWN when unmeasured). "
                                "Actions: (none) show | apex (profile + measured/estimated/projected capacity) | validate | budget [--pts-per-task N] | outcome success|failure | evidence [--export FILE]")
    p.add_argument("action", nargs="?", default="show", choices=("show", "validate", "outcome", "evidence", "budget", "apex"))
    p.add_argument("value", nargs="?")
    p.add_argument("--path", default=".")
    p.add_argument("--json", action="store_true")
    p.add_argument("--export")
    p.add_argument("--pts-per-task", type=float)
    a = p.parse_args(argv)
    root = Path(a.path).expanduser()
    if not root.is_dir():
        print(f"error: not a directory: {a.path}", file=sys.stderr)
        return 2
    root = root.resolve()
    try:
        samples = [s for s in usage.samples(root) if intel._valid(s)]
        events = store.all_events(root)
    except (OSError, store.StoreError):
        samples, events = [], []
    if a.action == "validate":
        print(json.dumps(validate_statusline(samples), indent=1))
        return 0
    if a.action == "outcome":
        if a.value not in OUTCOMES or not samples:
            print("error: usage: last7 quota outcome success|failure (needs at least one recorded statusline reading)", file=sys.stderr)
            return 2
        sid = max(samples, key=lambda s: s["t"])["sid"]
        store.append_line(store._make(root) / "quota-outcomes.jsonl", json.dumps({"t": round(time.time(), 3), "sid": sid, "outcome": a.value}) + "\n")
        print(f"recorded outcome '{a.value}' for the latest session")
        return 0
    if a.action == "evidence":
        ev = export(root)
        if a.export:
            Path(a.export).write_text(json.dumps(ev, indent=1))
            print(f"wrote {len(ev['records'])} observational record(s) to {a.export}")
        else:
            print(json.dumps(ev, indent=1))
        return 0
    rep = report(samples, events)
    if a.action == "apex":
        from . import apex
        res = {"profile": apex.profile(rep, usage.latest(root), intel.thresholds()), "capacity": apex.capacity(rep)}
        print(json.dumps(res, indent=1))
        return 0
    if a.action == "budget":
        print(json.dumps(budget(rep, a.pts_per_task), indent=1))
        return 0
    print(json.dumps(rep, indent=1) if a.json else render(rep))
    return 0
