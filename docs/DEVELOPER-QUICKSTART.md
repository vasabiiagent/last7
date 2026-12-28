# LAST7 Developer Quickstart

A first-run guide for a developer evaluating LAST7 with Claude Code.

> This guide reflects the repository's current documented path. It does not imply that every optimization is active on every host or workflow. Run the compatibility matrix before enabling experimental features.

## 1. What you need

- macOS or Linux for the documented supported path.
- Python supported by the current release (check the release notes and package metadata).
- Git and a project repository.
- Claude Code installed and working.
- Permission to modify the current project's Claude Code hook settings.

Windows x64 is currently a Preview: CI-validated, but a live Claude Code session has not been verified. Do not treat Preview as full support.

## 2. Install LAST7

Use the installation instructions in the repository README for the current release. Review installer source before running it if you prefer a manual trust check.

After installation, open a new terminal if your PATH was updated and run:

```sh
last7 --version
last7 doctor
```

Expected result: the installed version is printed and doctor reports the environment checks. If the command is not found, follow the PATH repair printed by the installer; do not guess a path.

## 3. Preview before changing project settings

From the root of a Git project:

```sh
last7 try
```

This is a read-only preview based on recent Git diff content. It compares character counts before and after and checks recoverability. It does not install hooks and does not measure token savings.

If there is no suitable diff, use:

```sh
last7 demo
```

The demo is synthetic. Do not present it as a real project benchmark.

## 4. Activate the documented Claude Code workflow

From the project root:

```sh
last7 guard install --claude --profile adaptive
```

Review the install output. Restart Claude Code in that project so its hooks load.

Important:
- Installed does not mean optimization is engaged.
- Check LAST7 status and Claude Code's /status and /hooks.
- Managed policies and per-session overrides may affect effective behavior.
- Adaptive/optimization behavior is experimental and opt-in where indicated by the compatibility documentation.
- Do not widen permissions or disable safety controls to make an integration work.

## 5. Work, then inspect local reports

Use Claude Code normally on a task you are authorized to share. Then inspect available local information:

```sh
last7 report --concise
last7 report --format markdown
last7 receipt --format json --output receipt.json
last7 receipt --svg receipt.svg
```

Reports and receipts are local exports. Some detailed reports may include mission titles and evidence. Inspect every export before sharing it. Existing exports do not automatically become public.

For a minimal preview summary:

```sh
last7 try --share
```

This prints a summary for you to review and post yourself. It contains character counts, not token savings. Nothing is uploaded automatically.

## 6. Understand the three states

- **Installed:** the CLI is present and doctor checks pass. This alone does not optimize anything.
- **Observing:** the supported hooks are configured and observe eligible workflow events.
- **Gateway engaged:** only applies when the relevant opt-in gateway feature is configured and actually engaged. Do not infer it from installation or observation.

Use the local status output and current compatibility documentation to verify the state on your machine.

## 7. Compatibility before claims

Run:

```sh
last7 agents
```

Use the compatibility matrix in docs/COMPATIBILITY.md. At the time this guide was prepared:
- Claude Code has the primary documented live path; feature-level support labels still vary.
- Codex hook integration is experimental / not fully supported.
- Cursor integration is unsupported.
- Windows x64 is Preview, not live-session verified.

Never advertise an integration as supported solely because a handoff file or fixture exists.

## 8. Uninstall and rollback

Before changing or removing an installation, read the current uninstall and recovery instructions. The uninstall command previews project changes before applying them:

```sh
last7 uninstall
```

Read the proposed changes before confirming. Preserve local data you need.

## 9. Contribute or reproduce

- Questions and product ideas: GitHub Discussions.
- Reproducible bugs and scoped work: GitHub Issues.
- Code and documentation: Pull Requests after reading CONTRIBUTING.md.
- Independent evaluation: follow docs/PUBLIC-ARENA.md and docs/ARENA-SUBMISSION-TEMPLATE.md.

A useful report includes LAST7 version, host/agent version, OS, exact generic workflow, what was expected, what happened, and whether the result can be reproduced. Never attach prompts, source code, credentials, private repository details, full command output, or customer data without explicit authorization and careful redaction.

## 10. Five-minute completion checklist

- [ ] LAST7 installed and version verified.
- [ ] Doctor completed; any warnings understood.
- [ ] Read-only try/demo completed.
- [ ] Claude Code hooks installed only after reviewing the change.
- [ ] Claude Code restarted and actual state verified.
- [ ] A real authorized workflow completed.
- [ ] Local report reviewed for sensitive information.
- [ ] Any shared evidence explicitly approved by its owner.

If a step fails, report the exact step and sanitized error. Do not claim success from a green installation check alone.
