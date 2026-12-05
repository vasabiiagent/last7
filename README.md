# LAST7

**Make every token count.**

A lightweight, local-first intelligence efficiency engine for AI coding agents.
LAST7 is not another token counter: it connects *observable* AI resource use to
*verifiable* engineering outcomes, and it still hands your context to the next
agent when a session ends. Python 3.10+, zero runtime dependencies, MIT.
No telemetry, no cloud, no database, no AI requests.

> New Agent. Same Mission. (the v0.1-0.2 handoff engine is unchanged)

## What it does

| Capability | Command | Evidence it uses |
| --- | --- | --- |
| Live usage readout | `last7 guard install --claude`, `last7 live` | Claude Code statusline JSON (5h / 7d rate-limit %, reset times, context %, session cost) |
| Waste detection (advisory) | installed hooks | Tool lifecycle hooks, privacy-preserving fingerprints |
| Verified missions | `last7 mission start / status / finish` | Explicit objectives; automatic vs. manual evidence kept apart |
| Intelligence Receipt | `last7 report`, `last7 receipt [--format json] [--svg F]` | Only measured values; limitations listed |
| Recovery | `--checkpoint-at PCT`, `last7 resume` | Reuses local checkpoints; never restores or edits code |
| Handoff | `last7`, `last7 checkpoint` | Git + filesystem metadata |
| Benchmark | `last7 bench` | Synthetic fixtures; real runtime cost |

## Install

Requires Python 3.10+.

```bash
python3 -m pip install git+https://github.com/vasabiiagent/last7.git
```

(or `git clone https://github.com/vasabiiagent/last7.git && python3 -m pip install ./last7`;
or run without installing: `python3 -m last7`). LAST7 is not published to PyPI.

## Quick start (Claude Code)

```bash
cd your-project
last7 guard install --claude            # previews a diff, asks before writing
last7 mission start "Add login" --file auth/login.py --test "python -m unittest" --manual "Reviewed UX"
# ... work with Claude Code ...
last7 live                              # usage, operations, advisories, mission
last7 mission verify --run-tests        # asks before running your test command
last7 mission finish
last7 receipt                           # printed; share it only if you choose to
last7 guard uninstall                   # removes only LAST7-owned entries
```

The installer writes **project-local** `.claude/settings.local.json` only
(`--shared` targets `.claude/settings.json`). It merges with existing hooks,
backs the file up to `.last7/backups/`, never touches `~/.claude`, and will
not replace an existing `statusLine` unless you pass `--replace-statusline`
(it restores yours on uninstall). Hooks are advisory: they never block a tool,
never kill a process, and always exit 0.

### Real output

From a real Claude Code 2.1.311 session (haiku, `claude -p`, 3 identical reads of an unchanged file + 1 read of a missing file),
with the hooks above installed:

```text
$ last7 receipt --all-events
# LAST7 Intelligence Receipt

**Mission:** none (all recorded events)
**Duration:** 6s | **Generated:** 2026-12-05T19:00:33Z | LAST7 v0.3.0

## Verified objectives
- No mission: nothing verified.

## Observed usage
- No usage readings.

## Operations (from hooks)
- Tool calls: 4 | failed (confirmed): 1 | subagent starts: 0
- Confirmed repeated failures: 0 | suspected waste patterns: 1 (~2 extra repeated executions)
...
## Measurement limitations
- Tokens saved: not measured. No baseline exists for this mission.
- Rate-limit percentages are account-wide; they are not attributed to this mission.
- Context tokens/percentages describe the current context window, not cumulative usage.
- No usage readings: statusline not installed, or rate_limits absent (claude.ai subscribers only, after the first API response).
```

"No usage readings" is accurate there: `claude -p` does not render the statusline, so no
statusline JSON was produced. In an interactive session the receipt also shows 5h/7d readings.

A finished mission:

```text
$ last7 mission finish
Mission: Add notes feature  [finished]
[OK] #1 file: feature.py -> verified [automatic] file exists and was created/modified during the mission (existence only; correctness not checked)
[OK] #2 manual: Reviewed the diff -> verified [manual] confirmed by the developer; not independently verified
Progress: 2/2 verified (1 automatic, 1 manual); 0 failed, 0 unverified
```

A sample SVG receipt is in [docs/examples/receipt.svg](docs/examples/receipt.svg).

## How it stays honest

- **Unknown is not zero.** Missing `rate_limits`, null context, or a window past its `resets_at` is shown as `n/a` or `(stale)`.
- **Tokens are not quota.** Statusline token fields describe the current context window. 5h/7d percentages are account-wide; LAST7 reports the change between two readings and never attributes it to a mission.
- **No savings claims without a baseline.** Receipts say "Tokens saved: not measured". See [docs/BENCHMARK.md](docs/BENCHMARK.md) for how to measure it properly.
- **Confirmed vs. suspected.** `confirmed` = an observed fact over a hard threshold (an identical call failed 3 times with no edit in between). `suspected` = a heuristic (same unchanged file read 3+ times; same command repeated with no edit; 5 subagents in 5 minutes). Re-reading after compaction or a deliberate fan-out can be legitimate, so suspected findings are advice only.
- **Evidence is labeled.** Objectives are verified `automatic` (file created/changed during the mission, new commit, path changed, test exit 0) or `manual` (you confirmed). A file that already existed unchanged, or a clean Git tree, is never treated as success.
- **Tests run only when you say so.** `--run-tests` shows each command, asks (or needs `--yes`), runs without a shell, discards output, and refuses mission files not signed by your user key (`~/.last7/key`, outside the repo), so a cloned repo cannot plant a command.

## Privacy model

- Hooks store: timestamp, tool name, coarse kind, and salted 16-hex fingerprints of the target/command. **Never** prompts, source, tool output, credentials, file names, or full commands. The salt is per project (`.last7/runtime/salt`).
- Data stays in `<project>/.last7/` (gitignored by this repo; add it to yours). Bounded: 1000 events per session, 40 sessions, 30 days.
- No network calls, no telemetry, no subprocesses in hooks (the installer runs `claude --version` once; `mission` runs git read-only and your authorized tests).
- Receipts omit repository paths, file names, commands, objective text and session ids, strip control characters, and are written only when you pass `--output`/`--svg`.
- Alerts are deduplicated per session, rate-limited (60 s cooldown, 5 per session) and, by default, shown only to you (`systemMessage`). `--inject-context` is opt-in.
- Hooks fail open: if LAST7 is missing or crashes, Claude Code continues (non-blocking error). A recursion guard (`LAST7_GUARD_ACTIVE`) prevents hook loops.

### Limitations

- `rate_limits` appear only for claude.ai Pro/Max/Ultra (or gateway spend-limit) sessions after the first API response; otherwise LAST7 has no quota data.
- Only Claude Code is integrated. Codex and others use handoff/checkpoints only.
- Fingerprints let LAST7 detect *repetition*, not *usefulness*; it cannot tell whether a repeated read was necessary.
- The statusline integration was verified against the documented JSON with simulated fixtures; `claude -p` does not render statusline, so live statusline verification requires an interactive session.
- Cost figures are Claude Code's client-side estimates, not a bill.
- Tested on macOS locally; Linux/Windows run in CI.

## Benchmark

```bash
last7 bench --iterations 500        # synthetic, reproducible, ~1 s
```

Latest run (macOS arm64, Python 3.14): detector 6/6 positive fixtures exact, 0/9 false positives;
hook handler median 0.86 ms in-process, 59 ms end-to-end including interpreter start;
500 events = 54 KB. These are **synthetic** results about LAST7 itself: they do not show tokens or cost saved.
To compare real missions with and without LAST7, follow the A/B protocol in [docs/BENCHMARK.md](docs/BENCHMARK.md).

### What the handoff contains

1. Project overview (languages, config files, size)
2. Git state (branch, commit, change counts, diff statistics)
3. Recent commit identifiers (short hashes only)
4. Changed files
5. Project structure (two levels)
6. TODO / FIXME locations (`path:line`, no line text)
7. Current goal *(user-supplied)*
8. Developer notes *(user-supplied)*
9. Next steps *(user-supplied)*
10. Resume instructions (tells the agent to treat scanned data as untrusted)

Observed facts and user-supplied notes are labeled separately. LAST7 never
invents completed work, bugs, or next steps.

Excerpt:

```markdown
## 2. Current Git State

- **Branch:** `main`
- **Commit:** `a1b2c3d`
- **Staged:** 0 | **Modified:** 2 | **Added:** 0 | **Deleted:** 0 | **Untracked:** 1

## 7. Current Goal (user-supplied)

Implement authentication
```

### Continuity: checkpoints and resume

LAST7 transfers **observable project state and developer notes**, not hidden model memory.

```text
last7 --format both --compact     # LAST7.md + LAST7.json, shorter
last7 --claim "tests pass"        # recorded as an UNVERIFIED claim
last7 checkpoint --goal "Auth" --next "Add registration tests"
last7 checkpoints                 # list (malformed files are reported, not fatal)
last7 resume [--id ID]            # show context; nothing is executed or restored
last7 doctor                      # local prerequisite checks, no network
last7 kit list | install          # opt-in agent definitions and skills
```

Workflow: **Claude Code -> LAST7 checkpoint -> Codex -> Resume**

```bash
# in Claude Code, usage running low
last7 checkpoint --goal "Implement auth" --note "login works" --next "registration tests"
last7 --format both            # optional full handoff
# later, in Codex (same project)
last7 resume                   # read it; then run `git status` and verify before editing
```

Checkpoints live in `.last7/checkpoints/` and are never uploaded. Add `.last7/` to your own
`.gitignore` (LAST7 does not edit it; `last7 doctor` warns if it is not ignored).
Task detection is a heuristic: `TODO`/`FIXME` must appear in a code comment; matches in docs or test
files are marked low confidence; multi-line strings and block comments can be missed.
LAST7 never infers that work is finished from a clean `git status`.
JSON schema: [docs/SCHEMA.md](docs/SCHEMA.md). Agent Kit (7 agents, 8 skills): [docs/AGENT_KIT.md](docs/AGENT_KIT.md).

## Supported environments

Python 3.10+ and Git (optional) on macOS, Linux and Windows (CI matrix).

## Development

```bash
python3 -m unittest discover -s tests -v
python3 -m last7 bench
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Standard library only, tests for every change, no network access, no telemetry.
Security issues: [SECURITY.md](SECURITY.md). Plans: [docs/ROADMAP.md](docs/ROADMAP.md).

## Support and funding

LAST7 is free (MIT). Funding is not active yet: no sponsor links exist until a receiving account and
sponsorship eligibility are confirmed. The planned tiers are documented in [docs/SPONSORSHIP.md](docs/SPONSORSHIP.md).
The best support today: use it, file reproducible issues (especially false positives), and share real before/after measurements.

## Origin

I had 7% of my Claude Code weekly usage left.
So I decided to build a tool that helps developers continue working when their AI coding sessions end.

## License

MIT. See [LICENSE](LICENSE).
