# LAST7 Open Lab

> Build the future of AI efficiency in public — with the people who use, test, and improve it.

LAST7 Open Lab is the public collaboration programme for improving LAST7. It connects product ideas, engineering contributions, independent research, documentation, and community feedback to one visible workflow.

It is a programme and set of repository practices first, not a new hosted platform. The initial implementation uses GitHub Discussions, Issues, Pull Requests, the existing Public Arena, and public documentation. A dedicated web interface may be considered only after the workflow proves useful.

## Why it exists

LAST7 is an open-source, local-first project. Open Lab makes its improvement process easier to discover and participate in while preserving engineering quality, user privacy, and maintainer accountability.

Community participation can improve the project in five ways:

1. **Ideas and product feedback** — describe a real problem, use case, or proposed improvement.
2. **Code and integrations** — contribute focused changes, tests, adapters, and tooling.
3. **Research and benchmarks** — reproduce results, publish wins and losses, and improve methodology.
4. **Documentation and education** — improve setup guides, examples, tutorials, and explanations.
5. **Design and usability** — identify friction and propose tested improvements.

## Start here

- Read [Contributing](../CONTRIBUTING.md) before proposing or submitting code.
- Use [GitHub Discussions](https://github.com/vasabiiagent/last7/discussions) for questions, ideas, and community discussion.
- Use the existing [Public Arena challenge](https://github.com/vasabiiagent/last7/discussions/9) and [results thread](https://github.com/vasabiiagent/last7/discussions/10) for independent testing.
- Use the [Arena protocol](PUBLIC-ARENA.md) and [submission template](ARENA-SUBMISSION-TEMPLATE.md) for benchmark work.
- Use GitHub Issues for actionable bugs and scoped proposals; use Pull Requests for changes.

## Contribution lifecycle

Every proposal should move through a visible state. Not every proposal will be accepted or implemented.

| State | Meaning | Owner |
|---|---|---|
| Proposed | A contributor has described a problem or idea | Community |
| Community review | Questions, use cases, and alternatives are collected | Community + maintainers |
| Technical review | Scope, safety, compatibility, and maintenance cost are assessed | Maintainers |
| Accepted / Declined | A decision and concise rationale are published | Maintainers |
| Planned | The accepted work has an owner and acceptance criteria | Maintainers |
| In progress | Work is actively being implemented | Assigned contributor / maintainers |
| Validation | Tests, review, compatibility, and documentation are checked | Maintainers + reviewers |
| Shipped | Merged and included in a release or documented delivery | Maintainers |

Community reactions help reveal demand; they do not automatically authorize a design, merge, release, or change in project direction. Maintainers retain responsibility for security, architecture, quality, release decisions, and the project roadmap.

## What makes a strong proposal

A useful proposal includes:

- The user or developer problem.
- A concrete workflow and a generic example.
- The outcome that would improve and how it could be measured.
- Constraints, risks, and possible failure modes.
- Whether the contributor wants to research, design, document, test, or implement it.

Prefer one focused problem per proposal. Do not include private source code, prompts, credentials, personal data, customer information, local paths, or proprietary session content.

## Engineering and privacy invariants

All contributions must preserve the project principles in [CONTRIBUTING.md](../CONTRIBUTING.md) and [ARCHITECTURE.md](ARCHITECTURE.md):

- Local-first core; no telemetry or unexpected network access.
- No external AI calls from the core.
- No collection or storage of prompts, source code, tool output, credentials, or full commands.
- No fabricated metrics. Missing measurements remain `not measured`.
- Changes must fail safely, preserve existing behavior where required, and include tests.
- User data and benchmark evidence must be shared only with the owner's informed choice.
- Any optional hosted community or reporting service must remain separate from core execution and must not silently upload local project data.

Benchmark submissions must follow the [Public Arena protocol](PUBLIC-ARENA.md). Character reduction must not be described as token savings; estimated costs must not be described as actual bills; correctness must be independently checked. Negative and inconclusive results are welcome.

## Recognition and incentives

Contributions may be recognized through public contributor profiles, release notes, acknowledgements, research credits, and invitations to relevant design discussions. Recognition is based on accepted, verifiable contributions—not account creation, votes, or promotional activity.

Paid bounties, grants, sponsorships, or commercial arrangements are separate programmes. They require a published scope, acceptance criteria, funding confirmation, payment terms, and clear intellectual-property/licensing terms before work begins. No contributor should assume payment, employment, equity, ownership, or privileged access unless agreed in writing.

## First Open Lab priorities

The initial focus is deliberately narrow:

1. Improve first-run installation and activation documentation.
2. Gather reproducible reports about false positives, missed reductions, and unsupported workflows.
3. Recruit independent testers for the existing Public Arena.
4. Improve benchmark reproducibility and result presentation.
5. Identify the highest-value integration requests, without promising integrations before compatibility and maintenance are reviewed.

## Public accountability

The project should publish a concise update when priorities change and record accepted, declined, in-progress, and shipped work in public GitHub threads or issues. Progress indicators must reflect actual merged or validated work; no illustrative percentages or placeholder community counts may be presented as live data.

## Success measures

Track these separately:

- Unique contributors with an accepted contribution.
- Independent benchmark submissions and independent replications.
- Proposals reviewed, accepted, declined, and shipped.
- Time from proposal to maintainer decision.
- First successful install and first successful workflow (only where measured with consent).
- Repeat usage and retention (only from privacy-respecting, consent-based evidence).
- Paying customers, cash collected, and sponsor commitments—reported as distinct financial measures.

The goal is not maximum activity. The goal is a healthier product, stronger evidence, and a community whose contributions measurably improve LAST7.
