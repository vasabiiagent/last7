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


def plan(p, e, cv=None):
    cv = CV if cv is None else cv
    best = None
    n0 = max(1, math.ceil(MIN_STEPS * STEP / (p * (1 - e))))
    for n in range(n0, n0 + 400):
        var = 2 * (2 * STEP * STEP / 12 + n * (cv * p) ** 2)   # per arm-block: two quantized readings (2/12) plus session noise; A-B difference doubles it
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


if __name__ == "__main__" and sys.argv[1] != "v3":
    main(sys.argv[1])


# ---- Mission 14.3.3: sizing from the completed calibration (benchmarks/evidence/mission-14-3-2/calibration.json), small-sample t quantiles ----
T975 = {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 12: 2.179, 14: 2.145, 16: 2.120, 18: 2.101, 22: 2.074}
T80 = {2: 1.886, 3: 1.638, 4: 1.533, 5: 1.476, 6: 1.440, 7: 1.415, 8: 1.397, 9: 1.383, 10: 1.372, 12: 1.356, 14: 1.345, 16: 1.337, 18: 1.330, 22: 1.321}


def _q(tab, df):
    ks = sorted(tab)
    return tab[next((k for k in ks if df <= k), ks[-1])]


def plan_t(p, e, cv, max_blocks=12, max_n=40):
    """Smallest (blocks per arm B, sessions per block n) whose paired block-difference test (df = 2B-2, alpha .05 two-sided, power .80) detects relative effect e."""
    best = None
    for B in range(2, max_blocks + 1):
        z = _q(T975, 2 * B - 2) + _q(T80, 2 * B - 2)
        for n in range(1, max_n + 1):
            se = math.sqrt(2 * (2 * STEP * STEP / 12 + n * (cv * p) ** 2) / B)
            if e * n * p >= z * se:
                if best is None or 2 * B * n < best["total_sessions"]:
                    best = {"blocks_per_arm": B, "sessions_per_block": n, "total_sessions": 2 * B * n}
                break
    return best


def mde(p, cv, B, n):
    z = _q(T975, 2 * B - 2) + _q(T80, 2 * B - 2)
    return z * math.sqrt(2 * (2 * STEP * STEP / 12 + n * (cv * p) ** 2) / B) / (n * p)


def main_v3(out, calibration):
    cal = json.loads(Path(calibration).read_text())
    w = cal["analysis"]["windows"]["five_hour"]
    inc = w["per_session_pts"]
    mean = w["observed_total_pts"] / w["observed_sessions"]
    var = sum((x - sum(inc) / len(inc)) ** 2 for x in inc) / (len(inc) - 1)
    quant = mean * (1 - mean)                       # variance a CONSTANT per-session cost p would show through 1-point quantization
    cv_obs = math.sqrt(max(0.0, var - quant)) / mean
    p_lo, p_hi = (w["observed_total_pts"] - 2) / w["observed_sessions"], (w["observed_total_pts"] + 2) / w["observed_sessions"]
    cv_plan = max(0.35, round(cv_obs, 2))
    inputs = {"calibration_sessions": cal["analysis"]["sessions"], "accepted": cal["analysis"]["accepted"], "observed_total_pts": w["observed_total_pts"], "observed_intervals": w["observed_sessions"],
              "p_hat_pts_per_session": round(mean, 3), "p_interval_pm2_steps": [round(p_lo, 3), round(p_hi, 3)], "increments": inc, "increment_variance": round(var, 3),
              "variance_expected_from_quantization_alone": round(quant, 3), "excess_session_cv_estimate": round(cv_obs, 2), "cv_used_for_planning": cv_plan,
              "reading": "increments alternate 1,0,1,0: consistent with a nearly constant ~0.5 pt/session seen through 1-pt steps; the excess variance is tiny but rests on 7 intervals, so CV 0.35 is used as a cautious floor",
              "weekly": "0 of 7 weekly intervals moved: p_weekly < 0.29 pts/session (upper, +-1 step per boundary)"}
    tiers = {}
    for name, e in (("tier1_detect_50pct", 0.5), ("tier2_detect_30pct", 0.3)):
        pl = plan_t(mean, e, cv_plan)
        n_tot = pl["total_sessions"] + 1
        pl.update({"sessions_including_warmup": n_tot, "expected_cost_usd": round(n_tot * 0.0705, 2), "budget_cap_usd": round(n_tot * 0.0705 * 1.4 + 0.3, 1),
                   "expected_5h_points_if_no_effect": round(pl["total_sessions"] * mean + mean, 1), "expected_5h_points_if_effect": round(pl["total_sessions"] / 2 * mean * (2 - e) + mean, 1),
                   "mde_at_p_hat": round(mde(mean, cv_plan, pl["blocks_per_arm"], pl["sessions_per_block"]), 3),
                   "mde_at_p_low_high": [round(mde(p_lo, cv_plan, pl["blocks_per_arm"], pl["sessions_per_block"]), 3), round(mde(p_hi, cv_plan, pl["blocks_per_arm"], pl["sessions_per_block"]), 3)]})
        tiers[name] = pl
    proto = dict(PROTOCOL, version=3, question=PROTOCOL["question"], design={"warmup": "1 native session (baseline reading, counted in cost)", "blocks": "ABBA-repeated balanced alternating blocks of equal size",
                 "analysis": "per-block points per accepted task (failed attempts in the numerator); Welch t interval on block rates; blocks with a reset, a decrease, a missing reading or no accepted task are reported and make the comparison UNMEASURABLE if they remove the arm balance",
                 "guards": ["no other Claude process before each session", "<= 180 s between sessions", ">= 50 pts headroom and >= 90 min before the 5-hour reset after the warm-up", "same model/effort/gate/sandbox in both arms",
                            "G sessions must show the gateway marker with the trusted sha256 and an exact spill", "stop on 3 consecutive rejected sessions or any invalid evidence"]})
    frozen = {"protocol": proto, "inputs_from_calibration": inputs, "tiers": tiers,
              "statistical_limitations": ["p and CV rest on 7 one-point-quantized intervals", "tier 1 can only detect an effect of about 50% or more; a 30% effect will usually be inconclusive", "block-level inference has few degrees of freedom",
                                          "account-wide readings: undetected concurrent use inflates one block and is not corrected", "ABBA balances linear drift, not bursts", "weekly consumption is likely too small to resolve; it is analysed on its own readings and reported UNMEASURABLE when its total is < 3 pts",
                                          "a significant result would apply to this workload and conditions only"]}
    frozen["protocol_sha256"] = hashlib.sha256(json.dumps({k: frozen[k] for k in ("protocol", "inputs_from_calibration", "tiers")}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    Path(out).write_text(json.dumps(frozen, indent=1))
    print(json.dumps({"inputs": {k: inputs[k] for k in ("p_hat_pts_per_session", "p_interval_pm2_steps", "excess_session_cv_estimate", "cv_used_for_planning")}, "tiers": tiers, "sha256": frozen["protocol_sha256"]}, indent=1))


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "v3":
    main_v3(sys.argv[2], sys.argv[3])
