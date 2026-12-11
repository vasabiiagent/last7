# Mission 14.3.5.2 — bounded live competition (12 sessions, diff-review, subscription auth, n=2/arm: descriptive only)
Workload chosen for applicability (only frozen workload whose ~35 KB `git diff` output exceeds the host persistence limit, so every optimizer can act), not performance. Order frozen before running (preflight.json): N D1 Gx | D2 A Gp | Gp A D2 | Gx D1 N. All 12 valid, all 12 accepted (6/6 independent grader). Spend $1.067 of $3.60; max session $0.203 (cap $0.30). No reset, stop or invalid evidence. Gx/Gp = same `G` hooks with a read-only runtime from the evaluated commit / b01a3fc; the PreToolUse/PostToolUse hook layer is current code in both.

| arm | cost/accepted task (2 runs) | total tokens | uncached | tool calls | wall s | diff delivered | engagement |
|---|---|---|---|---|---|---|---|
| Native | .088 .096 | 137k 133k | 15.1k 16.9k | 11 17 | 28 30 | 2.3 KB (host-persisted) | none; recovery reads 2, 0 |
| Native Optimized | .087 .081 | 99.6k 99.2k | 16.0k 14.4k | 8 7 | 27 26 | 2.3 KB (host-persisted) | none; recovery 2, 2 |
| RTK | .077 .074 | 110k 76k | 13.5k 13.2k | 7 5 | 24 25 | 8.6 KB | engaged both |
| Context Mode | .203 .127 | 284k 236k | 40.1k 22.8k | 17 10 | 33 29 | 0.5 KB | 3 and 5 CM tool calls; 0 reduced results |
| LAST7 pre-APEX | .059 .057 | 56.2k 56.0k | 11.3k 11.0k | 4 4 | 14.7 14.3 | 9.0 KB | gateway engaged both; recovery 0 |
| LAST7 APEX | .059 .058 | 55.9k 56.1k | 11.6k 11.2k | 4 4 | 13.9 14.9 | 9.0 KB | gateway engaged both; recovery 0 |

APEX vs pre-APEX: no difference (delivered view byte-identical, preflight; cost .0588 vs .0581 mean, tokens within 0.6%). APEX incremental value on this workload: none measured; expected, since APEX does not touch the structured-diff path.
Observational quota (account-wide, 1-pt steps, not attributable, no reset seen): 5h 9% -> 20%, weekly 55% -> 56% over the 12 sessions. Not used for any savings claim; token and cost differences are never converted to quota.
