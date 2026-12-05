# Changelog

## 0.2.0

- Task detection is comment-aware; matches carry `high`/`low` confidence and non-comment mentions are ignored (counted in warnings).
- Evidence-based detection of Python, JS/TS, React, Rust, Go, manifests, test config, entry points and existing agent instruction files.
- Handoff separates observed facts, user-supplied context, unverified claims (`--claim`) and next actions (user vs. suggested). Scan warnings added.
- `--format markdown|json|both`, `--compact`; documented JSON schema (`docs/SCHEMA.md`).
- Local checkpoints: `last7 checkpoint`, `last7 checkpoints`, `last7 resume` (stored in `.last7/checkpoints/`).
- `last7 doctor` (no network), `last7 kit list|install`, NO_COLOR-aware output.
- Opt-in Agent Kit: 7 read-only agent definitions and 8 skills for Claude Code and Codex (`agent-kit/`, `docs/AGENT_KIT.md`).
- Hardening: control-character stripping, more secret shapes and sensitive names, symlink-safe checkpoint paths, malformed checkpoint handling.
- CI matrix (Linux, macOS, Windows). v0.1.0 behavior and exit codes preserved.

## 0.1.0

- Initial release: `LAST7.md` handoff generator.
