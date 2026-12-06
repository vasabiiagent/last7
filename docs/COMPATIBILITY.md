# Compatibility

Labels: VERIFIED LIVE, TESTED WITH FIXTURES, EXPERIMENTAL, UNSUPPORTED, NOT AVAILABLE.
Run `last7 agents` for the matrix on your machine. Checked 2026-12-06 with Claude Code 2.1.311 and Codex CLI 0.174.0; Cursor was not installed.

| Feature | Claude Code | Codex | Cursor |
| --- | --- | --- | --- |
| Post-tool observation | TESTED WITH FIXTURES | EXPERIMENTAL | UNSUPPORTED |
| Pre-tool advisory (`--optimize`) | TESTED WITH FIXTURES | EXPERIMENTAL | UNSUPPORTED |
| Compaction/session reset | TESTED WITH FIXTURES | EXPERIMENTAL | UNSUPPORTED |
| Usage statusline | TESTED WITH FIXTURES | UNSUPPORTED | UNSUPPORTED |
| Checkpoint / handoff | TESTED WITH FIXTURES | TESTED WITH FIXTURES | TESTED WITH FIXTURES |
| Project-local install | TESTED WITH FIXTURES | UNSUPPORTED | UNSUPPORTED |
| Blocking a tool / substituting results | UNSUPPORTED | UNSUPPORTED | UNSUPPORTED |

Nothing here is VERIFIED LIVE for the new PreToolUse advisory: no live session has confirmed that the model receives the advisory text.

## What was observed
- Claude Code 2.1.311: hook behavior is exercised by fixtures that follow the documented stdin/stdout contract.
- Codex 0.174.0: the binary exposes hook events (`PreToolUse`, `PostToolUse`, `PreCompact`, `PostCompact`, `SessionStart`) and a hook-trust gate (`--dangerously-bypass-hook-trust`). The payload contract and tool names were NOT verified, so the adapter is EXPERIMENTAL and has no installer. LAST7 will not write Codex hook config or bypass trust.
- Cursor: not installed here; no adapter. Handoff works because it only reads Git and notes.
