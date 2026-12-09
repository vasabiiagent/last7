# LAST7 v0.7.0 release kit (draft; nothing is published)

## Release title
v0.7.0: Intelligence engine. Know your limits, keep your progress.

## Release notes
See [CHANGELOG](../CHANGELOG.md#070---intelligence-engine-and-continuity). Highlights: `last7` status with a next action, `preserve` / `continue` / `share`, optional Time Machine snapshot on preserve. Bare `last7` no longer writes `LAST7.md` (use `last7 handoff`).

Verification: live-verified on Claude Code 2.1.311 with Haiku 5.5 in one interactive session: 5-hour 32% used, weekly 29% used, context 5%, freshness 28s, reset timestamps, ~$0.01 estimated cost, HEALTHY. Other health states, preserve/continue/share and the rest are fixture-tested. Codex usage monitoring is unsupported; Cursor and Codex get handoffs only.

## GitHub description
Local-first, zero-dependency intelligence for AI coding agents: see usage and context limits, get a next action, and carry progress to the next session. MIT. No telemetry, no AI calls.

## Suggested topics
ai-coding, claude-code, codex, cursor, developer-tools, cli, context-window, token-usage, checkpoint, local-first, python

## Reproducible 15-second demo (offline, synthetic)
```sh
last7 status --demo                       # 0-5s: CAUTION + evidence-based next action
cd "$(mktemp -d)" && last7 preserve --goal "ship parser" --next "fix flaky test"   # 5-10s
last7 continue --for codex                # 10-15s: untrusted-labelled handoff
```

## First 100 Early Adopters issue draft
**Title:** First 100 early adopters: tell us what breaks
**Body:** LAST7 v0.7.0 is out. If you use Claude Code, run `last7 init`, then `last7`, and tell us: (1) did the status match what you saw in your session? (2) was the next action useful? (3) what was confusing? Please share only the sanitized output of `last7 share` (preview first; never paste checkpoints, paths or code). Codex/Cursor users: tell us how `last7 continue` worked in your agent. Bugs and ideas welcome; no star or sharing is expected.

## Contributing
See [CONTRIBUTING](../CONTRIBUTING.md). Run `python3 -m unittest discover -s tests -t .`; keep zero runtime dependencies and zero telemetry; label any new measurement as measured, estimated or unavailable.

## Funding
Voluntary, suggested 15 USDT, never gates features. Wallet addresses unchanged (see `last7 support`).
