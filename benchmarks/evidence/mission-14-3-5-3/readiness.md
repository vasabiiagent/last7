# Mission 14.3.5.3 — offline preparation (no live session; approval required)
Preserved untouched: all 14.3.5.2 results (APEX == pre-APEX on diff-review; no APEX incremental value there).

## C1 APEX vs pre-APEX — new frozen workload `pin-triage` (benchmarks/challenges/pin-triage; registered 7 tests; starter fails 4/7, reference passes 7/7; harness controls pass)
Authored to exercise APEX's mechanisms (keyword-free exceptional records in a templated build log: build.py 19.8 KB; dense inventory: inventory.py 23.2 KB). It tests the mechanism end to end; it is NOT a representativeness claim, and no existing frozen workload separates APEX from pre-APEX (offline sweep: audit-triage, incident-triage identical views; suite-triage differs only on a failing run the hook never touches). Prompt, data (gen_data.py seed 14353), acceptance fixed now.
Offline through the real hook chain (needles = the facts the task needs): pre-APEX build.py 1/3 visible (1,856 B), inventory.py 0/3 visible (6,171 B, previewed); APEX build.py 3/3 (2,118 B), inventory.py 3/3 delivered unchanged (23,226 B = native). So APEX trades bytes for visibility on inventory: expected live effect = fewer recovery reads/turns but more input tokens; sign of cost is unknown.
Recovery exact where reduced (sha-equal spill). Pre-APEX hooks run from an immutable tree built from b01a3fc (blob-verified, read-only, Read/Edit denied to the model); configs differ only in that path.

## C2 APEX vs strongest applicable competitor — existing workload suite-triage (`python3 check.py`, exit 1, 42 KB verbose failing report)
Selected because LAST7 failed to engage there (12.4.1: R reduced 0; the hook acts only on successful commands) and RTK 1.3.0 is a verified no-op on it, leaving Context Mode 2.2.12 as the only applicable competitor. HONEST CAVEAT: 12.4.1 also recorded Context Mode cut_results=0 and 0 tool calls: all arms behaved as native. Expected outcome is inactive vs inactive (low information). The runnable workloads where LAST7 lost offline (pytest-fail, git-diff-large) are not available: pytest is not installed (no new dependencies) and no 178 KB live diff workload exists.

## Exact schedule (8 sessions; frozen order; arm R = reduce hooks, no gateway; D2 = Context Mode)
 1 pin-triage-01 Rx | 2 pin-triage-02 Rp | 3 pin-triage-03 Rp | 4 pin-triage-04 Rx | 5 suite-triage-01 Rx | 6 suite-triage-02 D2 | 7 suite-triage-03 D2 | 8 suite-triage-04 Rx
Same model, effort, 12 turns, 240 s, sandbox, deny rules and exact-command gate (build.py, inventory.py, check.py) in every session. Subscription auth only. n=2 per cell: descriptive only.
Measure: independent acceptance, total/uncached provider tokens, cost per accepted task incl. failures, tool calls, recovery reads, wall time, engagement. Stop on invalid evidence, security failure, reset, or budget.
## Budget
Cap $0.30/session, $2.40 aggregate (hard). Expected (from 14.3.5.2 sessions of $0.06-0.20): about $0.6-1.2. Quota: observational only; 5h about 8 points, weekly about 1 (estimate scaled from 14.3.5.2: 11 points over 12 sessions). Weekly savings remain UNMEASURED.
## Blockers
1. Live execution code is deliberately not written (needs approval; ~30 lines reusing arena14352.report/execute). 2. C2 is low-information (see caveat); alternative if approved: drop C2 and run C1 at n=4/arm (8 sessions). 3. RTK has no applicable workload in C2.
