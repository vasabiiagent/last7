# Roadmap

Public and tentative. Items move only when they can be built without telemetry,
network access or fabricated metrics.

## Shipped in 0.3.0
Claude Code guard (hooks + statusline), waste detection, verified missions,
Intelligence Receipt, optional threshold checkpoint, synthetic benchmark.

## Next (0.4 candidates)
- Statusline chaining: show the LAST7 segment while running your existing statusline command (needs explicit consent per command).
- Receipt comparison: `last7 compare A B` for the A/B protocol in [BENCHMARK.md](BENCHMARK.md), reporting measured differences with their uncertainty.
- Tunable thresholds in a project-local config file.
- Per-agent (subagent) breakdown in `report`.
- Live verification matrix for more Claude Code versions.

## Later / exploratory
- Codex CLI and other agents, only via documented extension surfaces.
- Mission templates (for example "bug fix", "feature") with suggested objectives.
- Windows-native hook command hardening.

## Non-goals
Killing agent processes, bypassing rate limits, cloud sync, accounts, telemetry,
inferring "task complete" from file existence or a clean Git tree.
