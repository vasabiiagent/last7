# DEV-ARTICLE

**Audience:** DEV Community / Hashnode readers.

**Publication requirements: NOT VERIFIED.** Before posting, read the venue's current rules on self-promotion, account age and disclosure. Do not post until the maintainer has approved destination and text.

**Headline:** What happens when coding agents recover context without rebuilding everything?

## Message

Narrative C. Outline: (1) the problem, (2) design: metadata-only ledger, conservative invalidation (edit, compaction, other agent, unknown version), (3) measured overhead, (4) the inconclusive benchmark and why a negative result is published, (5) what is unsupported.

## Demo / evidence

`last7 demo` (synthetic, clearly labeled) and `last7 agents`. **Evidence you may cite (measured, local):** core decision 0.16 ms median (1000-event ledger); end-to-end hook 14 ms median incl. Python startup; 198 tests pass offline. **Do not cite savings:** the economic benchmark is inconclusive (docs/EFFICIENCY.md).

**Link:** https://github.com/vasabiiagent/last7

**Call to action:** Try it on a throwaway project and tell us what breaks.
