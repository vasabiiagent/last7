# LAST7 economic efficiency evidence

**Status · The initial live pilot is inconclusive.** Both sessions failed provider protocol validation. Independent grading passed all four billing acceptance checks in each arm. The original measurements are preserved in the [pilot report](../benchmarks/evidence/mission-04-pilot.json).

| Observation | A · Claude Code | B · Claude Code + Smart Guard |
| --- | --- | --- |
| Session status | `protocol_mismatch` | `protocol_mismatch` |
| Acceptance | 4/4 passed | 4/4 passed |
| Estimated session cost | $0.0640332 | $0.0284004 |
| Wall time | 10.9865 s | 11.6979 s |
| Cache read tokens | 14,964 | 21,258 |
| Cache write tokens | 8,332 | 2,056 |
| Tool calls | 2 | 2 |
| Guard calls | 0 | 3 |
| Guard advisories | 0 | 0 |

The 55.65% difference in estimated cost is an observation from one invalid A/B pair. B ran second, used more cache reads and fewer cache writes, and received no Guard advisory. The pilot provides zero verified pairs and no basis for attributing the difference to LAST7.

## Reconciled preliminary observations

Claude Code 2.1.311 and Sonnet 4.6 were recorded for the historical recovery and advisory pilots. Percentages are unweighted paired means of LAST7 minus control. Negative values mean the LAST7 arm was lower. Estimated costs are provider-reported API equivalents.

| Historical set | Pairs | Estimated cost | Session wall time | Output tokens |
| --- | ---: | ---: | ---: | ---: |
| Recovery, original selection | 4 | −19.40% | −24.53% | −27.98% |
| Recovery, all completed records located | 5 | −14.66% | −18.49% | −21.42% |
| Waste prevention, original selection | 2 | −3.41% | +10.21% | −6.49% (one pair in the aggregate) |
| Waste prevention, all completed records located | 3 | −12.08% | +12.82% | +7.70% |

The additional reverse-order slug pair was 4.30% more expensive and 5.68% slower. The additional natural advisory pair had lower estimated cost, took 18.03% longer and emitted no advisories. The original selection supplied no exclusion reason for either completed pair. All three waste pairs showed zero change in repeated operations. All eight pairs reported acceptance, but the historical graders ran in agent-writable workspaces, effective setup could not be replayed and the old recovery arm received its notes directly in the prompt. No pair qualifies as a validated result under the hardened protocol. [Sanitized reconciliation and exclusions](../benchmarks/evidence/reconciled-observations.json) · [Original pilot summary](../benchmarks/evidence/live-pilots-1.json)

The older billing pilot and two export-reconciliation pairs were excluded because of provider setup or plugin inventory mismatches, despite recorded passing acceptance. Ten scheduled challenge arms and three prepared economic suites had no recorded result. Forty-four synthetic arms exercised the harness only. A historical delivery canary had no matched comparator. None of those records enter the historical means above. [Sanitized exclusion ledger](../benchmarks/evidence/reconciled-observations.json)

## Next comparison against native recovery

1. **Freeze the design.** Use the same CLI and model build, tools, effort, permissions, time limits, committed starter, interrupted files and hidden acceptance cases. Create a scripted pre-interruption transcript with the same explicit objective, constraints, completed steps and remaining work for every arm. Record its digest and each handoff's digest before continuing.
2. **Compare three recovery paths.** Resume the original session with the provider's native feature. Start a fresh session with plain notes inline. Start another fresh session with the same facts from LAST7 in the same prompt position. The current offline prepare command produces the two byte-identical fresh prompts as a parity control. Native-session setup and execution remain a separate future study. Native history is part of that treatment. Keep any unrelated information out of the scripted transcript.
3. **Preregister order and cache strata.** Schedule at least six pairs per challenge and each primary contrast, balanced by order within the challenge and cache stratum. Define warmed trials with an identical planned warm-up, and record exact elapsed time from warm-up to treatment. A fresh client does not guarantee a cold cache. Label cache states by observed reads and writes, including unknowns. Report order-specific results and the effect of excluding unexpected cache hits using preregistered rules.
4. **Report complete outcome and cost.** Grade each arm outside the candidate process. Record failures, incomplete and interrupted runs, uncached input, output, cache reads and writes, estimated cost, elapsed time, and checkpoint or manual-note preparation overhead. Report accepted pairs and acceptance over all attempts. Provider estimates are separate from invoices or subscription quota effects.

## Design

The benchmark covers a timezone-sensitive billing defect, a configuration feature, a behavior-preserving parcel-pricing refactor and a mixed-format finance reconciliation fix. Each matched pair uses byte-identical starter files, the same prompt and acceptance suite, and the same Claude Code version, model, effort, tool permissions and limits. Both sessions start fresh in separate temporary directories. The treatment adds the current Smart Guard hooks with context injection explicitly enabled. The harness evaluates the final implementation outside the agent session. [Pilot commands and study protocol](../benchmarks/README.md)

Engineering quality means the independently scored acceptance checks pass and the expected source file is the only changed artifact. A valid completion also requires a successful provider terminal result and confirmed setup. Report acceptance failures, infrastructure failures, interrupted runs and planned trials that never started. A cheaper failure provides no evidence of improved efficiency.

## Measurement

| Measurement | Source and interpretation |
| --- | --- |
| Uncached input and output tokens | Claude Code terminal `result.usage`. Read session totals once. |
| Cache read and cache write tokens | Separate `cache_read_input_tokens` and `cache_creation_input_tokens` fields from the same result. |
| Estimated cost | Terminal `total_cost_usd`, a provider client estimate. Subscription quota and invoice impact are unknown. |
| Wall time | Local monotonic clock around Claude process launch through exit or forced timeout. Excludes auth preflight and acceptance. |
| Tool calls and repeats | Unique assistant tool-use IDs. Repeats count subsequent uses of the same tool name and exact structured arguments, regardless of whether a repetition was legitimate. |
| Failed operations | Tool results marked as errors and explicit permission denials, deduplicated by tool-use ID. Missing outcomes can make this count unknown. |
| LAST7 overhead | Completed hook invocations and cumulative child elapsed time, including interpreter startup and Guard work. Parallel hooks can overlap. Wrapper startup, Claude scheduling and advisory processing time are not directly isolated. |
| Advisory context | Hook output count and UTF-8 bytes. Claude puts additional context into subsequent requests, so processed advisory context contributes to treatment usage and cache totals. Independent advisory token counts are unknown. |
| Acceptance | Independent unittest outcomes with pass, fail, test errors and invalid deliverable status. |

Sources are the [Claude Code programmatic output guide](https://code.claude.com/docs/en/headless), the [Agent SDK stream and usage schemas](https://code.claude.com/docs/en/agent-sdk/typescript) and the [hook context reference](https://code.claude.com/docs/en/hooks#add-context-for-claude).

Missing values stay unknown. Neither context-window percentages nor account-wide quota percentages enter any token or cost calculations. The report includes all per-trial measurements in JSON and summarizes each metric per arm with its observed sample size, median and range. The paired `B − A` summaries use only matching runs with verified quality on both sides. Read them alongside the full attempt and acceptance counts to avoid drawing conclusions from a selected success subset.

## Interpretation

The first pair is a feasibility pilot. Check that the CLI reports the expected setup, the Guard runs in B, and acceptance can score both outputs. A pilot in which the Guard emits no advisory still measures one configured treatment, but cannot show whether model behavior changes when advisories are delivered.

For stronger descriptive evidence, preregister at least six or more pairs per challenge with an even pair count, alternate order and report every result. Use acceptance rate over all attempts as the quality outcome. Compare estimated cost and wall time alongside token, cache and tool observations. Fresh sessions can still hit shared provider caches. Record cache counts, trial timing, run order and the model configuration, and interpret close or inconsistent effects as inconclusive. A study of this size provides descriptive evidence under the tested conditions. Quality non-inferiority and general savings across tasks, models or hosts would require a larger design.

The tasks are small, public and use file tools only. They do not model extended interactive workflows, shell-heavy coding, external tools or subagents. Provider retries, background activity and model updates can affect the measurements. The hardened provider protocol has been exercised offline. It has no new validated live trials.
