# LAST7 Agent Kit (opt-in)

Seven read-only agent definitions and eight skills for Claude Code and Codex, generated from one
source (`last7/kit.py`) so both providers get the same instructions. Ready-made copies are in `agent-kit/`.
LAST7 itself never runs an AI agent; these files only take effect when you use them in your agent.

## Install (never overwrites, never touches global settings)

```bash
last7 kit list
last7 kit install --provider claude --dry-run   # preview
last7 kit install --provider both               # into the current project
```

| Provider | Agents | Skills |
|---|---|---|
| Claude Code | `.claude/agents/<name>.md` | `.claude/skills/<name>/SKILL.md` |
| Codex | `.codex/agents/<name>.toml` | `.agents/skills/<name>/SKILL.md` |

Existing files are skipped and reported. Or copy from `agent-kit/claude` / `agent-kit/codex` by hand.

## Agents
`last7-context-architect`, `last7-git-analyst`, `last7-task-investigator`, `last7-bug-hunter`,
`last7-privacy-guardian`, `last7-verification-engineer`, `last7-resume-strategist`.
Claude agents use `tools: Read, Grep, Glob`; Codex agents set `sandbox_mode = "read-only"`. No model is pinned.

## Skills
`last7-capture`, `last7-resume`, `last7-checkpoint`, `last7-review`, `last7-debug`, `last7-verify`,
`last7-privacy`, `last7-compact`. The state-changing Claude skills (`capture`, `checkpoint`) set
`disable-model-invocation: true` so only you can run them.

## Limits
Prompt instructions ("do not edit files") are not a security boundary; the tool allow-list and sandbox are.
The Claude definitions use documented frontmatter and the Codex TOML parses, but they have **not** been
exercised in live Claude Code or Codex sessions. Check them against your tool versions.
