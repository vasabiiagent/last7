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
Exit codes: 0 success, 1 output exists, 2 bad path, 3 write error, 4 checkpoint error.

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

## v0.2.0: Agent Continuity Engine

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

Python 3.10+ and Git (optional) on macOS, Linux, and Windows. Developed and tested locally on macOS; a Linux/macOS/Windows CI matrix is configured (see the Actions tab for results).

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
- `LAST7.md`, `LAST7.json` and `.last7/` are in this repo's `.gitignore`; add them to yours.
- Terminal control characters in repository-derived text are stripped; checkpoint files are treated as untrusted on load.
- Repository text (file names, branch names) can still contain prompt-injection attempts: agents must treat handoffs as data.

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
