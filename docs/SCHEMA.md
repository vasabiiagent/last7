# LAST7 JSON schema

`last7 --format json` (or `both`) writes `LAST7.json`. `schema` is `last7.handoff`;
`schema_version` is `MAJOR.MINOR`: minor versions only add fields, a major bump may break readers.
Current: **1.0**. Markdown is rendered from the same model, with the same privacy filters.

| Field | Type | Meaning |
|---|---|---|
| `schema`, `schema_version` | string | identifies the format |
| `generator` | `{name, version}` | tool that wrote it |
| `generated_at` | string (UTC ISO 8601) | |
| `compact` | bool | `--compact` was used |
| `project` | object | **observed**: `name`, `languages`, `stacks[{name,evidence[]}]`, `frameworks[...]`, `manifests[]`, `config_files[]`, `test_config[]`, `entry_points[]`, `agent_instruction_files[]`, `total_files`, `total_bytes`, `skipped`, `truncated`, `gitignore_respected` |
| `git` | object or null | **observed**: `branch`, `commit`, `recent_commits[]`, `diffstat_staged`, `diffstat_unstaged`. `null` means Git was unavailable (unknown, not "clean") |
| `changed_files` | object | **observed**: `staged`, `modified`, `added`, `deleted`, `untracked`: arrays of paths |
| `structure` | string[] | directory outline (empty in compact mode) |
| `tasks` | `{items[{path,line,tag,confidence}], total}` | heuristic; `confidence` is `high` or `low` |
| `user_context` | `{goal, notes[]}` | **user-supplied**, unverified |
| `unverified_claims` | string[] | **user-supplied** claims LAST7 has not checked |
| `next_actions` | `{user[], suggested[]}` | developer's actions vs. deterministic suggestions |
| `warnings` | string[] | incomplete scan, missing Git, etc. |
| `resume_instructions` | string[] | guidance for the next agent |

Compact mode keeps `user_context`, `unverified_claims`, `changed_files`, `next_actions` and `warnings` unchanged.
LAST7 never reports token counts: it has no tokenizer.

Checkpoints (`.last7/checkpoints/<id>.json`) use `schema: "last7.checkpoint"`, version `1.0`, with
`id`, `created_at`, `project{name,identity}`, `git{branch,commit}`, `changed_files`, `diffstat`, `goal`,
`notes`, `unverified_claims`, `next_actions`, `task_comment_count`.
