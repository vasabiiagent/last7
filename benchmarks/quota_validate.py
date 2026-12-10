"""Mission 14.2 offline validation of last7.quota on REAL observed account readings (benchmarks/evidence/mission-14-2/observed_series.json).

usage: python3 -m benchmarks.quota_validate OUT.json
Utilization is read as a fraction of 1 -> percent (scale unverified; used only to exercise the mechanics). Nothing here estimates subscription savings.
Backtest: from the readings up to i, forecast the reading at each later time j with the rate interval; the interval covers the actual value or not.
Experiment sizing uses the observed quantization (1 pt) and the OBSERVED UPPER BOUND on points per session (account-wide: includes the operator's own
interactive use during the same minutes, so the true per-session figure is lower and unknown).
"""
import json
import math
import sys
from pathlib import Path

from last7 import quota

HERE = Path(__file__).resolve().parent


def samples(rows):
    return [{"t": r["t"], "sid": "bench", "five_hour": {"used_pct": round(r["five"] * 100, 4), "resets_at": r["five_reset"]},
             "seven_day": {"used_pct": round(r["seven"] * 100, 4), "resets_at": r["seven_reset"]}} for r in rows]


def main(out):
    d = json.loads((HERE / "evidence" / "mission-14-2" / "observed_series.json").read_text())
    rows, res = d["rows"], {}
    sm = samples(rows)
    steps = sorted({round(b["five_hour"]["used_pct"] - a["five_hour"]["used_pct"], 4) for a, b in zip(sm, sm[1:]) if b["five_hour"]["used_pct"] != a["five_hour"]["used_pct"]})
    res["resolution"] = {"detected_step_pts": quota.resolution(sm, "five_hour"), "distinct_nonzero_5h_steps_pts": steps, "readings": len(sm)}
    bt = {"forecasts": 0, "unmeasurable": 0, "quantization_only_covered": 0, "envelope_covered": 0, "envelope_widths_pts": [], "missed_envelope": []}
    for i in range(1, len(sm)):
        r = quota.rate(sm[:i + 1], "five_hour", sm[i]["t"] + 1)
        if r["verdict"] != "MEASURED":
            bt["unmeasurable"] += 1
            continue
        for j in range(i + 1, len(sm)):
            dt = (sm[j]["t"] - sm[i]["t"]) / 3600
            u, actual = sm[i]["five_hour"]["used_pct"], sm[j]["five_hour"]["used_pct"]
            q_lo, q_hi = u - 1 + r["pts_per_hour"][0] * dt, u + 1 + r["pts_per_hour"][1] * dt            # first design: quantization-only interval
            e_lo, e_hi = u - 1, u + 1 + r["burst_envelope_pts_per_hour"] * dt                              # shipped design: idle .. highest rate seen
            bt["forecasts"] += 1
            bt["quantization_only_covered"] += q_lo <= actual <= q_hi
            ok = e_lo <= actual <= e_hi
            bt["envelope_covered"] += ok
            bt["envelope_widths_pts"].append(round(e_hi - e_lo, 1))
            if not ok:
                bt["missed_envelope"].append({"from": i, "to": j, "horizon_min": round(dt * 60), "envelope": [round(e_lo, 1), round(e_hi, 1)], "actual": actual})
    n = bt["forecasts"]
    bt["quantization_only_coverage"] = round(bt["quantization_only_covered"] / n, 3) if n else None
    bt["envelope_coverage"] = round(bt["envelope_covered"] / n, 3) if n else None
    w = sorted(bt.pop("envelope_widths_pts"))
    bt["envelope_median_width_pts"] = w[len(w) // 2] if w else None
    bt["missed_envelope"] = bt["missed_envelope"][:6]
    res["backtest_5h"] = bt
    span_h = (rows[-1]["t"] - rows[0]["t"]) / 3600
    d5, d7 = (rows[-1]["five"] - rows[0]["five"]) * 100, (rows[-1]["seven"] - rows[0]["seven"]) * 100
    cost = sum(r["cost_usd"] for r in rows[1:])
    res["observed_window"] = {"hours": round(span_h, 2), "sessions_after_first": len(rows) - 1, "bench_cost_usd": round(cost, 3), "five_hour_delta_pts": round(d5, 1),
                              "weekly_delta_pts": round(d7, 1), "five_hour_pts_per_session_upper_bound": round(d5 / (len(rows) - 1), 3), "weekly_pts_per_session_upper_bound": round(d7 / (len(rows) - 1), 3),
                              "five_hour_pts_per_usd_upper_bound": round(d5 / cost, 2), "weekly_pts_per_usd_upper_bound": round(d7 / cost, 2),
                              "confound": "the account also served the operator's interactive session during these minutes: LAST7 cannot attribute the points to the benchmark sessions"}
    # smallest experiment: detect a relative effect e between arms from quota points alone. One arm block of n sessions consumes ~n*p points (p <= upper bound).
    p = res["observed_window"]["five_hour_pts_per_session_upper_bound"]
    sizing = {}
    for e in (0.30, 0.10):
        # the arm difference must itself span MIN_STEPS steps (3 pts) even in the best case where p equals its upper bound
        n = math.ceil(quota.MIN_STEPS * 1.0 / (e * p))
        sizing[f"effect_{int(e * 100)}pct"] = {"sessions_per_arm_per_block_at_upper_bound": n, "blocks_for_two_independent_replicates": 2, "total_sessions": n * 2 * 2}
    res["experiment_sizing_5h"] = sizing
    res["verdict"] = ("UNMEASURABLE at reasonable usage: with 1-point quantization, an unattributable account-wide signal and p <= %.2f pts/session, a 10%% effect needs >= %d sessions per arm per block "
                      "and the true p is lower (so more). A 30%% effect needs >= %d. Neither is run." % (p, sizing["effect_10pct"]["sessions_per_arm_per_block_at_upper_bound"], sizing["effect_30pct"]["sessions_per_arm_per_block_at_upper_bound"]))
    Path(out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
