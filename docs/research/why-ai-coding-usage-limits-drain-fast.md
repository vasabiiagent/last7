# Why AI coding usage limits drain so fast: a developer's diagnostic guide

*By Mehrad Arbab, Founder of LAST7 · 2026-12-19 · Evidence: three local sessions (n=3); no subscription quota was measured.*

## Short answer

A usage limit can run out quickly when a long session makes many calls and each call carries the whole conversation. In three of my own Claude Code sessions, between 95% and 99% of the tokens processed were cache reads and only 0.6% to 1.1% were output. That pattern is consistent with public reports of fast-draining limits, but it does not show why any limit ran out, and I did not measure any subscription quota.

## Disclosure

I am Mehrad Arbab, founder of LAST7, an open-source, local-first project about AI coding efficiency. This guide does not depend on any LAST7 feature. LAST7 results are cited only with their limits, including the ones that came out negative or inconclusive.

## What public reports say (unverified)

A Claude Code user on a Pro plan reports a fresh 5-hour window ending after about 13 minutes, with 35 requests, about 4.9 million cache-read tokens, 313 thousand cache-write tokens and 26.6 thousand output tokens ([anthropics/claude-code issue 118259](https://github.com/anthropics/claude-code/issues/118259)). A Codex user on a Plus plan reports a 5-hour limit exhausted about 14 minutes after resuming three paused agents ([openai/codex issue 69287](https://github.com/openai/codex/issues/69287)), and another reports a quota drop from 100% to 70% after a scheduled task with no visible token use ([issue 69154](https://github.com/openai/codex/issues/69154)). An unattended Claude Code audit loop reports 458.2 million tokens in four days, 96% of them cache reads ([issue 118244](https://github.com/anthropics/claude-code/issues/118244)). These are single, unreproduced reports from individual users. I could not verify any of them, and no provider has confirmed a cause.

## Why a long session can burn through a limit

Every model call processes the conversation so far. Prompt caching lowers what that costs, but the usage records still count the cached prefix as tokens read on every call. A session whose context grows to a few hundred thousand tokens therefore reaches millions of processed tokens after a few dozen calls, even if the visible work is small. Whether and how cache reads count toward a subscription limit is not stated in the public sources I read. Token counts and quota are different measurements, and token counts alone cannot tell you how much quota you used. A high cache-read share is also not waste by itself: cached reads are the normal way a long conversation is carried, and whether any of that context was unnecessary is a separate question the counts cannot answer.

## What I measured myself

I analysed the usage metadata (not prompts, code or any content) of three of my own local Claude Code session transcripts, using a standard-library script that keeps one record per message id. Session 1 (2026-12-19, 84 calls, about 77 minutes; this session was still running, so these figures are a snapshot at 08:41 UTC): 11.7 million tokens processed, 95.3% cache reads, 1.1% output; context grew by a mean of 2,513 tokens per call (means and medians cover calls where context did not shrink) (median 2,173, 90th percentile 4,877, largest single step 10,512) and ended at 241,829 tokens. Session 2 (2026-12-17 to 18, 307 calls over about 23 hours with idle gaps): 62.0 million tokens, 96.9% cache reads, 0.65% output; mean growth 2,395 per call (median 1,592, largest step 17,805); two context drops, from a peak of 366,604 to 211,002 tokens. Session 3 (2026-12-16, 99 calls, about 2 hours 44 minutes): 19.3 million tokens, 98.6% cache reads, 0.56% output; mean growth 2,464 (median 1,764, largest step 14,762), ending at 289,164 tokens.

Two details matter if you try this yourself. First, the transcripts repeat each message several times while it streams: summing every record would have counted 155 records instead of 84 calls in session 1, 690 instead of 307 in session 2 and 240 instead of 99 in session 3, an overcount of roughly 1.8 to 2.4 times. Deduplicate by message id. Second, these are three sessions from one person using one model family for coding work. They show what the metadata looks like, not what is typical, and they say nothing about quota.

## Which provider was it?

Session 1 records a vendor-prefixed model id (the style a routing gateway such as OpenRouter uses) and was run in an environment with a gateway key and base URL configured, so it was probably routed through a gateway rather than a native subscription. Sessions 2 and 3 record plain provider ids. The transcripts do not record how a session was billed, so I cannot tell subscription use from direct API use, and I make no claim about either. Do not read these token counts as a subscription limit.

## How to diagnose your own session

Step 1: pick one local transcript and count calls by unique message id. Step 2: for each call add input, cache-read and cache-write tokens to get the context size, and track how much it grows from call to call. Step 3: compute the share of cache reads and the share of output. Step 4: look for single large steps (a big log or diff entering context) and for drops (compaction or a new context). Step 5: repeat on a short session and a long one and compare. If a limit moved with no matching activity, that is an accounting question the transcript cannot answer: record the version, plan, time and whether other devices or scheduled tasks were active, and report it to the provider.

## Alternative explanations

Parallel agents, scheduled tasks, other devices on the same account, plan or window rules, rounding of the window start, a display bug, a genuine provider defect, or a version change that increased tool output. The sources above do not let me choose between these.

## Practical steps

Start a fresh session for a new task. Summarise or compact before the context gets large. Keep large logs and diffs out of context unless the task needs them. Use a script instead of an agent to poll. Check which tools and servers are enabled. Note the tool version and plan when reporting a problem.

## What LAST7's own evidence does and does not show

In one published [LAST7 comparison](https://github.com/vasabiiagent/last7/blob/main/docs/ECONOMICS.md) on one workload (reviewing large git diffs), 26 native sessions and 25 sessions using LAST7's reducer were all accepted by the grader; estimated cost per accepted task was 25.6% lower with the reducer. Later tests were mixed: in a smaller [pilot](https://github.com/vasabiiagent/last7/blob/main/docs/EVIDENCE-0.9.0.md), one reduction policy was cheaper on one workload but negative or inconclusive on others because the model produced more output after reduction; a six-arm test with two sessions per arm found one competing tool 79% more expensive than native; several pilots were stopped or excluded because of protocol mismatches. [Quota readings](https://github.com/vasabiiagent/last7/blob/main/benchmarks/evidence/mission-14-2/result.md) were account-wide, one point at a time and confounded by other use, and the controlled quota experiment has been designed but not run. LAST7 has not shown that it reduces subscription quota use, and it does not fix any provider bug.

## Limitations

Three sessions, one person, one model family; token counts come from the tool's local usage metadata, not from billing; public reports are unverified single claims; LAST7's evidence is founder-run and single-workload. I did not run any new benchmark for this article.

## Independent benchmark invitation

If you can contradict or extend this, run the same analysis on your own transcripts and send the aggregates, including failures, as an issue in the LAST7 repository, stating tool version, model, plan type and whether other devices were active. Contradicting results will be published with the same prominence. The script is at [benchmarks/transcript_usage.py](../../benchmarks/transcript_usage.py) ([usage notes](../TRANSCRIPT-USAGE.md)).

## Questions and answers

Why did my 5-hour limit run out in 15 minutes? I do not know, and public reports do not establish a cause. Measure context size, growth and cache share first, then rule out parallel agents and scheduled tasks.

Do cache reads count toward my limit? Not stated in the public sources I read. Check the provider's documentation for your plan.

How do I measure my context growth? Count calls by unique message id from your local transcript and track the context size per call, as described above.

## Sources
- [anthropics/claude-code issue 118259 (user report)](https://github.com/anthropics/claude-code/issues/118259)
- [anthropics/claude-code issue 118244 (user report)](https://github.com/anthropics/claude-code/issues/118244)
- [openai/codex issue 69287 (user report)](https://github.com/openai/codex/issues/69287)
- [openai/codex issue 69154 (user report)](https://github.com/openai/codex/issues/69154)
- [LAST7 economic evidence v0.8.1](https://github.com/vasabiiagent/last7/blob/main/docs/ECONOMICS.md)
- [LAST7 evidence v0.9.0 (mixed and negative results)](https://github.com/vasabiiagent/last7/blob/main/docs/EVIDENCE-0.9.0.md)
- [LAST7 efficiency evidence and exclusions](https://github.com/vasabiiagent/last7/blob/main/docs/EFFICIENCY.md)
- [LAST7 quota analysis (confounded; experiment not run)](https://github.com/vasabiiagent/last7/blob/main/benchmarks/evidence/mission-14-2/result.md)
