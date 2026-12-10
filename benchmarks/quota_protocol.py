"""Mission 14.3.1: frozen protocol and sample-size calculation for the controlled Native (A) vs LAST7 ADAPTIVE (G) quota experiment. Prepared, NOT executed.

usage: python3 -m benchmarks.quota_protocol OUT.json
The protocol dict is hashed (sha256 of its canonical JSON) and the hash is recorded before any treatment outcome exists. Planning values for the unknown
per-session quota cost p are tabulated (never estimated from tokens); observed upper bounds come from evidence/mission-14-2 (account-wide, confounded).
Model of one block of n sessions: consumption C = n*p points, measurement noise variance 2/12 pt^2 (two quantized readings, step 1 pt), session-to-session
sd = CV*p. Treatment effect e (relative reduction). Paired A/B blocks, B blocks per arm. Test: normal approximation, alpha 0.05 two-sided, power 0.80.
A block only counts when each arm's expected delta spans >= 3 quantization steps.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

Z = 1.96 + 0.8416
STEP, MIN_STEPS, CV = 1.0, 3, 0.5
COST_PER_SESSION_USD = 0.06   # observed means of the diff-review-c sessions (0.055-0.061)

PROTOCOL = {
    "version": 1,
    "question": "Do LAST7 ADAPTIVE (reduce + gateway) sessions consume fewer 5-hour and weekly quota points per ACCEPTED task than native Claude Code on the same workload?",
    "arms": {"A": "native Claude Code, same harness gate and sandbox, no LAST7 hooks", "G": "ADAPTIVE: --reduce --gateway (latest runtime), same gate and sandbox"},
    "workload": "diff-review-c (35-54 KB git diff review), independent grader, 6/6 acceptance",
    "controls": {"model_effort": "identical, fixed by the harness", "cache": "alternating ABBA block order, first session of each block is a warm-up counted in consumption but its readings define the block start",
                 "account_concurrency": "all other Claude clients and devices closed; a 30-minute idle drift check before the first block must show 0.0 pt change in both windows or the experiment does not start",
                 "measurement_freshness": "readings come from the stream rate_limit_event of the last session of a block (<= 60 s old); stale or missing = block discarded",
                 "window_resets": "a block whose window resets_at differs between its readings is discarded and reported",
                 "orchestration": "no subagents or parallel sessions",
                 "task_quality": "failed attempts stay in the numerator; the per-accepted-task ratio divides by accepted tasks only"},
    "primary_metric": "(quota points consumed in a block) / (accepted tasks in the block), per window, A vs G, ratio of block means with a bootstrap interval over blocks",
    "weekly": "reported UNMEASURABLE unless every counted block spans >= 3 weekly points",
    "stopping": "fixed sample size from this file; no peeking at treatment outcomes; stop early only on invalid evidence or security failure",
    "claims_allowed": "observed quota points per accepted task under these conditions; never token-to-quota conversion, never universal savings",
}


def plan(p, e):
    best = None
    n0 = max(1, math.ceil(MIN_STEPS * STEP / (p * (1 - e))))
    for n in range(n0, n0 + 400):
        var = 2 * (2 * STEP * STEP / 12 + n * (CV * p) ** 2)   # per arm-block: two quantized readings (2/12) plus session noise; A-B difference doubles it
        B = math.ceil(Z * Z * var / (e * n * p) ** 2)
        total = 2 * max(B, 2) * n
        if best is None or total < best["total_sessions"]:
            best = {"sessions_per_arm_block": n, "blocks_per_arm": max(B, 2), "total_sessions": total}
    best["expected_cost_usd"] = round(best["total_sessions"] * COST_PER_SESSION_USD, 2)
    best["quota_points_consumed_both_arms"] = round(best["total_sessions"] * p, 1)
    return best


def main(out):
    table = {}
    for window, ps in (("five_hour", (0.5, 1.0, 1.72)), ("seven_day", (0.05, 0.1, 0.22))):
        for p in ps:
            for e in (0.30, 0.50):
                table[f"{window}_p{p}_effect{int(e * 100)}"] = plan(p, e)
    frozen = {"protocol": PROTOCOL, "sizing_model": {"step_pts": STEP, "min_steps": MIN_STEPS, "session_cv_assumed": CV, "alpha": 0.05, "power": 0.8, "cost_per_session_usd": COST_PER_SESSION_USD},
              "planning_table": table,
              "reading": ("p is UNKNOWN: the observed upper bounds (5h <= 1.72, weekly <= 0.22 pts/session) are account-wide and confounded. Rows are conditional on that planning value. "
                          "The weekly rows need hundreds of sessions: weekly savings are UNMEASURABLE at reasonable usage.")}
    frozen["protocol_sha256"] = hashlib.sha256(json.dumps(PROTOCOL, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    Path(out).write_text(json.dumps(frozen, indent=1))
    for k, v in table.items():
        print(k, v)
    print("protocol sha256", frozen["protocol_sha256"])


if __name__ == "__main__":
    main(sys.argv[1])
