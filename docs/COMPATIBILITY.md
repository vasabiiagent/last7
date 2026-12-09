# Compatibility

Labels: VERIFIED LIVE, TESTED WITH FIXTURES, EXPERIMENTAL, UNSUPPORTED, NOT AVAILABLE.
Run `last7 agents` for the matrix on your machine. Historical evidence references Claude Code 2.1.311 and Codex CLI 0.174.0. The hardened candidate was tested offline.

| Feature | Claude Code | Codex | Cursor |
| --- | --- | --- | --- |
| Post-tool observation | TESTED WITH FIXTURES | EXPERIMENTAL | UNSUPPORTED |
| Pre-tool advisory (`--optimize`) | TESTED WITH FIXTURES | EXPERIMENTAL | UNSUPPORTED |
| Compaction/session reset | TESTED WITH FIXTURES | EXPERIMENTAL | UNSUPPORTED |
| Usage statusline | TESTED WITH FIXTURES | UNSUPPORTED | UNSUPPORTED |
| Intelligence status (`last7`) | TESTED WITH FIXTURES | UNSUPPORTED (no verified usage source) | UNSUPPORTED |
| Preserve / continue / share | TESTED WITH FIXTURES | TESTED WITH FIXTURES | TESTED WITH FIXTURES |
| Checkpoint / handoff | TESTED WITH FIXTURES | TESTED WITH FIXTURES | TESTED WITH FIXTURES |
| Project-local install | TESTED WITH FIXTURES | UNSUPPORTED | UNSUPPORTED |
| Blocking a tool / substituting results | UNSUPPORTED | UNSUPPORTED | UNSUPPORTED |

One historical Claude Code session recorded a reuse advisory and a reply containing its decision word. The raw stream is unavailable, the original prompt supplied the decision word as an example, and the hardened advisory has fixture coverage only. [Historical delivery record](../benchmarks/evidence/live-advisory-delivery.json)

## What was observed
- Claude Code 2.1.311: hook behavior is exercised by fixtures that follow the documented stdin/stdout contract.
- Codex 0.174.0: the binary exposes hook events (`PreToolUse`, `PostToolUse`, `PreCompact`, `PostCompact`, `SessionStart`) and a hook-trust gate (`--dangerously-bypass-hook-trust`). The normalization helper has fixture coverage only and is outside the shipped hook dispatch. Codex hook installation is unsupported.
- Cursor has no Guard adapter. Local checkpoint JSON and handoff text can be used independently of the provider.
