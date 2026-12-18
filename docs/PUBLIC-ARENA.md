# The AI Efficiency Arena: protocol and scoreboard

> **Don't trust our benchmarks. Beat them.**
> Official thread: [Discussion #10](https://github.com/vasabiiagent/last7/discussions/10) · Challenge: [Discussion #9](https://github.com/vasabiiagent/last7/discussions/9)

Same task, different engines: Native Claude, RTK, Context Mode, LAST7, any other tool. Publish wins and losses. No account, payment, star or external website is required, and every LAST7 capability stays free.

## Choose your path

| Path | Time | Cost | What you do | What you post |
|---|---|---|---|---|
| **Quick Explorer** | ~5 min | Free, no AI calls | `last7 try` on a repo with large commits (installs nothing), optionally `last7 try --share` | The printed summary. Character reduction only; token savings are `not measured` |
| **Independent Tester** | hours | Your own provider usage | Run the protocol below, Native Claude Code vs LAST7, at least 4 balanced pairs | The [submission template](ARENA-SUBMISSION-TEMPLATE.md), including losses and failed attempts |
| **Research Contributor** | days | Your own provider usage | Publish a reproducible workload and independent correctness tests; add more arms (Native Optimized, RTK, Context Mode); or run the [weekly-quota protocol](EARLY-ADOPTERS.md) | Template plus commands, workload and test suite so others can rerun it |

## Standard head-to-head protocol (Native Claude Code vs LAST7)

1. **Identical task, model, effort and starting state:** the same commit/checkout (record the SHA), same prompt text, same model and effort, a fresh session per trial, same OS.
2. **Independent correctness test:** a test or check written before the run and not by the agent under test. Record pass/fail per trial. A fast wrong answer is a failure, not a win.
3. **Pairs with balanced A/B order:** at least 4 pairs, half Native-first and half LAST7-first (for example N-L, L-N, L-N, N-L), or randomize the order with a recorded seed. Say exactly how many ran; an odd count must be disclosed as unbalanced.
4. **Measure:** provider tokens (input, output, cache read, cache write) from the provider's usage report; cost labeled **actual** or **estimated** (state the price table); wall-clock completion time; tool calls.
5. **Report everything:** failed attempts, aborted runs, losses and trials where LAST7 never engaged (`last7 doctor`). Dropping bad trials invalidates the result.
6. Anything not measured is written `not measured`. Never infer tokens from characters.

## Full protocol

1. **Pick one workload** and use it for every arm. Never rank different workloads together.
2. **Arms:** Native (no tool), Native Optimized (your best manual settings, described), and each tool you test, with versions. LAST7: `curl -fsSL https://raw.githubusercontent.com/vasabiiagent/last7/v0.10.0/scripts/install.sh | sh`, then `last7 doctor` ([README](../README.md)). A Gateway only engages when `last7 doctor` says so; report what was engaged.
3. **Repeat in pairs**, alternating order, same model and effort, fresh session per trial. One pair is an anecdote; say how many you ran.
4. **Record** per trial: tool and version; model and effort; OS; workload; task correctness (and how checked); provider tokens (input, output, cache read, cache write); cost, labeled **actual** or **estimated**; completion time; tool calls and repeated operations; recovery reads and output integrity; five-hour and weekly consumption **only when genuinely measurable**.
5. **Disclose** cache conditions, shared-account quota activity, and any other confounder.
6. **Reference harness:** the maintainer methodology is in [BENCHMARK.md](BENCHMARK.md), [ECONOMICS.md](ECONOMICS.md) and [ARENA.md](ARENA.md) (a different, maintainer-run Bottle bug-fix arena).

Rules: character reduction is never token savings. Never fill in a missing measurement; write `not measured`. Quota is measurable only with no other account activity, no window reset, and a change larger than the reading resolution. Paid benchmarks are optional; free local, measured-only results are welcome if labeled. Remove private code, credentials, personal information and sensitive session content before sharing. Cross-posting with #LAST7Challenge is voluntary.

## Submission template

Reply in [Discussion #10](https://github.com/vasabiiagent/last7/discussions/10) with the [submission template](ARENA-SUBMISSION-TEMPLATE.md).

## Result status

| Status | Meaning |
|---|---|
| Submitted | Posted with the template; not yet checked |
| Reproducible | Commands/workload published and someone can rerun them |
| Independently replicated | A second, unaffiliated person reproduced it on their own setup |

Maintainer results are listed separately and never counted as independent.

## Maintainer benchmarks (not community results)

| Workload | Arms | Result | Status | Limits |
|---|---|---|---|---|
| Git review of a 35-54 KB `git diff`, 51 Claude Code sessions, pre-APEX | Native vs LAST7 | -34.6% provider tokens, -25.6% est. cost, -32.9% time, -58.2% tool calls | Maintainer | One workload family. Weekly savings unmeasured. APEX incremental value unproven. Details: [ECONOMICS.md](ECONOMICS.md) |

## Community scoreboard

**Independent submissions: 0.** Rows appear only when a real submission is posted. Each workload gets its own table; workloads are never merged.

| Workload | Arm | Version | Model / effort | OS | Correct | Provider tokens | Cost (actual / est.) | Time | Tool calls | Status | Link |
|---|---|---|---|---|---|---|---|---|---|---|---|
| none yet | Native Claude | | | | | | | | | | |
| none yet | Native Optimized | | | | | | | | | | |
| none yet | RTK | | | | | | | | | | |
| none yet | Context Mode | | | | | | | | | | |
| none yet | LAST7 | | | | | | | | | | |
| none yet | Other | | | | | | | | | | |

Failures, losses and limitations are listed here too.

## Scope of claims

Claude Code compatibility is verified only in the documented environment. Codex is experimental. Cursor and Antigravity are planned. No universal superiority claim is made.
