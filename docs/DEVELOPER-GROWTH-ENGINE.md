# LAST7 Developer Growth Engine — Execution Specification

Status: Proposed implementation plan
Owner: LAST7 maintainers
Scope: Open Infrastructure & Developer Ecosystem + Product-led Viral Distribution
Baseline reviewed: `main`, LAST7 v0.10.1
No production deployment or runtime behavior is changed by this document.

## Strategic outcome

Create one compounding developer-growth loop:

**Discover → Install → Activate → Measure → Verify → Share → Contribute → Improve → Repeat**

The two engines are one system:
- Open Infrastructure makes LAST7 easy to adopt, integrate, test, extend, and contribute to.
- Product-led distribution turns genuine, privacy-safe outcomes into evidence that developers can share voluntarily.

The goal is repeated real usage and independent evidence, not stars, vanity downloads, or fabricated savings claims.

## Current verified baseline

From the current `main` branch documentation:
- LAST7 v0.10.1 is an MIT-licensed, local-first Python CLI with zero runtime dependencies, no telemetry, and no model/network calls in the core.
- Claude Code is the primary supported live integration. Some features are experimental and opt-in.
- Codex handoff text and kit support exist, but the compatibility document labels Codex hook integration experimental/unsupported; do not market Codex hooks as supported.
- Cursor adapter is unsupported/planned; do not claim an integration exists.
- Existing developer entry points include `last7 doctor`, `last7 try`, `last7 try --share`, `last7 report`, `last7 receipt`, `last7 agents`, `last7 kit`, and the GitHub Public Arena.
- Existing reports/receipts are local exports. Review before sharing; some detailed reports can contain mission titles and evidence.
- Existing Public Arena protocol explicitly requires same task/model/starting state, independent correctness checks, balanced pairs, provider-reported tokens, actual vs estimated cost labels, and disclosure of failures and confounders.
- The public Arena currently records zero independent submissions. Maintainer historical results are one workload family and must not be generalized.

Primary references:
- `README.md`
- `docs/COMPATIBILITY.md`
- `docs/USAGE.md`
- `docs/ECONOMICS.md`
- `docs/BENCHMARK.md`
- `docs/PUBLIC-ARENA.md`
- `CONTRIBUTING.md`

## Engine 1 — Open Infrastructure & Developer Ecosystem

### Objective

Move from a standalone repository toward a dependable component in AI-development workflows, without adding integrations merely for marketing.

### Priority order

**O1. Make the verified path excellent (first).**
- Keep Claude Code as the first-class, documented integration.
- Add a version-pinned, 5-minute quickstart with prerequisites, install, doctor, activation, first eligible workflow, verification, uninstall/rollback, and troubleshooting.
- Clearly distinguish Installed, Observing, and Gateway Engaged.
- Add an integration status matrix to the website/docs that mirrors `docs/COMPATIBILITY.md`.

**O2. Validate the next integration before building it.**
- Candidate: Codex CLI, because the repository already has handoff/kit concepts and the compatibility document identifies experimental hook events.
- First deliverable is a compatibility spike, not a public launch claim:
  1. Pin supported Codex CLI version(s).
  2. Map lifecycle events and trust/permission semantics.
  3. Prove install, activation, fail-open behavior, uninstall and rollback in a disposable environment.
  4. Confirm no permissions are widened and no prompts/source/credentials are collected.
  5. Add fixture tests and a live acceptance test.
- Only after the gate passes may it be labeled Experimental or Supported.
- Cursor and other agents remain backlog candidates until demand and technical fit are demonstrated.

**O3. Create a small extension contract, not a speculative SDK.**
- Define a provider adapter interface only after a second provider integration has passed validation.
- Keep core provider-neutral and standard-library-only.
- Document event schema, capability declarations, compatibility tests, security constraints, and versioning.
- Do not add network access, telemetry, external AI calls, or runtime dependencies to core.

**O4. Open Lab participation.**
- Reuse GitHub Discussions, Issues, Pull Requests, and the existing Public Arena.
- Invite participation in five tracks: integrations, reproducible testing, documentation, UX, and research.
- Community votes inform demand; maintainers retain security, architecture, merge, and release responsibility.
- No bounty or paid contributor promise without confirmed funding, scope, acceptance criteria, payment terms, and IP/licensing terms.

### Engine 1 acceptance gates

- A new developer can install and verify the currently supported path from docs without founder intervention.
- Compatibility labels match tested reality.
- One next-provider spike has reproducible evidence and explicit pass/fail criteria.
- A contribution can move from proposal to reviewed PR to shipped release with a public status.
- Core privacy and zero-network invariants remain intact.

## Engine 2 — Product-led Viral Distribution

### Objective

Turn real product use into a voluntary, reproducible, privacy-safe artifact that can educate the next developer and invite them to try LAST7.

### Build on existing functionality

Do not duplicate existing commands. Current commands already provide:
- `last7 try` and `last7 try --share`: read-only local preview/share summary, character counts only, token savings explicitly not measured.
- `last7 report`: Markdown/JSON/HTML local reports.
- `last7 receipt`: JSON/SVG local receipts.
- Public Arena: independent benchmark protocol and public submission thread.

### Viral MVP — Evidence Card v1

Build a new, explicitly opt-in export that summarizes only safe, reproducible fields. It must be a new presentation layer over existing verified measurements, not a new measurement claim.

Proposed fields:
- LAST7 version and report schema version.
- Integration/provider and compatibility status.
- Workload category chosen by user (not repository name).
- Arm labels and trial counts.
- Correctness outcome and independent-check description.
- Provider-reported token values only when available.
- Cost labeled actual or estimated, with price source/date.
- Wall time and tool calls when measured.
- Output integrity/recovery status.
- Baseline, methodology, confounders, failures and negative results.
- Explicit `not measured` for unavailable metrics.
- Link to reproduction protocol and voluntary Public Arena submission.

Never include by default:
- Source code, prompts, tool output, file paths, repository names, branch names, commit hashes, local usernames, credentials, account/quota details, mission titles, or raw session data.
- A claim that character reduction equals token savings.
- Inferred savings, universal performance claims, or unattributed customer/provider billing impact.

### User flow

1. Developer runs a real workflow with LAST7.
2. LAST7 detects which metrics are genuinely available; missing data stays missing.
3. User runs an explicit command such as `last7 evidence preview`.
4. Preview shows every field and a privacy checklist.
5. User explicitly approves export; nothing is uploaded automatically.
6. User can save Markdown/HTML/SVG/JSON locally.
7. User may optionally publish to GitHub Public Arena or share the static report link themselves.
8. A recipient can inspect methodology and reproduce the result.
9. Recipient installs LAST7 and repeats the workflow.

No automatic cloud upload or public publishing in v1.

### Evidence Card acceptance gates

- Unit tests prove secret/path/prompt/repository-name exclusion.
- Missing metrics render as `not measured`, never zero.
- Character counts cannot be labeled token savings.
- Estimated cost is never labeled actual cost.
- The report carries version, workload, baseline, trial count, correctness, method and limitations.
- Negative/inconclusive results are publishable.
- Export is opt-in and local by default.
- At least one independent developer can reproduce the workflow before a public performance claim is promoted.

## Combined execution sequence

### Sprint A — Adoption foundation
1. Audit README install path and quickstart against v0.10.1.
2. Align website and repository compatibility claims.
3. Create a 5-minute first-success walkthrough for the verified Claude Code path.
4. Add clear links to Open Lab and Public Arena.
5. Run fresh-machine acceptance checks on macOS and Linux; Windows claims remain Preview until live acceptance.

### Sprint B — Evidence Card v1
1. Design schema from existing safe receipt fields.
2. Implement preview-only first.
3. Add privacy filtering and adversarial tests.
4. Add explicit local export approval.
5. Add example reports from synthetic data, visibly labeled synthetic.
6. Conduct one internal real-workflow validation.
7. Invite independent testers; publish no external result until verified.

### Sprint C — Ecosystem expansion
1. Run Codex compatibility spike.
2. Publish pass/fail evidence.
3. If accepted, ship experimental adapter and version-pinned docs.
4. Only then define provider adapter contract / SDK.
5. Add further integrations only from measured user demand.

## Distribution loop and channels

- GitHub README / Discussions / Public Arena: primary technical acquisition and proof.
- X / LinkedIn / Dev.to / Substack: explain one measured problem and link to reproducible test.
- Creator partners: give them a reproducible demo kit; no scripted or fabricated testimonials.
- Open Lab: turn user-reported friction into roadmap and contributions.
- Integration partners: co-publish only after integration works and both parties approve claims.

Each public post should link to one action: install, reproduce, contribute, or request an assessment. Avoid mixing all CTAs in one post.

## Weekly operating dashboard

Track separately:
- README → install-intent clicks (if measured with privacy-safe, consented analytics).
- Successful installs (only where consent-based measurement exists; otherwise report unknown).
- First successful activation.
- Repeat usage / returning contributors.
- Evidence cards generated locally (do not imply uploads).
- Public Arena submissions: submitted, reproducible, independently replicated.
- Accepted contributions and shipped integrations.
- Referral visits and installs (only if privacy-safe attribution is implemented).
- Paid assessments, sponsorship contracts signed, cash invoiced, cash received.
- Refunds, delivery status, and customer satisfaction.

Do not treat stars, impressions, downloads, votes, or unverified screenshots as active users or product-market fit.

## Explicit non-goals for this phase

- Building a full hosted Lovable-style builder.
- Building a cloud dashboard or user accounts.
- Automatic telemetry or uploading project/session data.
- Claiming support for Codex hooks, Cursor, or other agents before acceptance.
- Adding an SDK before a second integration proves the abstraction.
- Launching affiliate commissions before attribution, payout and legal terms are ready.
- Paywalling the MIT core or inventing subscription features that do not exist.

## First 10 execution tickets

1. **DEV-01:** Fresh-machine Claude Code install/activation acceptance checklist.
2. **DEV-02:** Website/docs compatibility parity audit.
3. **DEV-03:** 5-minute first-success tutorial and troubleshooting flow.
4. **VIR-01:** Evidence Card schema and field classification.
5. **VIR-02:** Privacy-safe preview renderer.
6. **VIR-03:** Explicit local export and opt-in approval.
7. **VIR-04:** Synthetic example card and reproduction link.
8. **ARENA-01:** Independent tester recruitment brief and submission workflow.
9. **INT-01:** Codex compatibility spike with no public support claim.
10. **OPEN-01:** Open Lab issue triage and contributor onboarding.

## Launch rule

Do not announce a new integration, token/cost savings, automatic report, referral programme, or paid capability until its acceptance gate has passed. Ship small, reproducible improvements; keep negative results visible.
