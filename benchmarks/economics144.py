"""Mission 14.4: consolidate EXISTING verified live evidence and time deterministic local operations. Reads files only; no AI session, no network.

  python3 -m benchmarks.economics144 OUT_DIR      # writes economics.json, report.md, demo.html
Cost = API-equivalent estimate reported by the harness (subscription auth; not a bill). Quota is shown only as the audited account-wide readings.
"""
import html
import json
import statistics as st
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from last7 import reduce

EV = Path(__file__).resolve().parent / "evidence"
J = lambda p: json.loads((EV / p).read_text())  # noqa: E731
KS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def agg(rows):
    """rows: dicts with accepted, cost, wall, tokens(dict), tools, recov (None = not recorded)."""
    n, acc = len(rows), sum(bool(r["accepted"]) for r in rows)
    tok = [sum(r["tokens"].get(k) or 0 for k in KS) for r in rows]
    unc = [sum(r["tokens"].get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens")) for r in rows]
    rec = [r["recov"] for r in rows if r.get("recov") is not None]
    tl = [r["tools"] for r in rows if r.get("tools") is not None]
    return {"n": n, "accepted": acc, "cost_per_accepted_usd": round(sum(r["cost"] for r in rows) / acc, 4) if acc else None, "mean_wall_s": round(st.mean(r["wall"] for r in rows), 1),
            "mean_total_tokens": round(st.mean(tok)), "mean_uncached_tokens": round(st.mean(unc)), "mean_tool_calls": round(st.mean(tl), 1) if tl else None,
            "mean_recovery_reads": round(st.mean(rec), 2) if rec else None, "total_spend_usd": round(sum(r["cost"] for r in rows), 4)}


def tier1():
    d = J("mission-14-3-3/tier1.json")
    out = {}
    for s in d["sessions"]:
        if s.get("valid_evidence") and s["status"] == "complete":
            out.setdefault(s["arm"], []).append({"accepted": s["accepted"], "cost": s["cost_usd"], "wall": s["wall_seconds"], "tokens": s["tokens_reported_not_used_for_quota"], "tools": s.get("tool_calls"), "recov": None})
    return {("Native Claude" if a == "A" else "LAST7 Pre-APEX (reduce+gateway)"): agg(v) for a, v in out.items()}


def arms_14352():
    d = J("mission-14-3-5-2/live.json")
    name = {"A": "Native Claude", "N": "Native Optimized", "D1": "RTK 1.3.0", "D2": "Context Mode 2.2.12", "Gp": "LAST7 Pre-APEX", "Gx": "LAST7 APEX"}
    out = {}
    for s in d["sessions"]:
        if "label" in s and s["valid_evidence"]:
            out.setdefault(name[s["label"]], []).append({"accepted": s["accepted"], "cost": s["cost_usd"], "wall": s["wall_seconds"], "tokens": s["tokens"], "tools": s["tool_calls"],
                                                         "recov": s["engagement"].get("recovery_reads")})
    return {k: agg(v) for k, v in out.items()}


def pin():
    d = J("mission-14-3-5-4/live.json")
    return {s["label"]: {"status": s["status"], "accepted_by_grader": s["accepted"], "cost_usd": s["cost_usd"], "wall_s": s["wall_seconds"], "total_tokens": s["total_tokens"], "uncached": s["uncached_tokens"],
                         "tool_calls": s["tool_calls"], "recovery_reads": s["reduction"]["recovery_reads"]} for s in d["sessions"] if "label" in s}


def rel(a, b, k):
    return None if not a.get(k) or not b.get(k) else round(100 * (b[k] - a[k]) / a[k], 1)   # % change of b vs a (negative = lower)


def local_latency():
    from benchmarks import apex_eval
    reps, out = 30, {}
    for name, cmd, text, _ in apex_eval.fixtures():
        ts = []
        for _ in range(reps):
            t = time.perf_counter(); reduce.reduce(text, "R", 0, command=cmd); ts.append((time.perf_counter() - t) * 1000)
        out[f"reduce() {name} ({len(text)} chars)"] = {"median_ms": round(st.median(ts), 2), "p95_ms": round(sorted(ts)[int(.95 * reps) - 1], 2), "reps": reps}
    d = Path(tempfile.mkdtemp())
    from benchmarks import run
    run.fixture_module("diff-review").build(d)
    cmd = ["git", "diff", "review-base", "review-head"]
    for label, argv in (("native `git diff` (35 KB)", cmd), ("through `guard exec` gateway wrapper (reduce + spill + sha)", [sys.executable, "-B", "-m", "last7", "guard", "exec", "--", *cmd])):
        ts = []
        for _ in range(15):
            t = time.perf_counter(); subprocess.run(argv, cwd=d, capture_output=True, env={**__import__("os").environ, "HOME": str(d), "PYTHONPATH": str(Path(__file__).resolve().parent.parent)}); ts.append((time.perf_counter() - t) * 1000)
        out[label] = {"median_ms": round(st.median(ts), 1), "p95_ms": round(sorted(ts)[13], 1), "reps": 15}
    return out


def main(out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    t1, s12, p = tier1(), arms_14352(), pin()
    q = J("mission-14-3-3/tier1.json")["analysis"]["windows"]["five_hour"]
    nat, l7 = t1["Native Claude"], t1["LAST7 Pre-APEX (reduce+gateway)"]
    cmp12 = {a: {k: rel(s12["Native Claude"], s12[a], k) for k in ("cost_per_accepted_usd", "mean_wall_s", "mean_total_tokens", "mean_uncached_tokens", "mean_tool_calls")} for a in s12 if a != "Native Claude"}
    cmp1 = {k: rel(nat, l7, k) for k in ("cost_per_accepted_usd", "mean_wall_s", "mean_total_tokens", "mean_uncached_tokens", "mean_tool_calls")}
    cap = {"measured_5h_points_native_vs_adaptive": [14, 10], "measured_point_reduction_pct": 28.6, "audited_lower_bound_probabilistic_pct": 10, "constant_rate_model_pct": 22,
           "projected_capacity_multiplier_same_workload": {f"{r}% reduction": round(1 / (1 - r / 100), 2) for r in (10, 22, 28.6)},
           "meaning": "PROJECTION: if 5h consumption per accepted task were lower by r% on this same workload (diff-review-c), the same 5h window would fit 1/(1-r) times as many accepted tasks. Not measured on other workloads; weekly UNMEASURED."}
    lat = local_latency()
    res = {"mission": "14.4", "tier1_diff_review_c_native_vs_pre_apex": {"arms": t1, "pre_apex_vs_native_pct": cmp1, "five_hour_quota": {"audited": cap}},
           "diff_review_six_arms_n2": {"arms": s12, "vs_native_pct": cmp12}, "pin_triage_apex_vs_pre_apex_INCONCLUSIVE": p, "capacity": cap, "local_latency_ms_NOT_comparable_to_task_latency": lat,
           "weekly": "UNMEASURED (constant-rate region includes no change, equality and large saving; 14.3.4)"}
    (out / "economics.json").write_text(json.dumps(res, indent=1))
    row = lambda a, v: f"| {a} | {v['n']} | {v['accepted']}/{v['n']} | ${v['cost_per_accepted_usd']} | {v['mean_wall_s']} | {v['mean_total_tokens']:,} | {v['mean_uncached_tokens']:,} | {v['mean_tool_calls']} | {'n/a (not recorded)' if v['mean_recovery_reads'] is None else v['mean_recovery_reads']} |"  # noqa: E731
    hdr = "| arm | n | accepted | cost / accepted task | mean wall s | mean total tokens | mean uncached | mean tool calls | mean recovery reads |\n|---|---|---|---|---|---|---|---|---|\n"
    md = f"""# LAST7 economic evidence (Mission 14.4; local consolidation, no new AI sessions)
Cost is the harness's API-equivalent estimate under subscription authentication, not a bill. Everything below is observed on ONE workload family (reviewing a 35-54 KB `git diff`) unless stated. Not universal.

## 1. Controlled series: Native Claude vs LAST7 pre-APEX (reduce + gateway), diff-review-c, 51 sessions (26 native incl. warm-up, 25 LAST7), ABBA blocks, all accepted by the independent grader
{hdr}{chr(10).join(row(a, v) for a, v in t1.items())}
LAST7 vs native: cost per accepted task {cmp1['cost_per_accepted_usd']}%, wall {cmp1['mean_wall_s']}%, total tokens {cmp1['mean_total_tokens']}%, uncached tokens {cmp1['mean_uncached_tokens']}%, tool calls {cmp1['mean_tool_calls']}%. Native persists the large diff to the host and re-reads it; LAST7 delivers a reduced view before persistence.
Actual measured five-hour subscription consumption (account-wide, 1-point readings): native 14 points, LAST7 10 points over the same count of sessions = 28.6% lower point estimate; audited uncertainty: about 10% (probabilistic lower bound) to 47%, 22% under a constant-rate model. Single workload and window; the arm is the whole reduce+gateway bundle. Weekly: UNMEASURED.

## 2. Six arms, diff-review, 12 sessions, n=2 per arm (descriptive only; all 12 accepted 6/6)
{hdr}{chr(10).join(row(a, v) for a, v in s12.items())}
Versus native (percent change; negative = lower): {json.dumps(cmp12)}
Context Mode was the most expensive arm; RTK and LAST7 both beat native; LAST7 pre-APEX and APEX are indistinguishable here (identical delivered view).

## 3. APEX incremental value: NOT established
- diff-review (above): none; views byte-identical.
- pin-triage (targeted mechanism benchmark, authored to exercise APEX): planned 8 sessions, stopped after 2 (session 2 CLI exit 1 = `provider_failure`, cause unrecorded). n=1/arm: {json.dumps(p)}. INCONCLUSIVE; remaining six not run.
- Offline only: APEX keeps keyword-free exceptional records (needles visible 1/6 -> 6/6 on 6 fixtures) and delivers dense output unchanged; the offline price is more delivered bytes on dense outputs.

## 4. Capacity (projection, clearly separated from measurement)
{cap['meaning']} Multipliers: {cap['projected_capacity_multiplier_same_workload']}.

## 5. Preserved negative and inconclusive results
14.1.2 R arm did not engage (host persisted the output first) and the run stopped on invalid evidence; 14.1.2.2 gateway canary failed twice before fixes; 14.1.5 diff-review-b: 0/4 accepted in both arms (grader/workload flaw), no cost-per-accepted claim; 12.4.1 suite-triage screening: no optimizer engaged, differences were noise; 14.3.3 first Tier 1 attempt stopped as INVALID (kept); weekly savings UNMEASURED; 14.3.5.4 INCONCLUSIVE; RTK is a verified no-op on `python3 check.py`/`replay.py`; arena14 offline: LAST7 delivers more bytes than RTK on `git-diff-large` (synthetic 178 KB) and does not reduce failing pytest output.

## 6. Local deterministic operations (zero AI inference; wall latency on this machine; NOT comparable to AI-task latency)
| operation | median ms | p95 ms | reps |
|---|---|---|---|
{chr(10).join(f"| {k} | {v['median_ms']} | {v['p95_ms']} | {v['reps']} |" for k, v in lat.items())}

## 7. Supported public claims
(1) On a repeated 35-54 KB `git diff` review, LAST7 (pre-APEX bundle) used about {abs(cmp1['mean_total_tokens'])}% fewer provider tokens, {abs(cmp1['cost_per_accepted_usd'])}% lower API-equivalent cost per accepted task and was {abs(cmp1['mean_wall_s'])}% faster than native, all sessions independently accepted (n=25 vs 26). (2) Observed five-hour consumption was 28.6% lower (14 vs 10 points; audited lower bound ~10%) in that one controlled series. (3) Exact recovery of reduced output is verified (sha-equal spill). Not supported: any APEX improvement, any weekly saving, any quota inference from tokens, generalization beyond this workload family.

## 8. Reproduce
`python3 -m benchmarks.economics144 OUT` (this report, from committed evidence); `python3 -m benchmarks.apex_eval` (offline mechanism); `python3 -m unittest discover -s tests`. Live series: benchmarks/evidence/mission-14-3-3 (Tier 1), mission-14-3-5-2 (six arms). Weekly validation by consenting users: benchmarks/evidence/mission-14-3-5/weekly-protocol.md.
"""
    (out / "report.md").write_text(md)
    cells = lambda a, v: f"<tr><td>{html.escape(a)}</td><td>{v['accepted']}/{v['n']}</td><td>${v['cost_per_accepted_usd']}</td><td>{v['mean_wall_s']} s</td><td>{v['mean_total_tokens']:,}</td><td>{v['mean_tool_calls']}</td></tr>"  # noqa: E731
    (out / "demo.html").write_text(f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Claude + LAST7 vs Native Claude</title>
<style>body{{font:16px system-ui;margin:2rem auto;max-width:48rem;padding:0 1rem}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #8884;padding:.4rem;text-align:left}}</style>
<h1>Claude + LAST7 vs Native Claude</h1><p>Measured: 35-54 KB git-diff review, independent grader, 51 sessions. API-equivalent cost under subscription auth. One workload family; not universal.</p>
<table><tr><th>arm</th><th>correct</th><th>cost / accepted task</th><th>time</th><th>provider tokens</th><th>tool calls</th></tr>{"".join(cells(a, v) for a, v in t1.items())}</table>
<p>Measured 5-hour quota consumption (account-wide readings): native 14 points vs LAST7 10 points (28.6% lower; audited lower bound about 10%). Weekly: unmeasured. Projection, not measurement: at 28.6% lower consumption the same window fits about 1.4x as many such tasks.</p>
<p>Separately, local deterministic reduction takes {lat[next(k for k in lat if k.startswith('reduce() large-quiet'))]['median_ms']} ms (median, 28 KB, no AI). That is a local operation, not comparable to task latency.</p>""")
    return res


if __name__ == "__main__":
    r = main(sys.argv[1])
    print(json.dumps({"tier1": r["tier1_diff_review_c_native_vs_pre_apex"]["pre_apex_vs_native_pct"], "arms": {a: v for a, v in r["diff_review_six_arms_n2"]["vs_native_pct"].items()}}, indent=0))
