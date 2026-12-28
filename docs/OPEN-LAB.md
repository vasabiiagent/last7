# LAST7 Open Lab

**Don't just use LAST7. Help test, improve and extend it.**

Open Lab is the public participation path for developers who want to evaluate LAST7, reproduce results, report failures, improve integrations, or contribute code and documentation.

LAST7 remains MIT-licensed, local-first and free to use. Participation does not require an account inside LAST7, telemetry, a payment, or a public endorsement.

## Pick your path

| Path | Time | Cost | Your outcome |
|---|---:|---:|---|
| Quick Explorer | ~5 minutes | Free; no AI calls | Inspect a real diff and share a privacy-safe character-count summary |
| First Workflow | ~10–20 minutes | Existing agent/provider usage | Install, diagnose, activate the documented Claude Code path, and inspect local status |
| Independent Tester | A few hours | Your own provider usage | Run balanced Native vs LAST7 trials and submit wins, losses or inconclusive results |
| Builder | Flexible | Free | Improve docs, tests, integrations, issue triage or code |
| Research Contributor | Days | Your own compute/provider usage | Publish a reproducible workload and independent correctness checks |

## 1. Quick Explorer — no installation required

If LAST7 is already installed:

```sh
last7 try
last7 try --share
```

This is a read-only preview. It compares character counts from recent Git diffs and checks recoverability. It does **not** measure token savings, cost savings or quality. The share command prints a summary; it does not upload or post anything.

If there is no suitable diff:

```sh
last7 demo
```

The demo is synthetic. Label it synthetic if you share it.

## 2. Install and verify

Current documented release quickstart (check the README for the latest version and platform status):

macOS / Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/vasabiiagent/last7/v0.10.1/scripts/install.sh | sh
last7 --version
last7 doctor
```

Windows x64 PowerShell:

```powershell
irm https://raw.githubusercontent.com/vasabiiagent/last7/v0.10.1/scripts/install.ps1 | iex
last7 --version
last7 doctor
```

Windows x64 is Preview: CI-validated, but a live Claude Code session has not been accepted. See [Compatibility](COMPATIBILITY.md).

Read the installer before executing it if you prefer. No administrator rights are required. LAST7 core has zero runtime dependencies and makes no external AI calls or telemetry requests.

## 3. Activate the documented Claude Code workflow

From the root of a project you control:

```sh
last7 try
last7 guard install --claude --profile adaptive
```

Review the proposed project-local settings, approve the change, then restart Claude Code in that project.

Verify actual state:

```sh
last7 agents
last7 doctor
last7 status
last7 value
```

Important:
- Installed does not mean engaged.
- Read the compatibility matrix. Individual features have different evidence levels.
- Adaptive/reduction/gateway features are opt-in and some are experimental.
- LAST7 does not grant permissions. Never broaden permissions or disable safety controls to make a test pass.
- Codex hook support remains experimental; Cursor is unsupported.
- Follow [Usage](USAGE.md) and [Compatibility](COMPATIBILITY.md).

## 4. Work, inspect, then decide what to share

Complete a real task you are authorized to evaluate. Then:

```sh
last7 report --concise
last7 receipt --format json --output receipt.json
last7 receipt --svg receipt.svg
```

These are local files. Inspect them before sharing. Detailed reports can include mission titles and evidence. Do not share raw reports without review.

The receipt explicitly states that token savings are not measured when no baseline exists; account-wide quota changes are not attributed to a mission. Missing measurements are not zero.

## 5. Join the Public Arena

Official thread: [GitHub Discussion #10](https://github.com/vasabiiagent/last7/discussions/10)

Challenge: [GitHub Discussion #9](https://github.com/vasabiiagent/last7/discussions/9)

Run the protocol in [Public Arena](PUBLIC-ARENA.md). Use the [submission template](ARENA-SUBMISSION-TEMPLATE.md). Publish losses, failures and inconclusive results too. An independent submission is not counted as independently replicated until another unaffiliated person reproduces it.

## 6. Build with us

Choose a focused contribution:
- Integration compatibility research and fixture tests.
- False-positive / false-negative reports with sanitized counts.
- Reproducible benchmark workloads and independent correctness tests.
- Documentation, installation and onboarding improvements.
- UX and accessibility improvements.
- Core code and security review.

Before starting a large change, open an issue or discussion. Read [CONTRIBUTING.md](../CONTRIBUTING.md). Keep PRs focused, include tests, preserve zero-network/no-telemetry invariants, and never include prompts, source, tool output, credentials, private repository details or customer data.

## 7. How contributions become part of LAST7

1. **Propose:** explain the user problem and expected outcome.
2. **Reproduce:** provide a minimal, privacy-safe test case.
3. **Discuss:** maintainers and community review trade-offs.
4. **Build:** submit a focused PR with tests and documentation.
5. **Verify:** CI and maintainer review; integration claims must match tested reality.
6. **Ship:** maintainers decide merge and release timing.
7. **Learn:** report outcomes and update the roadmap.

Community input influences priorities. Maintainers retain responsibility for security, architecture, merge and release decisions. No paid bounty, revenue share, equity, or contributor compensation is implied unless separately agreed in writing.

## 8. Privacy and evidence rules

- No automatic uploads or telemetry.
- Do not post raw prompts, source code, full tool output, credentials, account/quota details, local paths, repository names or private customer data.
- Use only measurements actually available.
- Label provider-reported, locally measured, derived and estimated values distinctly.
- Character counts are not token counts.
- A demo is not a real-world benchmark.
- A maintainer result is not an independent community result.

## What to tell us

A useful contribution says:
- What you tried (generic description).
- LAST7 and agent versions.
- OS and environment.
- Expected vs actual behavior.
- Reproduction steps.
- What was measured and what was not.
- Whether you are affiliated with LAST7 or a compared tool.

**The best contribution is not a star. It is a result another developer can reproduce.**
