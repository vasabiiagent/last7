# LAST7 economic efficiency benchmark

This standard-library developer harness compares fresh Claude Code sessions on four Python maintenance tasks. The LAST7 package and its runtime behavior are unchanged. The public evidence and interpretation rules are in [docs/EFFICIENCY.md](../docs/EFFICIENCY.md).

| Challenge | Task | Acceptance |
| --- | --- | --- |
| `billing-window` | Fix local billing-month boundaries | Handles DST, year rollover, input order and offset validation |
| `config-overlay` | Add a recursive overrides layer | Preserves precedence, legacy file behavior and mutable data isolation |
| `parcel-rates` | Extract shared parcel pricing | Preserves prices, signatures and errors and delegates both services to the same helper |
| `export-reconciliation` | Fix a finance import after a vendor export format change | Handles mixed formats, exact cents, transaction replays, conflicts and input validation |

## Offline rehearsal

From the repository root with Python 3.10+ and local IANA zone data available:

```bash
python3 -m unittest discover -s benchmarks -p 'test_*.py' -v
python3 -m benchmarks.run dry-run --out /tmp/last7-efficiency-dry
```

The dry run uses a provider-shaped fixture and scores the unchanged starters. Both arms are expected to fail acceptance on all four challenges. It exercises the real Guard wrapper for a synthetic startup event and produces `efficiency.md`, `efficiency.json` and `efficiency.html`. The output is labeled synthetic.

## Pilot outcome

Both Mission 04 `billing-window` candidates passed all four acceptance tests. Both sessions exited zero with confirmed Guard setup and a provider protocol mismatch. The report therefore has zero verified pairs. The two retained results and original export were left intact. [Original aggregate report](evidence/mission-04-pilot.json)

Offline startup probes of the same installed Claude Code 2.1.311 build reproduced the same two bundled plugin entries in both restricted arms. The old validator required the entire plugin list to be empty. It rejected the bundled `cc-plugin-agents-md` and `cc-plugin-plugin-authoring` entries even when the exposed file tools and empty MCP list matched the plan. The runner discarded the pilot's raw stream, so the exact historical frames and any additional failed predicates cannot be recovered.

The revised runner recognizes those exact built-in identities for the verified CLI version. It still rejects external, unknown or invalid entries. A successful session must confirm the planned model in initialization, the applied settings reply, assistant records and terminal model usage. The setup checks also cover the applied effort, session identity, workspace, CLI version, permission mode, exact tool list, MCP and stream integrity. The client reports the effort it has applied before the prompt. Provider-side request processing is outside that measurement. The reports expose individual check results and approved plugin names while omitting raw provider records and session IDs.

## Next balanced feasibility run

Use a disposable macOS or Linux evaluation machine with Docker and a trusted, locally available Python image pinned by digest in `LAST7_GRADER_IMAGE`. The runner does not pull an image. Use a Claude Code subscription sign-in with paid extra usage disabled, check that the pinned model and effort are available on the plan, and run in a terminal outside any agent session. The execution flag confirms these conditions and authorizes one live session. The runner checks first-party subscription sign-in and filters API-key and provider environment overrides. Confirm the account's extra usage setting yourself before authorizing a run. Managed policy can still override restricted mode, so use an unmanaged or dedicated evaluation machine.

```bash
claude --version
SUITE=$(python3 -m benchmarks.run prepare \
  --challenge export-reconciliation --pairs 2 --first A \
  --model claude-sonnet-4-6 --effort low --claude-version 2.1.311 \
  --max-turns 12 --budget-usd 0.35 --timeout 180)

# Each invocation below authorizes one live subscription session.
python3 -m benchmarks.run run "$SUITE" export-reconciliation-01-A --execute-subscription
python3 -m benchmarks.run run "$SUITE" export-reconciliation-01-B --execute-subscription
python3 -m benchmarks.run run "$SUITE" export-reconciliation-02-B --execute-subscription
python3 -m benchmarks.run run "$SUITE" export-reconciliation-02-A --execute-subscription
python3 -m benchmarks.run report "$SUITE" --out "$SUITE/report"
printf '%s\n' "$SUITE/report/efficiency.html"
```

Preparation and reporting are offline. Each arm gets the same starter and fixed prompt, with separate workspaces and no shared session history. Claude can use the same scoped file tools in both arms. Acceptance files, scripts, timing logs and CLI settings sit outside those workspaces. The agent has no shell, test runner, web or MCP access. For evaluation the harness stages only the requested module, uses operator-owned tests, and rejects unexpected project artifacts. The candidate runs in an unprivileged, network-disabled grading container with a read-only snapshot. The checked-in acceptance tests are public and could be familiar to a model. Keep the evaluator outside its tool reach, and use fresh holdout tasks before generalizing.

The CLI pins the model, effort, version and limits in the plan. It uses restricted mode, an empty MCP configuration and explicit per-trial settings. A has no LAST7 registration. B registers the current production Guard events, forwarding `last7 guard hook --inject-context` output unchanged. The statusline and mission workflow are outside this intervention. A live B result needs a confirmed Guard startup event. A B run can complete without emitting an advisory. It still belongs in the comparison. [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference) · [Claude Code hook context](https://code.claude.com/docs/en/hooks#add-context-for-claude)

The reconciliation task has a source module, a format contract and an incident CSV. An agent may naturally revisit the contract or sample while tracing legacy, normalization and replay behavior. The prompt specifies the fix and leaves tool choices to the agent. The grading step checks that both references stay byte-identical. An offline Guard control demonstrates that repeated reads of the contract can emit guidance. A live run may emit none.

The four feasibility sessions allow up to 12 turns each, with 180 seconds per session and combined API-equivalent soft thresholds of $1.40. Estimates may exceed the thresholds between checks. Wall time at the configured ceilings is about twelve minutes plus preflight and grading. Continue in schedule order after a recorded failure and include the full plan in the report. [Claude Code budget behavior](https://code.claude.com/docs/en/cli-reference)

## Follow-up study

Choose an even pair count in each challenge so that each arm runs first equally often. Follow the generated order sequentially on the same host and subscription tier. Freeze the checkout while the suite is active. The plan includes hashes for the runner, LAST7, starter files, references, prompts and acceptance suites. Reports show scheduled and verified counts by order and give order-specific deltas. A missing verified order, or unequal verified counts between orders, leaves the pooled comparison inconclusive for order effects. Provider cache state can persist across pairs and remains outside local control.

The run command returns 1 for a recorded session or acceptance failure and 2 for a CLI or preflight error. A scheduled preflight failure is recorded as `preflight_failed`. It refuses to rerun an attempted trial. Ctrl-C while Claude runs records an interruption and stops the local process group. If the harness is forcibly killed, the reservation remains visible as `started`. Export that partial plan, retain it, and create a fresh plan when ready. Reports can be generated at any point.

Only publish the three report files after review. Keep the private suite directory local. It contains candidate source and treatment-local state. The exported measurements omit prompts, candidate code, tool commands and outputs, provider session IDs, credentials and absolute workspace paths. The harness keeps the structured Claude stream in memory and requests that Claude disable session persistence.
