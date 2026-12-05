# LAST7

**New Agent. Same Mission.**

An open-source, local-first CLI that helps developers transfer project context
between AI coding agents when usage limits, interrupted sessions, or context
loss occur. Zero runtime dependencies. No API keys, accounts, telemetry, or network access.

## The problem

When one coding agent (Claude Code, OpenAI Codex, Cursor, Gemini CLI, ...) runs
out of usage or loses context, the next one starts blind. LAST7 inspects the
project and writes a single Markdown file, `LAST7.md`, that any agent or human
can read to pick up where the last session stopped.

## Origin

I had 7% of my Claude Code weekly usage left.
So I decided to build a tool that helps developers
continue working when their AI coding sessions end.

## Install

Requires Python 3.10+.

```bash
git clone https://github.com/vasabiiagent/last7.git
cd last7
python3 -m pip install .        # or: python3 -m pip install -e .  (development)
```

Or run without installing: `python3 -m last7`.

## Quick start

```bash
cd your-project
last7 --goal "Implement authentication" \
      --note "Login works; registration still fails" \
      --next "Add registration integration tests"
```

This writes `LAST7.md`. Give that file to your next agent.

```text
last7                      # generate LAST7.md in the current directory
last7 --path ./project     # inspect another directory
last7 --output handoff.md  # choose the output file
last7 --dry-run            # print the handoff, write nothing
last7 --force              # overwrite an existing handoff
last7 --note "a" --note "b"   # --note and --next can be repeated
```

An existing output file is never overwritten without `--force`.
Exit codes: 0 success, 1 output exists, 2 bad path, 3 write error.

## What the handoff contains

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

## Supported environments

Python 3.10+ and Git (optional) on macOS, Linux, and Windows. Developed and
tested on macOS only; other platforms are untested.

## Privacy model and limitations

- Reads file names and metadata; does not copy source code, diffs, or commit messages.
- Skips `.env*`, private keys, credential files, `secrets/`, `.git`, `node_modules`,
  virtual environments, build output, binary files, and symlinks. Respects `.gitignore` in Git repos.
- Redacts common secret patterns (tokens, keys, passwords, URL credentials) and
  your home directory path in generated text and your notes.
- Git is called read-only, with timeouts and no shell. No network requests. Nothing is uploaded.
- **Secret detection is best-effort and not perfect. Review `LAST7.md` before sharing it.**
- LAST7 cannot see AI conversation history, remaining usage, or agent memory.
  Scans are bounded (5000 files, 10 s); large projects may be partial.
- `LAST7.md` is in this repo's `.gitignore`; add it to yours if you don't want to commit it.

## Development

```bash
python3 -m unittest discover -s tests -v
python3 -m last7 --dry-run
```

## Contributing

Issues and pull requests are welcome. Keep it small: standard library only,
tests for every change, no network access, no telemetry.

## License

MIT. See [LICENSE](LICENSE).
