#!/usr/bin/env python3
"""Summarize token usage metadata from ONE local Claude Code transcript (JSONL file).

Standard library only. Reads the file you pass, prints aggregates as JSON, never prints prompts, code, paths or credentials.

usage: python3 transcript_usage.py TRANSCRIPT.jsonl [--all] [--until ISO_TIMESTAMP]

Method
- Only `assistant` records that carry `message.id` and `message.usage` are used. The transcript repeats a message while it streams,
  so records are collapsed to one per message id (the copy with the largest output_tokens is kept). `<synthetic>` records are skipped.
- With --until, records with a later timestamp are ignored (to reproduce a snapshot of a session that is still running; ISO-8601 UTC strings compare lexically).
- Records marked `isSidechain` (sub-agent work) are skipped unless --all is given.
- context(call) = input_tokens + cache_read_input_tokens + cache_creation_input_tokens.
- Growth = difference in context between consecutive calls. Non-negative steps are summarized (mean/median/p90/max);
  negative steps (compaction or a new context) are counted separately as "context_drops".
- cache_read_share = cache-read tokens / all input-side tokens. A high share is the normal way a long conversation is carried; it is NOT a measure of waste.

Limits: token counts are provider-reported usage metadata from the local transcript, not a bill and not subscription quota.
The transcript format is not a documented interface and may change. The model id style hints at routing but does not prove billing mode.
"""
import json
import statistics as st
import sys


def load(path, include_sidechain=False, until=None):
    best, order = {}, []
    meta = {"models": {}, "first": None, "last": None, "raw_records": 0}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") if isinstance(d, dict) else None
            if d.get("type") != "assistant" or not isinstance(m, dict) or not isinstance(m.get("usage"), dict) or not m.get("id"):
                continue
            if m.get("model") == "<synthetic>" or (d.get("isSidechain") and not include_sidechain):
                continue
            if until and isinstance(d.get("timestamp"), str) and d["timestamp"] > until:
                continue
            mid, u = m["id"], m["usage"]
            meta["raw_records"] += 1
            if mid not in best:
                order.append(mid)
                meta["models"][m.get("model")] = meta["models"].get(m.get("model"), 0) + 1
            if mid not in best or (u.get("output_tokens") or 0) >= (best[mid].get("output_tokens") or 0):
                best[mid] = u
            ts = d.get("timestamp")
            meta["first"] = meta["first"] or ts
            meta["last"] = ts or meta["last"]
    return [best[i] for i in order], meta


def _n(c, k):
    v = c.get(k)
    return v if isinstance(v, int) and v >= 0 else 0


def summarize(calls, meta=None):
    meta = meta or {}
    ctx = [_n(c, "input_tokens") + _n(c, "cache_read_input_tokens") + _n(c, "cache_creation_input_tokens") for c in calls]
    inp = sum(ctx)
    read = sum(_n(c, "cache_read_input_tokens") for c in calls)
    write = sum(_n(c, "cache_creation_input_tokens") for c in calls)
    fresh = sum(_n(c, "input_tokens") for c in calls)
    out = sum(_n(c, "output_tokens") for c in calls)
    steps = [b - a for a, b in zip(ctx, ctx[1:])]
    up = sorted(x for x in steps if x >= 0)
    models = meta.get("models", {})
    return {
        "models": models,
        "model_id_style": "vendor-prefixed (gateway-style)" if any("/" in str(k) for k in models) else "bare provider id",
        "period_utc": [meta.get("first"), meta.get("last")],
        "raw_records": meta.get("raw_records"), "calls": len(calls),
        "calls_with_zero_cache_read_after_first": sum(1 for c in calls[1:] if _n(c, "cache_read_input_tokens") == 0),
        "p90_growth_per_call": up[int(0.9 * (len(up) - 1))] if up else None, "max_single_step_growth": up[-1] if up else None,
        "fresh_input_tokens": fresh, "cache_read_tokens": read, "cache_write_tokens": write, "output_tokens": out,
        "total_tokens": inp + out,
        "cache_read_share": round(read / inp, 4) if inp else None,
        "output_share": round(out / (inp + out), 4) if inp + out else None,
        "mean_context_growth_per_call": round(st.mean(up), 1) if up else None,
        "median_context_growth_per_call": round(st.median(up), 1) if up else None,
        "context_drops (compaction/new context)": len(steps) - len(up),
        "final_context": ctx[-1] if ctx else None, "max_context": max(ctx) if ctx else None,
    }


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    until = argv[argv.index("--until") + 1] if "--until" in argv and argv.index("--until") + 1 < len(argv) else None
    calls, meta = load(argv[0], "--all" in argv, until)
    print(json.dumps(summarize(calls, meta), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
