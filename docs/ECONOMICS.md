# LAST7 economic evidence (v0.8.1)
Cost is the harness's API-equivalent estimate under subscription authentication, not a bill. Everything below is observed on ONE workload family (reviewing a 35-54 KB `git diff`) unless stated. Not universal.

## 1. Controlled series: Native Claude vs LAST7 pre-APEX (reduce + gateway), diff-review-c, 51 sessions (26 native incl. warm-up, 25 LAST7), ABBA blocks, all accepted by the independent grader
| arm | n | accepted | cost / accepted task | mean wall s | mean total tokens | mean uncached | mean tool calls | mean recovery reads |
|---|---|---|---|---|---|---|---|---|
| Native Claude | 26 | 26/26 | $0.0726 | 23.4 | 105,689 | 12,272 | 12.2 | n/a (not recorded) |
| LAST7 Pre-APEX (reduce+gateway) | 25 | 25/25 | $0.054 | 15.7 | 69,087 | 9,691 | 5.1 | n/a (not recorded) |
LAST7 vs native: cost per accepted task -25.6%, wall -32.9%, total tokens -34.6%, uncached tokens -21.0%, tool calls -58.2%. Native persists the large diff to the host and re-reads it; LAST7 delivers a reduced view before persistence.
Actual measured five-hour subscription consumption (account-wide, 1-point readings): native 14 points, LAST7 10 points over the same count of sessions = 28.6% lower point estimate; audited uncertainty: about 10% (probabilistic lower bound) to 47%, 22% under a constant-rate model. Single workload and window; the arm is the whole reduce+gateway bundle. Weekly: UNMEASURED.

## 2. Six arms, diff-review, 12 sessions, n=2 per arm (descriptive only; all 12 accepted 6/6)
| arm | n | accepted | cost / accepted task | mean wall s | mean total tokens | mean uncached | mean tool calls | mean recovery reads |
|---|---|---|---|---|---|---|---|---|
| Native Optimized | 2 | 2/2 | $0.0842 | 26.8 | 99,371 | 15,174 | 7.5 | 2 |
| RTK 1.3.0 | 2 | 2/2 | $0.0754 | 24.4 | 93,203 | 13,370 | 6 | 0 |
| LAST7 APEX | 2 | 2/2 | $0.0587 | 14.4 | 56,029 | 11,404 | 4 | 0 |
| Context Mode 2.2.12 | 2 | 2/2 | $0.1652 | 31.3 | 259,641 | 31,441 | 13.5 | 0 |
| Native Claude | 2 | 2/2 | $0.0921 | 29.0 | 134,848 | 15,986 | 14 | 1 |
| LAST7 Pre-APEX | 2 | 2/2 | $0.058 | 14.5 | 56,107 | 11,132 | 4 | 0 |
Versus native (percent change; negative = lower): {"Native Optimized": {"cost_per_accepted_usd": -8.6, "mean_wall_s": -7.6, "mean_total_tokens": -26.3, "mean_uncached_tokens": -5.1, "mean_tool_calls": -46.4}, "RTK 1.3.0": {"cost_per_accepted_usd": -18.1, "mean_wall_s": -15.9, "mean_total_tokens": -30.9, "mean_uncached_tokens": -16.4, "mean_tool_calls": -57.1}, "LAST7 APEX": {"cost_per_accepted_usd": -36.3, "mean_wall_s": -50.3, "mean_total_tokens": -58.5, "mean_uncached_tokens": -28.7, "mean_tool_calls": -71.4}, "Context Mode 2.2.12": {"cost_per_accepted_usd": 79.4, "mean_wall_s": 7.9, "mean_total_tokens": 92.5, "mean_uncached_tokens": 96.7, "mean_tool_calls": -3.6}, "LAST7 Pre-APEX": {"cost_per_accepted_usd": -37.0, "mean_wall_s": -50.0, "mean_total_tokens": -58.4, "mean_uncached_tokens": -30.4, "mean_tool_calls": -71.4}}
Context Mode was the most expensive arm; RTK and LAST7 both beat native; LAST7 pre-APEX and APEX are indistinguishable here (identical delivered view).

## 3. APEX incremental value: NOT established
- diff-review (above): none; views byte-identical.
- pin-triage (targeted mechanism benchmark, authored to exercise APEX): planned 8 sessions, stopped after 2 (session 2 CLI exit 1 = `provider_failure`, cause unrecorded). n=1/arm: {"Rx": {"status": "complete", "accepted_by_grader": true, "cost_usd": 0.2863985, "wall_s": 23.3, "total_tokens": 252305, "uncached": 64240, "tool_calls": 10, "recovery_reads": 0}, "Rp": {"status": "provider_failure", "accepted_by_grader": true, "cost_usd": 0.256391, "wall_s": 45.9, "total_tokens": 443546, "uncached": 48396, "tool_calls": 20, "recovery_reads": 4}}. INCONCLUSIVE; remaining six not run.
- Offline only: APEX keeps keyword-free exceptional records (needles visible 1/6 -> 6/6 on 6 fixtures) and delivers dense output unchanged; the offline price is more delivered bytes on dense outputs.

## 4. Capacity (projection, clearly separated from measurement)
PROJECTION: if 5h consumption per accepted task were lower by r% on this same workload (diff-review-c), the same 5h window would fit 1/(1-r) times as many accepted tasks. Not measured on other workloads; weekly UNMEASURED. Multipliers: {'10% reduction': 1.11, '22% reduction': 1.28, '28.6% reduction': 1.4}.

## 5. Preserved negative and inconclusive results
14.1.2 R arm did not engage (host persisted the output first) and the run stopped on invalid evidence; 14.1.2.2 gateway canary failed twice before fixes; 14.1.5 diff-review-b: 0/4 accepted in both arms (grader/workload flaw), no cost-per-accepted claim; 12.4.1 suite-triage screening: no optimizer engaged, differences were noise; 14.3.3 first Tier 1 attempt stopped as INVALID (kept); weekly savings UNMEASURED; 14.3.5.4 INCONCLUSIVE; RTK is a verified no-op on `python3 check.py`/`replay.py`; arena14 offline: LAST7 delivers more bytes than RTK on `git-diff-large` (synthetic 178 KB) and does not reduce failing pytest output.

## 6. Local deterministic operations (zero AI inference; wall latency on this machine; NOT comparable to AI-task latency)
| operation | median ms | p95 ms | reps |
|---|---|---|---|
| reduce() small-output (606 chars) | 0.08 | 0.31 | 30 |
| reduce() large-quiet-exception (28629 chars) | 8.75 | 17.42 | 30 |
| reduce() large-failing-test (28659 chars) | 7.11 | 12.58 | 30 |
| reduce() large-two-quiet-records (28629 chars) | 6.99 | 10.95 | 30 |
| reduce() large-task-term (28631 chars) | 7.17 | 7.86 | 30 |
| reduce() information-dense (22911 chars) | 4.78 | 6.46 | 30 |
| native `git diff` (35 KB) | 8.2 | 12.4 | 15 |
| through `guard exec` gateway wrapper (reduce + spill + sha) | 70.1 | 130.0 | 15 |

## 7. Supported public claims
(1) On a repeated 35-54 KB `git diff` review, LAST7 (pre-APEX bundle) used about 34.6% fewer provider tokens, 25.6% lower API-equivalent cost per accepted task and was 32.9% faster than native, all sessions independently accepted (n=25 vs 26). (2) Observed five-hour consumption was 28.6% lower (14 vs 10 points; audited lower bound ~10%) in that one controlled series. (3) Exact recovery of reduced output is verified (sha-equal spill). Not supported: any APEX improvement, any weekly saving, any quota inference from tokens, generalization beyond this workload family.

## 8. Reproduce
`python3 -m benchmarks.economics144 OUT` (this report, from committed evidence); `python3 -m benchmarks.apex_eval` (offline mechanism); `python3 -m unittest discover -s tests`. Live series: benchmarks/evidence/mission-14-3-3 (Tier 1), mission-14-3-5-2 (six arms). Weekly validation by consenting users: benchmarks/evidence/mission-14-3-5/weekly-protocol.md.

## Claim ledger (what may and may not be said)
| Claim | Status | Evidence | Applies to |
|---|---|---|---|
| About 35% fewer provider tokens, 25.6% lower API-equivalent cost per accepted task, 32.9% faster, 58% fewer tool calls vs native | SUPPORTED | 51-session controlled series (`benchmarks/evidence/mission-14-3-3/tier1.json`) | **pre-APEX** LAST7 (reduce+gateway), one workload family (35-54 KB git-diff review), 26 native vs 25 LAST7, all independently accepted |
| Five-hour consumption 28.6% lower (14 vs 10 points) | SUPPORTED as an observation, with limits | same series, audited in `mission-14-3-4` (lower bound about 10%, constant-rate model 22%) | **pre-APEX**, one workload, one 5-hour window, account-wide 1-point readings |
| About 1.40x task capacity at that consumption | PROJECTION (1/(1-0.286)); 1.11x-1.28x at the audited bounds | arithmetic on the observation | same workload only; not measured |
| Weekly quota savings | **UNMEASURED** | `mission-14-3-4` | n/a |
| LAST7 vs RTK, Context Mode, Native Optimized | DESCRIPTIVE only (n=2 per arm, 12 sessions, all accepted) | `mission-14-3-5-2/live.json` | one workload; both LAST7 arms were the cheapest and fastest there |
| APEX improves on pre-APEX | **NOT ESTABLISHED** | views identical on the diff workload; targeted `pin-triage` run stopped after 2 of 8 sessions (INCONCLUSIVE, `mission-14-3-5-4`) | offline only: keeps keyword-free exceptional records (needles visible 1/6 -> 6/6 on 6 fixtures) |
| Zero additional AI inference for deterministic local optimization | SUPPORTED by design and test (no model/network code in the reducer path) | `last7/reduce.py`, `last7/gateway.py`; local latency table above | local operations only; not comparable to task latency |
| Universal superiority / savings on other workloads / token-to-quota conversion | **NOT CLAIMED** | | |
