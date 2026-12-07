# LAST7 command reference

## Setup and configuration

| Profile | Behavior |
| --- | --- |
| Smart Guard | Records tool observations and emits rate-limited advisories. Installs the statusline when the settings permit it. `--checkpoint-at 90` enables automatic local checkpoints at a measured 90% in either quota window. |
| Monitor Only | Records tool observations and installs the statusline when compatible. Advisory messages, context injection and automatic checkpoints are off. Reports can still show suspected repetition. |
| Continuity Only | Uses manual handoffs and checkpoints. If LAST7 project integration already exists, setup previews its removal before asking for approval. |

`last7 init` inspects the Git root when available and otherwise uses the current directory. Run monitoring, reports and continuity commands from your project root. `last7 settings` shows settings on disk. Check Claude Code's `/status` and `/hooks` for settings that are active in that session. Claude Code's managed policies and per-session overrides can change effective behavior.

Setup uses `.claude/settings.local.json` and an absolute Python path with isolated imports. You can reopen a shell without activating the environment for hooks to run. The installed package must remain at that path. If your statusline belongs to another integration, LAST7 preserves it and configures only the observation hooks. A recovery threshold requires the LAST7 statusline. Existing LAST7 hooks in shared or user settings must be resolved before setting up another copy.

The existing `last7 guard install --claude`, `last7 guard status` and `last7 guard uninstall` commands remain available. Legacy portable commands may depend on PATH, especially with `--shared`. `last7 uninstall` previews project changes before applying them and retains runtime data.

## Live and reports

```sh
last7 live                     # snapshot
last7 live --watch              # refresh in a capable terminal; Ctrl+C to exit
last7 live --plain              # one plain-text snapshot
last7 report --concise
last7 report --detailed
last7 report --format markdown
last7 report --format json --all-events
last7 report --html --output report.html
last7 report --html --output report.html --open --force
last7 receipt --format json --output receipt.json
last7 receipt --svg receipt.svg
```

Use `--include-details` to put local mission details in a receipt. Review reports before sharing because local reports can include mission titles and evidence. All exports stay local until you share them. Files require an explicit path, and existing regular files require `--force`.

- On a supported terminal, `last7 report` displays a dashboard. Redirected output and `--output` default to Markdown. An explicit `--format` works in terminals and scripts.
- Quota fields are account-wide and depend on the session type and Claude Code version. An absent reading is unknown. A reading over ten minutes old, or one past its window reset, appears stale. HTML reports label each quota reading as historical and assess its staleness as of report generation.
- Context utilization describes a context window. Cost figures come from Claude Code's client-side estimate. A report's estimated cost change uses successive retained readings from the same session.
- Dashboard counts cover locally retained records and can span multiple sessions. Repeated operations are detector findings, and suspected waste may be legitimate. Confirmed failures are observed failure events.
- LAST7 has no baseline for tokens saved. Account-wide quota changes cannot be attributed to individual missions.
- Tool hooks retain timestamps, tool names, coarse categories and salted fingerprints. Prompt text, source, full commands and tool output are excluded. Add `.last7/` and `.claude/settings.local.json` to your project ignore rules.

## Missions and recovery

```sh
last7 mission start "Add login" --file login.py --manual "Reviewed the change"
last7 mission status
last7 mission confirm 2
last7 mission finish
last7 checkpoint --goal "Add login" --next "Add registration tests"
last7 checkpoints
last7 resume
last7 --format both --compact
```

A mission can check file changes, Git commits, test exits or manual confirmation. File checks prove existence or modification, with no check of file correctness. Test objectives execute only with explicit authorization and a mission signed by the current user. See `last7 mission --help` for objective options.

Checkpoints and handoff files transfer project state and developer notes. `last7 resume` prints recovery context and leaves code untouched. See [the handoff schema](SCHEMA.md) and [Agent Kit](AGENT_KIT.md).

## Reproduce the README examples

```sh
last7 demo
last7 demo --html docs/examples/report.html --svg docs/examples/receipt.svg --force
```

Both commands use bundled synthetic fixtures. You can copy the dashboard text from stdout or capture it with your terminal recorder. The demo leaves project runtime data untouched. To verify a real Claude Code session, follow [the live verification protocol](BENCHMARK.md).

## Time machine (v0.6.0)

```
last7 snapshot "before refactor"      # manual snapshot
last7 record --yes                    # opt-in; Ctrl-C to stop
last7 timeline
last7 rewind                          # list; then:
last7 rewind <id>                     # preview + integrity check
last7 rewind <id> --to ../restored --yes
last7 replay                          # .last7/replay.html
last7 timemachine-demo                # synthetic offline demo
```
Recovery targets must be new or empty directories outside the project. Add `.last7/` to `.gitignore`.
