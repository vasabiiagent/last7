"""Measure JSON timing instrumentation overhead without executing a provider."""

import json
from statistics import median
from time import perf_counter_ns
from types import SimpleNamespace

from last7.code.providers import decode_event
from last7.code.timing import TurnTiming

LINES = tuple(json.dumps(event) for event in (
    {"type": "turn.started"},
    *({"type": f"item.{phase}", "item": {"id": str(i), "type": "command_execution"}}
      for phase in ("started", "completed") for i in range(8)),
    {"type": "item.completed", "item": {"type": "agent_message", "text": "fixture"}},
    {"type": "turn.completed"},
))
PREPARED = SimpleNamespace(retrieval=None, recovered=False, preparation="metadata_disabled")


def measure(enabled, count):
    start = perf_counter_ns()
    for _ in range(count):
        if enabled:
            trace = TurnTiming()
            for mark in ("prepare_start", "prepare_end", "process_launch", "process_started",
                         "stdin_dispatched"):
                trace.mark(mark)
            for line in LINES:
                decode_event(line, trace)
            trace.mark("process_exit")
            json.dumps(trace.report(PREPARED, False))
        else:
            for line in LINES:
                decode_event(line)
    return (perf_counter_ns() - start) / count


if __name__ == "__main__":
    samples = [[], []]
    for i in range(9):
        for enabled in (i % 2, 1 - i % 2):
            samples[enabled].append(measure(enabled, 400))
    before, after = map(median, samples)
    print(json.dumps({"events_per_turn": len(LINES), "batches": 9, "turns_per_batch": 400,
                      "disabled_ns": round(before), "enabled_ns": round(after),
                      "incremental_ns": round(after - before)}))
