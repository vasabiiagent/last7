# LAST7 Evidence Card v1 — Data Contract and Privacy Specification

Status: Design specification only. Not implemented in the runtime.
Purpose: Define a safe, reproducible, opt-in public artifact for reporting a LAST7 evaluation.

## Product principle

An Evidence Card is a portable summary of a specific experiment. It is not a marketing badge, universal benchmark, billing statement, or proof that LAST7 improves every workload.

The initial version should render locally and require explicit owner review before export. No automatic upload, telemetry, public hosting, account, or cloud dependency is part of v1.

## Required sections

1. Identity and provenance
2. Workload and comparison design
3. Measurements with units and provenance
4. Correctness and recovery validation
5. Methodology, limitations and confounders
6. Privacy declaration and owner approval

## Proposed v1 field contract

| Field | Required | Rule |
|---|---|---|
| schema_version | yes | Literal schema version, initially 1.0 |
| report_id | yes | Random opaque identifier; no machine/user identity |
| generated_at | yes | UTC timestamp |
| last7_version | yes | Exact installed version |
| integration | yes | Generic integration identifier and compatibility status |
| workload.category | yes | User-selected generic category; no project name |
| comparison.design | yes | Baseline / treatment description |
| comparison.trials | yes | Number of valid paired trials |
| correctness.status | yes | pass, fail, mixed, not_independently_checked |
| correctness.method | yes | Short description of independent check |
| metrics | yes | Array of measurements with units and provenance |
| limitations | yes | Explicit caveats and confounders |
| privacy.reviewed | yes | Owner explicitly reviewed preview |
| privacy.approved_for_sharing | yes | Owner explicitly approved this export |

## Metric representation

Each metric must carry:
- metric name
- numeric value or null
- unit
- source: provider_reported, locally_measured, derived, estimated
- scope: trial, session, workload
- method / derivation
- actual-vs-estimated distinction where relevant

A null value means not measured or unavailable. Never replace missing values with zero.

Allowed examples:
- provider-reported input/output token counts, when actually available
- locally measured wall time
- tool-call count, if counted consistently
- estimated cost with price source and price date
- correctness result from an explicit independent check

Forbidden transformations:
- character reduction presented as token savings
- estimated cost presented as actual provider billing
- session/account quota changes attributed to one mission without evidence
- a single workload generalized to all users or models
- synthetic demo data presented as a real user result

## Privacy: never export by default

The public artifact must not contain:
- prompts or model responses
- source code or diffs
- full tool output or full shell commands
- local absolute paths or usernames
- repository names, remote URLs, branch names, commit hashes
- credentials, tokens, API keys, cookies or environment variables
- mission titles, checkpoint text, handoff content or customer information
- account identifiers, quota screenshots or provider account details

If a field cannot be reliably sanitized, omit it. Do not add a free-form raw evidence field to the public schema.

## Sharing workflow

1. Generate a local preview.
2. Show every field and its provenance.
3. Run a privacy scan and display any omitted fields.
4. Require explicit owner approval.
5. Export a static local artifact (Markdown / HTML / JSON).
6. The owner decides whether and where to publish it.

No network call is required or permitted by this specification.

## Comparison and reproducibility

A credible comparison should document:
- same task, model/provider, starting state and relevant configuration
- balanced or randomized order where feasible
- repeated paired trials; disclose small sample sizes
- correctness checked independently of the optimization mechanism
- provider-reported tokens distinguished from locally counted characters
- actual costs distinguished from estimates
- failures, retries, exclusions and confounders disclosed
- exact LAST7 and agent versions

The Public Arena protocol remains authoritative. This document does not override it.

## Suggested initial metrics

| Metric | Unit | Default status |
|---|---|---|
| input_tokens | tokens | null unless provider-reported |
| output_tokens | tokens | null unless provider-reported |
| wall_time | milliseconds | null unless measured |
| tool_calls | calls | null unless counted |
| estimated_cost | currency amount | null unless pricing inputs and date exist |
| correctness | categorical | not_independently_checked until verified |
| character_count_before / after | characters | only where source is safe and explicitly measured |

Do not calculate a percentage reduction when the baseline is zero, missing, or not comparable.

## Acceptance tests before implementation

- Secret scanner rejects credentials and token-like values.
- Sanitizer removes path, username, repo identity, prompt, source and mission content.
- Missing metrics remain null and render as “not measured”.
- Estimated cost always renders as estimated with price provenance.
- Character metrics cannot be relabeled as token metrics.
- Export requires explicit approval.
- No network access occurs during preview or export.
- Synthetic examples carry a visible synthetic label.
- Negative and inconclusive results can be exported.
- The generated card can be reproduced from its declared method and versions.

## Out of scope for v1

- Hosted dashboard or public report URL
- Automatic uploads and telemetry
- User accounts and cloud storage
- Referral attribution or affiliate payouts
- Creator commissions
- New measurement claims not already supported by the runtime
- A claim that Evidence Card itself proves product-market fit

## Decision gate

Implement only after the maintainers map every proposed field to an existing trusted data source and add tests for privacy, provenance and missingness. If a field is not available, it remains null or is omitted; do not fabricate it.
