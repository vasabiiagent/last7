# Mission 14.3.5 — APEX (offline; no live session executed)

## Confirmed bottlenecks (from code + 14.3.4 evidence)
1. Generic preview hid keyword-free exceptional records (documented limit in tests) -> forced recovery turns.
2. Every recovery meant reading the whole spill: omission markers carried no original line numbers.
3. Information-dense output was previewed anyway; hidden lines were mostly distinct content.
4. The command the model issued (authorized task context) was ignored when choosing lines to keep.
5. 14.3.4: 5h saving (28.6% point, ~10% lower bound) is tied to one workload / host-persisting mechanism; weekly UNMEASURABLE. Unchanged by this mission.

## Implemented (last7/apex.py, wired in reduce.py and gateway.py)
rare-shape record retention (cap 40), command-term lines (selective, cap 20), density gate (deliver unchanged below host limit when hidden lines are mostly distinct), `original lines a-b` in every omission marker, advisory STANDARD/ADAPTIVE/SURVIVAL profile and measured/estimated/projected capacity (`last7 quota apex`), session evidence schema 2 (models, window resets, `eligible_for_controlled_comparison`, consistency summary). No inference, no new dependency, exit status/spill/sha path untouched.

## Before -> after (benchmarks/apex_eval.py; 6 fixed fixtures, deterministic proxy, my fixtures, not model behaviour)
needles visible 1/6 -> 6/6; hidden-needle recovery turns 5 -> 0; chars to read for recovery 137,429 -> 0; delivered chars 9,084 -> 30,841 (dense fixture now delivered unchanged: +21,249 chars). Reducer latency ~6 ms per 28 KB output. Net token/quota effect: UNMEASURED; delivered chars rose, so offline this is a precision gain, not a size gain.

## Rejected (no measurable incremental value)
profile-driven automatic reducer thresholds (needs a quota read in the hook; quota link unmeasurable); cache/context heuristics beyond existing signals; any telemetry/upload.

## Live budget (needs separate approval)
Competitive: 5 arms x 7 workloads x 3 randomized repeats = 105 short sessions on one participant; smallest credible slice 5 arms x 3 informative workloads (large-quiet-exception-like, dense, failing tests) x 3 = 45. Quota: per weekly-protocol.md, ~26 weekly pts and ~310 5h pts (14.3.4). RTK/Context Mode installs remain NOT TESTED until reviewed.
