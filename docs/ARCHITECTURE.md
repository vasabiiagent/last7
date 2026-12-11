# Architecture and security (v0.8.1)

LAST7 is local-first Python 3.10+ with **zero runtime dependencies, zero telemetry and no model or network calls**. Everything below is deterministic code reading local data.

## Pieces
- **Hooks** (`last7 guard install --claude`, opt-in, project-local `.claude/settings.local.json`): observe tool events into `.last7/runtime` (metadata, hashes and counts; no prompts or file contents).
- **Reducer** (`--reduce`): PostToolUse rewrite of large (>= 8,000 chars) successful plain-text Bash output. Keeps head, tail, diagnostic lines, and (APEX rules, `last7/apex.py`) one-off exceptional records, lines naming the command's own arguments, and original line numbers on every omission marker; delivers dense output unchanged. Structured views for tables, verbose test reports, `git diff` and `git log`.
- **Gateway** (`--gateway`): PreToolUse rewrite of a few strictly recognized read-only commands (`git diff`, `git log` with a short option allowlist; `pytest` / `python3 -m pytest`) to `guard exec`, which runs the original exactly once (no shell), keeps exit status, spills the exact bytes and prints a reduced view with the original's byte count and sha256, **before** Claude Code persists large output itself.
- **Profiles** (`--profile standard|adaptive|survival`): bundles of the opt-in flags above (standard: only the flags you give; adaptive: reduce + gateway; survival: adaptive plus context injection and a progress checkpoint threshold; see `last7 guard --help`). `last7 quota apex` reports an advisory STANDARD / ADAPTIVE / SURVIVAL pressure level and separate measured / estimated / projected capacity. LAST7 never changes your model, effort, permissions or task scope, and never resets or bypasses provider limits.
- **Quota intelligence** (`last7 quota`): account-wide, quantized statusline readings with explicit uncertainty; no per-task quota cost is ever invented and tokens are never converted to quota.

## Safety properties (tested)
Fail open: any uncertainty, error, foreign rewriting hook, unsupported syntax, unreadable configuration, missing permission visibility, storage problem or hash mismatch delivers the original output unchanged. Failures, interrupted and image output, JSON and binary-like output are never reduced. Exit status is preserved. Kill switches: `LAST7_NO_REDUCE=1`, `LAST7_NO_GATEWAY=1`, or empty files `.last7/runtime/reduce.off` / `gateway.off`. Uninstall removes only LAST7-owned entries and leaves your own settings byte-identical (`last7 guard uninstall`).

## Spill files, tampering and permission visibility (read before enabling `--reduce`)
- Spill files live in `.last7/runtime/spill/`: directory 0700, files 0600, content-addressed by sha256 prefix, at most 5 MB per file and 20 MB per directory, 7-day expiry, symlinks refused.
- **Tampering:** anything that can write inside your project (including the agent, if you allow it to edit `.last7`) can alter a spill file after it is written. Defenses: the gateway view carries the original's sha256 so the content can be verified (`shasum -a 256 <spill>`); on reuse, an existing file is trusted only if its bytes and 0600 mode are exact (otherwise replaced); a symlink at the path is refused and the output is delivered unmodified. The reducer (PostToolUse) view does not carry a hash. **Recommended:** deny the agent `Edit(.last7/runtime/events/**)`-style access to LAST7 internals as the benchmark harness does, and treat recovered text as untrusted data.
- **Permission visibility:** the gateway only rewrites a command that your own Claude Code permission rules visibly authorize, and stands down when it cannot see them (managed or unreadable settings, other PreToolUse rewriters). The reducer stands down whenever any other PostToolUse hook may apply to Bash. Neither widens what the agent is allowed to run.
- **Unsafe configurations (do not release or run):** `--gateway` together with another tool that rewrites the same Bash commands; `.last7` made writable to an untrusted process; running with a reduced-output spill directory on a shared multi-user path.
- Benchmark-only isolation (read-only runtime tree outside the repo, OS sandbox, exact-command gate) is a measurement harness, not a product requirement.

## Privacy
Local files only. `.env`, key and credential files are skipped by Time Machine; shared receipts and evidence exports contain counts, percentages, hashed ids and times, never prompts, code, paths or credentials. Nothing is uploaded by LAST7.
