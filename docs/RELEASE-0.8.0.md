# LAST7 v0.8.0 (Experimental Early Access)

MIT licensed, local-first, zero telemetry, zero runtime dependencies. No external AI requests. Funding stays voluntary ([support](SPONSORSHIP.md)).

## What is new

- **Active loop prevention (opt-in, experimental).** `last7 guard intervene --on` denies, once, a Bash command that already failed 3+ times identically with no edit or other change between. Max 3 denials per session, 10 s cooldown, network/service/credential/VCS/verification commands exempt. `--allow-once` and `--off` override; `LAST7_NO_INTERVENE=1` disables. Requires `last7 guard install --claude --optimize`.
- **Waste prevention (advisory only).** Redundant identical searches, repeated reads, oversized prior output (64 KB+). Advisories are deduplicated and capped at 300 characters. `confirmed_prevented` is always 0.
- **Precision next action (advisory only).** `last7 guard status` recommends a next step from verification evidence, never from agent statements. The hook emits only urgent advice.
- Benchmark harness: arms A native, B advisory, C active, hash-pinned acceptance kept outside workspaces, Docker-isolated grading with a digest-pinned image, init-event capture, counterbalanced schedule.

Advisory mode remains the default. Nothing here runs unless you install the hooks, and intervention needs a second explicit opt-in.

## 10-second demo

`python3 docs/examples/circuit-breaker-demo.py` runs LAST7's real hook code against a synthetic fixture in a temporary directory: three identical failures, then advisory vs active behaviour, one allowed retry, and a reset after an edit. It is a **controlled demonstration**, not a live session.

## Benchmark methodology

- Sonnet 4.6, low effort, Claude Code 2.1.311, 8 turns, 180 s, $0.35 estimated cost cap per session, claude.ai subscription.
- Order A → C → C → A (counterbalanced), identical task, configuration and acceptance criteria.
- Candidate tools: Read, Glob, Grep, Edit, Write. No Bash and no MCP servers in the measured task, `--restricted`, a disposable workspace without credentials.
- Independent grading in Docker (`python:3.12-alpine`, pinned by digest, no network, read-only filesystem). Acceptance tests live outside the workspace.
- Every session records provider protocol checks, sanitized init metadata, tokens, cache, estimated cost, time, tool calls, repeated and failed operations, hook calls and hook time.

## Results (task: export-reconciliation, n = 2 per arm)

| Trial | Arm | Est. cost | Output tok | Cache read | Cache create | Time | Hook time | Acceptance |
|---|---|---|---|---|---|---|---|---|
| 01-A | native | $0.0946 | 1,786 | 23,277 | 10,140 | 23.5 s | 0 | passed |
| 01-C | LAST7 active | $0.0613 | 1,910 | 29,725 | 3,949 | 24.1 s | 0.77 s | passed |
| 02-C | LAST7 active | $0.0609 | 1,882 | 29,711 | 3,950 | 22.7 s | 0.94 s | passed |
| 02-A | native | $0.0612 | 1,899 | 29,725 | 3,965 | 23.0 s | 0 | passed |

Raw data: [`mission-09-4-6-results.json`](../benchmarks/evidence/mission-09-4-6-results.json). Earlier attempts are kept: [blocked, no grader](../benchmarks/evidence/mission-09-4-1-blocked.json), [protocol-mismatch canary](../benchmarks/evidence/mission-09-4-2-canary.json), [valid ledger-sync canary](../benchmarks/evidence/mission-09-4-4-canary.json).

**Verdict: INCONCLUSIVE.** All four sessions were valid and passed acceptance. LAST7 produced 0 advisories and 0 interventions, because the task had no repeated reads, failures or large outputs.

## Limitations (please read)

- **Cache difference.** The first native session ran with a cold cache. Its extra cost is cache creation, not model behavior. Compare only the three warm sessions, which differ by less than $0.0005.
- **No live intervention evidence.** The circuit breaker has been exercised only on fixtures and unit tests. It has not fired in a live session, so savings, ROI and prevention are unproven.
- Costs are token-price estimates from the provider stream, not subscription charges. Two sessions per arm cannot support statistics.
- The measured task had no Bash tool, so failed-operation recovery was not exercised.
- Candidate isolation is a restricted host workspace with no execution tool, not an OS sandbox.
- Competitors (RTK, Context Mode and others) were not tested. No competitor claim is made.
- Earlier pilots in [EFFICIENCY.md](EFFICIENCY.md) are exploratory and do not qualify under the hardened protocol.
- Remaining subscription usage cannot be queried.

## Contribute evidence

Real-world data is the missing piece. If you run v0.8.0 with `--optimize` (and optionally `intervene --on`), `last7 guard status --json` produces local counts only: denials, overrides, advisories, hook overhead. Open an issue with those counts, your agent and model, rough session cost from your provider, and whether the task succeeded. Do not include code, prompts, file paths or secrets. LAST7 never uploads anything; sharing is your choice.

## Install

From a checkout: `git clone https://github.com/vasabiiagent/last7 && pipx install ./last7`, then `last7 status --demo`. Remove with `last7 guard uninstall` and `pipx uninstall last7`.
