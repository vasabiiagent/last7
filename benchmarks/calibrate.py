"""Mission 14.3.2: standalone native-Claude quota calibration runner (up to 8 sessions). Run it from a plain terminal, NEVER from a Claude Code session.

  python3 -m benchmarks.calibrate run --attest-account-idle --out benchmarks/evidence/mission-14-3-2/calibration.json
  python3 -m benchmarks.calibrate analyze IN.json            # re-run the analysis only

What it measures: the account's 5-hour and weekly utilization as reported by the host's own rate_limit_event in each session's stream (raw floats, no rounding),
per session, for Native Claude (arm A) on the frozen diff-review-c workload with the independent grader. Session 1 is the baseline: its reading is the
"before" of session 2; its own consumption is unobserved but counted in cost and in the stop rules. Consumption comes ONLY from quota readings: never from tokens
or estimated cost. Failed or rejected sessions stay in the accounting. Account-wide percentages cannot attribute use to this run unless the account is idle:
the runner checks local Claude processes before every session and requires an explicit idle attestation; other devices are not observable (hence the attestation).
Stop rules: 8 sessions, >= 10 observed 5-hour points since the baseline, invalid evidence, or the $1.20 budget (each session capped at $0.30, 12 turns, 240 s).
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

from . import quota_protocol

MAX_SESSIONS, STOP_POINTS, BUDGET_USD, PER_SESSION_USD = 8, 10.0, 1.20, 0.30
TASK = "diff-review-c"
CMD = "git diff review-base review-head"
IMAGE = "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"
MIN_STEPS, STEP = 3, 1.0


def inside_claude(env=None):
    env = os.environ if env is None else env
    return any(k in env for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_CHILD_SESSION"))


def claude_processes(ps_text, own_pids=()):
    """Command lines of running Claude Code processes (this runner's own PID tree excluded)."""
    out = []
    for line in ps_text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit() or int(parts[0]) in own_pids:
            continue
        exe = parts[1].split()[0].rsplit("/", 1)[-1]
        if exe in ("claude", "claude-code") or "/claude-code/" in parts[1].split()[0] or "@anthropic-ai/claude-code" in parts[1]:
            out.append(parts[1][:80])
    return out


def idle_check():
    r = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True, timeout=10)
    return claude_processes(r.stdout, {os.getpid(), os.getppid()})


def reading(result):
    """The last host-reported reading of a session (raw), or None."""
    q = result.get("quota") or {}
    seq = q.get("sequence") or []
    last = seq[-1] if seq else None
    if not last or not last.get("five_hour") or not last.get("seven_day"):
        return None
    f, w = last["five_hour"], last["seven_day"]
    if f.get("utilization") is None or w.get("utilization") is None:
        return None
    return {"five": f["utilization"], "five_reset": f["resets_at"], "seven": w["utilization"], "seven_reset": w["resets_at"], "events": q.get("events")}


def analyze(sessions):
    """Deterministic analysis of per-session records [{id, accepted, status, cost_usd, reading}]. Consumption only from readings; UNMEASURABLE when unreliable."""
    out = {"sessions": len(sessions), "accepted": sum(1 for s in sessions if s.get("accepted")), "failed_or_rejected": sum(1 for s in sessions if not s.get("accepted")),
           "total_cost_usd_for_accounting_only": round(sum(s.get("cost_usd") or 0 for s in sessions), 4), "windows": {}}
    rd = [s for s in sessions if s.get("reading")]
    for key, rk, name in (("five", "five_reset", "five_hour"), ("seven", "seven_reset", "seven_day")):
        w = {"readings": len(rd)}
        reasons = []
        if len(rd) < 2:
            reasons.append("fewer than two readings")
        else:
            if len({s["reading"][rk] for s in rd}) > 1:
                reasons.append("window reset during the calibration")
            vals = [s["reading"][key] * 100 for s in rd]
            if any(b < a - 1e-9 for a, b in zip(vals, vals[1:])):
                reasons.append("utilization decreased inside one window")
            step = 0.1 if any(abs(v - round(v)) > 1e-6 for v in vals) else STEP
            total = vals[-1] - vals[0]
            w.update({"resolution_pts": step, "baseline_pct": round(vals[0], 3), "final_pct": round(vals[-1], 3), "observed_total_pts": round(total, 3),
                      "per_session_pts": [round(b - a, 3) for a, b in zip(vals, vals[1:])], "observed_sessions": len(vals) - 1,
                      "total_uncertainty_pts": 2 * step})
            if total < MIN_STEPS * step:
                reasons.append(f"observed total {total:g} pts is below {MIN_STEPS} resolution steps")
            if not reasons:
                n_acc = sum(1 for s in rd[1:] if s.get("accepted"))
                w["pts_per_accepted_task"] = [round(max(0.0, total - 2 * step) / max(n_acc, 1), 3), round((total + 2 * step) / max(n_acc, 1), 3)] if n_acc else None
                w["pts_per_session_all_attempts"] = [round(max(0.0, total - 2 * step) / (len(vals) - 1), 3), round((total + 2 * step) / (len(vals) - 1), 3)]
        w["verdict"] = "UNMEASURABLE" if reasons else "MEASURED"
        if reasons:
            w["reasons"] = reasons
        out["windows"][name] = w
    five = out["windows"]["five_hour"]
    if five["verdict"] == "MEASURED" and five.get("pts_per_session_all_attempts"):
        lo, hi = five["pts_per_session_all_attempts"]
        mid = max((lo + hi) / 2, 0.05)
        out["next_experiment_planning"] = {"planning_p_pts_per_session": round(mid, 3), "native_vs_adaptive_5h": {f"effect_{int(e * 100)}pct": quota_protocol.plan(mid, e) for e in (0.30, 0.50)},
                                           "note": "conditional on this calibration's p (uncertain: see per_session_pts and the interval); weekly is analysed separately and stays UNMEASURABLE unless its own total spans >= 3 pts"}
    else:
        out["next_experiment_planning"] = "UNMEASURABLE: calibration did not establish a reliable 5-hour per-session cost"
    out["claims"] = "baseline consumption of NATIVE sessions only; no savings are claimed from calibration"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="benchmarks.calibrate")
    ap.add_argument("action", choices=("run", "analyze"))
    ap.add_argument("path", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--attest-account-idle", action="store_true", help="you confirm no other Claude client or device is using this account")
    a = ap.parse_args(argv)
    if a.action == "analyze":
        d = json.loads(Path(a.path).read_text())
        print(json.dumps(analyze(d["sessions"]), indent=1))
        return 0
    if inside_claude():
        print("REFUSED: this looks like a Claude Code session (its own use would contaminate the measurement). Run from a plain terminal.", file=sys.stderr)
        return 3
    if not a.attest_account_idle or not a.out:
        print("REFUSED: pass --attest-account-idle (no other Claude client/device is active) and --out FILE", file=sys.stderr)
        return 3
    os.environ.setdefault("LAST7_GRADER_IMAGE", IMAGE)
    from . import competitive, measure, run
    root = run.prepare([TASK], 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", 12, PER_SESSION_USD, 240, tools=(*measure.TOOLS, "Bash"),
                       optimize=False, sandbox=True, orders={TASK: [("A",)] * MAX_SESSIONS}, bash_allow=f"Bash({CMD})", gate=(CMD,))
    plan = run.load_json(root / "plan.json")
    sessions, stop = [], "completed 8 sessions"
    for sd in plan["schedule"]:
        busy = idle_check()
        if busy:
            stop = f"INVALID: other Claude processes are running ({len(busy)})"
            break
        if sum(s.get("cost_usd") or 0 for s in sessions) + PER_SESSION_USD > BUDGET_USD + 1e-9:
            stop = "budget"
            break
        r = run.run_trial(root, sd["id"])
        rec = {"id": sd["id"], "status": r["status"], "accepted": r["acceptance"].get("status") == "passed" and r["acceptance"].get("run") == run.CHALLENGES[TASK][1],
               "cost_usd": r["metrics"].get("estimated_cost_usd"), "wall_seconds": round(r["metrics"].get("wall_seconds") or 0, 1), "reading": reading(r), "t_end": round(time.time(), 1),
               "provider_setup_confirmed": r.get("provider_setup_confirmed"), "tokens_reported_not_used_for_quota": {k: r["metrics"].get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}}
        sessions.append(rec)
        if r["status"] != "complete" or not rec["provider_setup_confirmed"] or rec["reading"] is None:
            stop = f"INVALID evidence at {sd['id']} (status {r['status']}, reading {'missing' if rec['reading'] is None else 'ok'})"
            break
        first = next((s["reading"] for s in sessions if s.get("reading")), None)
        if first and (rec["reading"]["five"] - first["five"]) * 100 >= STOP_POINTS - 1e-9:
            stop = f"observed >= {STOP_POINTS:g} five-hour points"
            break
        if first and rec["reading"]["five_reset"] != first["five_reset"]:
            stop = "INVALID: the 5-hour window reset during the calibration"
            break
    ev = {"task": TASK, "arm": "A (native)", "stop_reason": stop, "sessions": sessions, "analysis": analyze(sessions),
          "limits": {"sessions": MAX_SESSIONS, "stop_points": STOP_POINTS, "budget_usd": BUDGET_USD, "per_session": "12 turns, 240 s, $0.30"}}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(ev, indent=1, default=str))
    print(json.dumps({"stop_reason": stop, "analysis": ev["analysis"]["windows"]}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
