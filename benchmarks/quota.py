"""Subscription quota observation, neutral across benchmark arms. Never inferred from tokens or cost.

Two documented sources, both recorded identically for every arm:
  * stream `rate_limit_event` messages from `claude --print --output-format stream-json` (used by the runner);
  * the statusline payload fields rate_limits.five_hour.used_percentage / seven_day.used_percentage and their reset
    timestamps (interactive sessions only; `statusline` below is a project-local collector, never a global setting).

  echo '{...statusline json...}' | python3 -m benchmarks.quota statusline OUT.jsonl
"""
import json
import sys
import time

WINDOWS = ("five_hour", "seven_day")
MIN_STEPS = 3   # a delta must span at least this many resolution steps to count as a measurement


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def observe(events):
    """Newest `rate_limit_event` windows in a stream, as {window: {utilization, resets_at}}; missing data stays None."""
    out = {w: {"utilization": None, "resets_at": None} for w in WINDOWS}
    n = 0
    for e in events:
        if not (isinstance(e, dict) and e.get("type") == "rate_limit_event" and isinstance(e.get("rate_limit_info"), dict)):
            continue
        n += 1
        wins = e["rate_limit_info"].get("unifiedWindows")
        for w in WINDOWS:
            d = wins.get(w) if isinstance(wins, dict) else None
            if isinstance(d, dict):
                out[w] = {"utilization": _num(d.get("utilization")), "resets_at": _num(d.get("resetsAt"))}
    # every event's raw readings in stream order (raw floats, no rounding), so a session can show a before/after pair when the host emitted two
    seq = []
    for e in events:
        if isinstance(e, dict) and e.get("type") == "rate_limit_event" and isinstance(e.get("rate_limit_info"), dict):
            w = e["rate_limit_info"].get("unifiedWindows")
            seq.append({k: ({"utilization": _num(w[k].get("utilization")), "resets_at": _num(w[k].get("resetsAt")), "status": w[k].get("status") if isinstance(w[k].get("status"), str) else None}
                            if isinstance(w, dict) and isinstance(w.get(k), dict) else None) for k in WINDOWS})
    return {"source": "stream rate_limit_event", "events": n, "sequence": seq[:20],
            "unit_note": "host schema: utilization is the fraction of the window used (usually 0-1), resetsAt epoch seconds; emitted when rate limit info changes", **out}


def statusline_record(payload, now=None):
    """One collector row from a statusline payload using only documented fields; absent fields are recorded as None."""
    rl = payload.get("rate_limits") if isinstance(payload, dict) else None
    row = {"t": now if now is not None else time.time(), "source": "statusline", "rate_limits_present": isinstance(rl, dict)}
    for w in WINDOWS:
        d = rl.get(w) if isinstance(rl, dict) else None
        d = d if isinstance(d, dict) else {}
        row[w] = {"used_percentage": _num(d.get("used_percentage")), "resets_at": _num(d.get("resets_at"))}
    return row


def assess(before, after, *, resolution, concurrent_activity=None):
    """Verdict for one window pair. UNMEASURABLE unless every condition for a trustworthy delta holds."""
    reasons = []
    if before.get("utilization") is None or after.get("utilization") is None:
        reasons.append("missing field")
    if before.get("resets_at") != after.get("resets_at"):
        reasons.append("window reset between observations")
    if concurrent_activity is not False:
        reasons.append("concurrent account activity not excluded" if concurrent_activity is None else "concurrent account activity")
    if reasons:
        return {"verdict": "UNMEASURABLE", "reasons": reasons}
    delta = after["utilization"] - before["utilization"]
    if delta < MIN_STEPS * resolution:
        return {"verdict": "UNMEASURABLE", "reasons": [f"delta {delta:.4f} is below {MIN_STEPS} resolution steps ({resolution})"], "delta": delta}
    return {"verdict": "MEASURED", "delta": delta, "resolution": resolution}


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) == 2 and argv[0] == "statusline":
        try:
            payload = json.loads(sys.stdin.read())
        except ValueError:
            payload = {}
        with open(argv[1], "a", encoding="utf-8") as fh:
            fh.write(json.dumps(statusline_record(payload)) + "\n")
        print("")  # neutral, empty statusline
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
