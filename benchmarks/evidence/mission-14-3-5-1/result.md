# Mission 14.3.5.1 — offline validation gate (no live session)

## Harness blockers
test_harness failures (diff-review, -b, -c) pre-date APEX (same on b01a3fc). Cause: the positive-control branch had no case for review challenges (no solution file), so the "passing" candidate was the unchanged starter. Fix: the control credits every planted defect, ground truth read via `ast` from each acceptance.py. Acceptance suites unchanged; negative control (starter fails) and invalid-deliverable control unchanged. 29/29 pass.

## Tier 1 evidence
tier1.json (51-session completed run) and tier1-failed-attempt.json (the earlier INVALID stop, status protocol_mismatch) both kept. Checked for paths/emails/credentials: none (only token counts). Committed unmodified.

## Adapters (pinned, reused, not reinstalled)
RTK 1.3.0: `rtk --version` ok, hook sha256 matches RTK_HOOK_SHA256. CM 2.2.12: git HEAD == pinned commit 5c27a9d7. LIMIT: rivals.RTK_SHA256 (f815ede4...) is not the extracted binary's sha (86e575f1...) and is not enforced anywhere; it is probably the release-archive hash and is unverifiable offline. Binary identity rests on version output + pinned hook until the archive is re-hashed.

## APEX correctness (tests/test_apex.py EndToEnd, 414/414 main suite)
exact recovery of every hidden `original lines a-b` range from the spill; spill 0600 in 0700 project-isolated dir; command text never appears in the view; interrupted/foreign-hook/small cases untouched; fail-open unchanged; export carries hashed ids and numbers only.

## Incremental value of APEX vs pre-APEX (b01a3fc), arena14 vs RTK (offline, bytes, 9 RTK-applicable workloads)
Identical on 7/9; npm-build-ok +24 B (line-numbered markers); git-status not engaged (the pre-APEX run in a temporary worktree delivered 0 B, a worktree artifact, not a product result). APEX adds nothing on RTK-style workloads. Its gain exists only on keyword-free exceptional records and dense logs (apex_eval: needles 1/6 -> 6/6), which no existing live workload exercises. Pre-existing (14.1, not APEX): last7_new delivers 50,148 B on git-diff-large vs last7_old 35,045 B and RTK 36,161 B: LAST7 loses there on bytes. Preserved.

## Smallest staged live comparison (NOT run; needs separate approval)
Arms (6): N native, NO native-optimized, RTK 1.3.0, CM 2.2.12, L7-pre (b01a3fc worktree), L7-APEX (03131b5+). Same model/effort/permissions; fresh workspace per session; arm order per workload = seeded Latin square (seed fixed before running).
Stage A (quality/cost/tools/recovery/time; quota readings recorded as observation only):
 - W1 diff-review-c (large diff, new-file review; RTK applicable; LAST7 previously won vs native)
 - W2 suite-triage (failing tests; LAST7 may be inactive)
 - W3 billing-window (small output; expected inactive for all optimizers)
 6 arms x 3 workloads x 2 repeats = 36 sessions. Pre-run offline gate: each optimizer's engagement on its workload is checked first; non-engagement is recorded, not hidden.
 Primary: accepted-task rate (independent grader), then cost_usd, provider tokens (reported, never converted to quota), tool calls, recovery reads (`rec`), wall time. n=2 per cell: descriptive only; no significance claim.
Stage B (only if Stage A shows parity of accepted rate and a cost gap worth confirming): one APEX-sensitive frozen workload (large keyword-free log, e.g. incident-triage) L7-pre vs L7-APEX, 2 arms x 4 repeats = 8 sessions, after an offline check that the generic reducer engages.
Total: 44 sessions maximum.

## Resource budget (estimates, scaled from 14.3.3/14.3.4: ~0.49 5h-pt and ~0.05 weekly-pt per 25-s diff session)
Stage A ~18 five-hour points (1 window, idle account, 36 sessions x ~25-60 s, ~0.5-1 h wall) and ~2 weekly points if tasks stay that short; W2/W3 may be multi-turn and cost more: stop rule = abort at 40 five-hour points or any reset/concurrency flag. Stage B ~4-8 five-hour points. Combined cap 45 five-hour points, ~5 weekly points. Quota is NOT a savings result at this n; no quota inference from tokens.

## Distributed weekly validation
weekly-protocol.md (14.3.5) governs. Added operational steps with the existing infrastructure: each participant runs `last7 quota evidence --export FILE` (schema 2, `eligible_for_controlled_comparison` per session), reviews it, and sends it voluntarily; the analyst rejects ineligible sessions, mixed models and window resets; analysis is per-participant ABBA block differences then a random-effects t-interval; target >=15 native weekly points per participant (25% effect) or report INCONCLUSIVE. Nothing is uploaded automatically. Not run.
