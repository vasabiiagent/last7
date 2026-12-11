# LAST7 v0.8.1 (Experimental Early Access)

MIT licensed, local-first, zero telemetry, zero runtime dependencies, no external AI requests. Nothing is uploaded, ever.

## What v0.8.1 is, and is not

v0.8.1 makes the v0.8.0 hooks faster and the circuit breaker's message more useful. In this release the reducer and gateway are measured on **one workload family** (see [ECONOMICS.md](ECONOMICS.md)): about 35% fewer provider tokens, 25.6% lower cost per accepted task and 28.6% lower observed five-hour consumption for the pre-APEX bundle. **Weekly savings are unmeasured, APEX's own benefit is not established, and nothing here is a universal claim.** The sections below on the circuit breaker remain inconclusive.

## Measured (offline, reproducible)

| Change | Measurement | Result |
|---|---|---|
| Direct `guard hook` dispatch, lazy imports, incremental waste analysis with a validated fallback | Median wall time of the production-style command `python -I -m last7 guard hook --optimize`, 20 / 200 / 2,000 pre-filled events | about 62 ms before, about 28 to 30 ms after (about 54% lower); growth with session length about 4 ms before, about 2 ms after |
| Equivalence | 40 seeded random sessions (6,269 hook calls) replayed through v0.8.0 and the new code | outputs, event logs and alert state byte-identical |
| Hook time inside live sessions (preliminary, n=1) | `report-trace`, same task | about 38 ms/call (current) vs about 128 ms/call (v0.8.0) |

Not improved: in-process handler time per call was slightly higher on a replay of real local sessions (0.60 ms vs 0.37 ms median), because the incremental state is written after each event. Whole-process time is still lower because imports dominate.

## Circuit breaker: what was actually observed

- **Live, controlled mechanism test (not an economic benchmark).** In one Claude Code session using the real `PreToolUse` hook, three identical failing commands were recorded, LAST7 denied the fourth call, and the model then retried the identical command twice (both allowed by design). `runs.log` showed 5 physical executions, not the 4 that was planned: the prompt allowed a final attempt after a block. The deny worked; the planned count did not hold.
- **Why retries followed (inferred, not proven):** the v0.8.0 message ended with "run it again (it will be allowed)". v0.8.1 replaces it with short guidance built only from fixed text, the exit code and a fixed failure class (not found, permission, timeout, import error, test failure). No command text or raw output is stored or shown. Offline tests do not show the model will change strategy.
- Isolation for these runs: OS sandbox with no unsandboxed fallback, no network, private paths denied for Bash and file tools (six sentinel probes blocked).

## Earlier (0.8.0-era circuit-breaker) economic benchmarks: all inconclusive

| Run | Task | Result |
|---|---|---|
| Mission 09.4 (4 sessions) | `export-reconciliation` | all accepted, 0 advisories, 0 interventions, inconclusive ([details](RELEASE-0.8.0.md)) |
| Gate 02.1 (1 pair) | `alloc-orders` | both accepted; cost $0.0356 native vs $0.0363 LAST7 active; 0 repeats, 0 interventions |
| Mission 11.3.1 (3 sessions, 1 each) | `report-trace` | all accepted; $0.0576 native, $0.0642 v0.8.0, $0.0416 v0.8.1; 0 repeats, 0 advisories, 0 interventions; differences are not attributable to LAST7 |
| Real local sessions, replay | 517 tool calls | 0 repeated reads, 0 repeated identical failures, 0 large outputs; 0 advisories from either version |

- LAST7 has never been shown to reduce tokens, cost or quota. In every valid session it had nothing to act on.
- Quota (5-hour or weekly) was never measured. No subscription saving can be inferred from token estimates.
- No competitor was installed or tested. RTK and Context Mode are identity-verified in `benchmarks/competitors.json` and remain NOT TESTED.
- One invalid trial is kept separately (`benchmarks/evidence/mission-11-1/gate02-trial1-A-result.json`): the grader rejected the sandbox metadata directory `.claude/.cc-writes`. The grader now accepts only that exact empty directory.
- Read reuse is advisory only. A synthetic replay (10 scenarios, 0 false positives) is not real-session evidence; no read-denying feature exists.

## Install, demo, remove

```sh
pipx install git+https://github.com/vasabiiagent/last7.git@v0.8.1   # after the v0.8.1 tag is published
last7 guard install --claude --optimize                              # advisory hooks; intervention stays off
python3 docs/examples/circuit-breaker-demo.py                        # offline, about 1 s, synthetic fixture
last7 guard intervene --on                                           # optional: opt-in circuit breaker
last7 guard uninstall                                                # remove hooks; then: pipx uninstall last7
```

## Contribute

Run the benchmark and unit suites with `python3 -m unittest discover -s tests` and `python3 -m unittest benchmarks.test_harness benchmarks.test_verification`. Evidence and negative results are welcome; see the [Early Adopter program](EARLY-ADOPTERS.md). Please do not claim savings without paired, accepted, same-task measurements.


## Payments and what is NOT proven (read before relying on any claim)
- **Everything is free.** MIT, no keys, no paywall, no subscription, no usage limits. An optional one-time 5 USDT payment (TRON TRC20, default, or BNB Smart Chain BEP20) is available through `last7 buy`; both receiving addresses are owner-confirmed. See [PURCHASE.md](PURCHASE.md).
- **No payment to LAST7 has been verified end to end.** The on-chain verification engines were tested against offline fixtures and run read-only against real third-party transfers on both chains; no payment to the configured addresses has been received or checked. A confirmed transfer is never proof of purchaser identity.
- **Weekly quota savings are UNMEASURED.** The 28.6% five-hour reduction (14 vs 10 points, audited lower bound about 10%) is one controlled series on one workload family for the pre-APEX bundle; the 1.40x capacity figure is a projection.
- **APEX's incremental benefit is NOT established.** On the diff workload APEX and pre-APEX delivered identical views; the one targeted run stopped after 2 of 8 sessions and is inconclusive.
- **Compatibility:** verified only on Claude Code 2.1.311, macOS, Python 3.10+, `Bash` tool. Linux and Windows live behavior, other Claude Code versions, Codex, Cursor and Antigravity are unverified, experimental or planned.
- Full evidence, claim ledger and every negative or inconclusive result: [ECONOMICS.md](ECONOMICS.md).
