# Benchmark

`last7 bench` is a **synthetic** harness. It measures LAST7 itself. It cannot show that
LAST7 saves tokens, money, or time in a real AI coding mission, and no such claim is made.

## Run

```bash
last7 bench --iterations 500        # human-readable
last7 bench --iterations 500 --json # machine-readable
```

Exit code is 1 if any synthetic fixture fails.

## What it measures

| Section | Meaning |
| --- | --- |
| Detector, positive fixtures | Hand-built event sequences that should trigger exactly one finding kind (6 fixtures) |
| Detector, negative fixtures | Normal workflows that must produce no finding: read-edit-read cycles, changing files, re-read after compaction, interleaved edits, per-subagent reads, test re-runs after edits, etc. (9 fixtures) |
| Mission evidence | Pre-existing file is not evidence; new file is; missing file fails; unrun tests and unconfirmed manual objectives stay unverified; a clean tree is not success |
| Hook overhead | In-process handler time per call, and end-to-end `python -m last7 guard hook` time (includes interpreter start, which Claude Code pays per hook) |
| Storage | Events sent vs retained (bounded at 1000/session) and bytes on disk |
| Report generation | Time to build the receipt and render Markdown, JSON and SVG |

## Reference run (not a promise)

macOS arm64, Python 3.14.5, LAST7 0.3.0, `--iterations 500`:

```text
Detector, positive fixtures: 6/6 detected exactly
Detector, negative fixtures: 0/9 false positives
Mission evidence: 3/3 checks passed
Hook, in-process (500 calls): median 0.859 ms, p95 1.323 ms
Hook, end-to-end subprocess (20 runs): median 59.3 ms, p95 83.4 ms
Storage: 500 events sent, 500 retained (bound 1000), 53625 bytes
Report + receipt (md, json, svg) generation: 1.51 ms
```

Fixtures were written by the same author as the heuristics, so 6/6 and 0/9 prove
the code does what its author intended, not that it generalizes. Real false-positive
rates are unknown until users report them (see CONTRIBUTING.md).

## Real A/B validation

The local A/B harness in [benchmarks/README.md](../benchmarks/README.md) compares
Claude Code with and without Smart Guard on fixed coding challenges. It uses
session-scoped provider data, independent acceptance suites and balanced A/B and
B/A ordering. The original pilot outcome and measurement limits are tracked
in [EFFICIENCY.md](EFFICIENCY.md).

## Economic pilot and hardened harness

[EFFICIENCY.md](EFFICIENCY.md) documents the historical pilot, all discovered exclusions and the native-recovery comparison protocol. The historical delivery record is a canary observation with no replayable stream. The original prompt included the decision word, which limits what its appearance in the reply establishes.

| Offline preparation | Purpose |
| --- | --- |
| `python3 -m benchmarks.recovery prepare DIR --scenario slug\|duration\|csvsum --first A1` | Fresh-agent recovery control with the same task facts in the same prompt position, plus checkpoint and resume timing. Use `--first A2` for the reverse order. |
| `python3 -m benchmarks.advisory prepare DIR --scenario forced\|natural --first N` | Compare fixed prompts with Guard disabled and enabled. Use `--first L` for the reverse order. Forced reads exercise advisory delivery. Natural reads are agent-selected. |

The prepare commands do not start an AI session. A future authorized `run` requires `--execute-subscription` for each arm. The runner reserves the attempt before preflight, checks the frozen files and scheduled order, and records the exit code, applied provider settings, grading outcome and private stream digest. A missing or mismatched attempt never enters the validated statistics. Repeated operations use deduplicated provider tool-use IDs. Missing measurements remain unknown.

Coding tasks require a disposable evaluation host with Docker and a trusted, locally available Python image pinned by digest in `LAST7_GRADER_IMAGE`. The harness never pulls an image. It copies bounded, allowlisted deliverables into a read-only mount and runs Python without container networking, with dropped capabilities, as a non-root user. Recovery and natural-waste comparisons happen outside the candidate process. The visible workspace graders must match the operator's fixtures and are never executed. Treat raw attempt files and provider streams as private.

```sh
python3 -m benchmarks.economics --evidence benchmarks/evidence/reconciled-observations.json
```

This command reports validated and historical observations separately. Add `--suite DIR` for operator-owned attempt directories. The original summaries remain archived. Costs are API-equivalent estimates, and no subscription quotas, billing impact or general savings can be inferred.

## Docker grading check and live hook test

- `LAST7_GRADER_IMAGE=<repo>@sha256:<digest> python -m benchmarks.docker_check` exercises the real container path (pass, fail, no network, read-only filesystem). CI runs it in the `docker-grading` job against a digest-pinned `python:3.13-slim`.
- Smallest live hook test (one short session, uses your subscription; requires Claude Code 2.1.311): `python3 -m benchmarks.delivery --execute-subscription --claude-version 2.1.311 --max-turns 4`. Verdicts are `NOT_EMITTED`, `EMITTED` or `DELIVERED_TO_MODEL`. Not yet run.
