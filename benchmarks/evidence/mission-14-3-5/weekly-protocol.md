# Multi-user weekly validation protocol (design only; nothing run, nothing uploaded)

Evidence classes are never merged: OBSERVATIONAL (`last7 quota evidence`, any ordinary session) vs CONTROLLED (this protocol).

1. Participation: informed, opt-in, per person; each uses only their own account. No account pooling, no sharing of credentials, no automatic upload; the participant reviews the exported JSON (counts, percentages, times, hashed ids only) and sends it themselves.
2. Workload: one frozen task list per participant (same tasks, same prompts, acceptance checks hidden from the model and never edited after freeze). Tasks cover small output, large output, new-file review, failing tests, structured report, information-dense output, ordinary success; no task is dropped if LAST7 loses or does not engage.
3. Arms: Native, Native Optimized, RTK, Context Mode, LAST7. Reviewed install per competitor; one config per arm, identical model/effort/permissions (`models` in the export must be a single value).
4. Conditions: account idle (no other client/device) during a run; weekly and 5-hour reset not crossed; sessions with a window reset, a second model or overlapping sessions are excluded by `eligible_for_controlled_comparison=false`.
5. Randomization: per participant, arm order by a seeded permutation of blocks (balanced ABBA-style for two arms, Latin square for five), seed published before the first run; participants do not choose the order.
6. Measures: accepted tasks (independent check) per weekly point and per 5-hour point, tool calls, recovery reads, wall time, cost_usd as corroboration only. Tokens are never converted to quota.
7. Analysis: per-participant block differences, then a random-effects mean with a t-interval across participants; report quantization (1-pt readings, shared-boundary telescoping), the null-simulation false-positive rate, and every inconclusive participant. Decision: claim only what the lower interval bound supports; no pooling of participants into one account-level series.
8. Sizing (from 14.3.4, unchanged): weekly effect >=25% needs ~15 native weekly points per participant; 15% needs >25. Total weekly spend per participant ~26 points at a 25% effect. A pilot using ordinary sessions only estimates native points/day.
