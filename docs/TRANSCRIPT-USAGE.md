# Transcript usage summary (`benchmarks/transcript_usage.py`)

A small research helper that summarizes token usage **metadata** from one local Claude Code transcript (JSONL). Python 3.10+, standard library only, no network, not part of the installed `last7` package.

```bash
python3 benchmarks/transcript_usage.py ~/.claude/projects/<project>/<session>.jsonl
python3 benchmarks/transcript_usage.py <session>.jsonl --until 2026-12-19T08:41:21.829Z   # snapshot of a running session
```

It prints aggregates as JSON: unique calls, input / cache-read / cache-write / output tokens, context growth per call (mean, median, p90, max), context drops, model id style and the time span. It does not print prompts, code, file paths or credentials.

## Method

- Only assistant records with `message.id` and `message.usage` are used. The transcript repeats a message while it streams, so records are collapsed to one per message id. Summing raw records overcounts (about 1.8 to 2.4 times in the three sessions behind the research article).
- `context(call) = input + cache_read + cache_creation`. Growth is the change between consecutive calls; negative steps (compaction or a new context) are counted as drops, not averaged in.
- Sub-agent (`isSidechain`) records are skipped unless `--all` is passed. `<synthetic>` records are skipped.

## Limits

- Token counts are provider-reported usage metadata from a local file. They are not a bill and **not subscription quota**; this tool cannot show how much quota a session used.
- A high cache-read share is the normal way a long conversation is carried. It is not waste by itself.
- The transcript format is not a documented interface and may change. The model id style hints at routing (for example a gateway) but does not prove how a session was billed.
- Review the output before sharing it: it includes timestamps and model names.

Tests use synthetic fixtures only: `python3 -m unittest discover -s benchmarks -t . -p 'test_transcript_usage.py' -v`.
