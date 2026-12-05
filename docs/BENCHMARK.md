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

## Real A/B protocol: with vs. without LAST7

Goal: measure whether LAST7's advisories change real consumption for a task. One run
per arm is an anecdote; use several.

1. **Pick a task** with a mechanical success check (a test suite or script that exits 0). Pin the starting commit.
2. **Control (no LAST7):** fresh clone at the pinned commit, no LAST7 hooks. Start `claude` with the same model, effort and prompt. Record start/end time and, from `/cost` or the statusline, session cost and the 5h/7d percentages before and after (note: percentages are account-wide, so run nothing else on the account).
3. **Treatment (LAST7):** fresh clone at the same commit, `last7 guard install --claude`, `last7 mission start "<task>" --test "<success command>"`, same prompt. At the end run `last7 mission finish --run-tests` and `last7 receipt --format json`.
4. **Outcome first:** compare *verified outcome* (success command exit code, objective count) before any cost number. A cheaper failed run is not a saving.
5. **Compare** session cost, wall time, tool calls, failed calls and suspected-waste counts. Repeat at least 5 times per arm, alternate order, and report medians and the spread. Model nondeterminism is large; if the spread overlaps, say "no measurable difference".
6. **Report** Claude Code version, model, plan type, task, and every limitation. Do not attribute account-wide 5h/7d changes to a single run unless nothing else used the account.

Confounders: prompt-cache warmth, time of day, plan limits, model updates, and the fact that advisories only help if the agent or you act on them.
