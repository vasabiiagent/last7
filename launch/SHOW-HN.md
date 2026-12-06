# SHOW-HN

**Audience:** Hacker News readers; technical, skeptical.

**Publication requirements: NOT VERIFIED.** Before posting, read the venue's current rules on self-promotion, account age and disclosure. Do not post until the maintainer has approved destination and text.

**Headline:** Show HN: LAST7, a local-first efficiency layer for AI coding agents

## Message

I built a local-first tool that helps coding agents recover interrupted work and flags avoidable repeated operations. Stdlib-only Python, no telemetry, no model calls. Advisory only: it never blocks a tool. Honest limits: Claude Code hooks are fixture-tested, Codex is experimental, Cursor is unsupported, and my own benchmark did not show a measurable saving yet.

## Demo / evidence

`last7 demo` (synthetic, clearly labeled) and `last7 agents`. **Evidence you may cite (measured, local):** core decision 0.16 ms median (1000-event ledger); end-to-end hook 14 ms median incl. Python startup; 198 tests pass offline. **Do not cite savings:** the economic benchmark is inconclusive (docs/EFFICIENCY.md).

**Link:** https://github.com/vasabiiagent/last7

**Call to action:** Try it on a throwaway project and tell us what breaks.
