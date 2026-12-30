"""Opt-in local timings for observations of the structured Codex event stream."""

from threading import Lock
from time import perf_counter_ns
from uuid import uuid4

MAX_TOOLS = 128
MARKS = frozenset({
    "prepare_start", "prepare_end", "checkpoint_start", "checkpoint_end",
    "process_launch", "process_started", "stdin_dispatched", "stdin_failed",
    "first_provider_event", "last_agent_message", "turn_completed", "turn_failed",
    "process_exit",
})
TOOL_TYPES = frozenset({"command_execution", "mcp_tool_call", "web_search", "file_change"})
EVENT_TYPES = frozenset({"thread.started", "turn.started", "turn.completed", "turn.failed",
                         "item.started", "item.updated", "item.completed", "error"})


def capture(trace, method, *args):
    """Treat instrumentation as best effort, including observer failures."""
    if trace is not None:
        try:
            return getattr(trace, method)(*args)
        except Exception:  # noqa: BLE001 - telemetry must never disrupt execution
            return None
    return None


def create():
    try:
        return TurnTiming()
    except Exception:  # noqa: BLE001 - telemetry must never disrupt execution
        return None


def _delta(marks, start, end):
    a, b = marks[start], marks[end]
    return b - a if a is not None and b is not None and a <= b else None


def _union(intervals):
    end = total = 0
    for start, finish in sorted(intervals):
        total += max(0, finish - max(end, start))
        end = max(end, finish)
    return total


class TurnTiming:
    def __init__(self, clock=perf_counter_ns):
        self.clock = clock
        self.start = clock()
        self.id = uuid4().hex
        self.lock = Lock()
        self.marks = {}
        self.tools = {}
        self.truncated = False

    def mark(self, name):
        if name in MARKS:
            with self.lock:
                self.marks.setdefault(name, self.clock() - self.start)

    def event(self, data):
        kind = data.get("type")
        if not isinstance(kind, str) or kind not in EVENT_TYPES:
            return
        with self.lock:
            now = self.clock() - self.start
            self.marks.setdefault("first_provider_event", now)
            if kind in ("turn.completed", "turn.failed"):
                self.marks.setdefault(kind.replace(".", "_"), now)
            if kind not in ("item.started", "item.completed"):
                return
            item = data.get("item")
            if not isinstance(item, dict):
                return
            tool = item.get("type")
            if tool == "agent_message" and kind == "item.completed":
                self.marks["last_agent_message"] = now
            if not isinstance(tool, str) or tool not in TOOL_TYPES:
                return
            key = item.get("id")
            if not isinstance(key, str) or not key or len(key) > 128:
                self.truncated = True
                return
            key = (tool, key)
            if key not in self.tools:
                if len(self.tools) >= MAX_TOOLS:
                    self.truncated = True
                    return
                self.tools[key] = [None, None]
            edge = int(kind == "item.completed")
            if self.tools[key][edge] is None:
                self.tools[key][edge] = now

    def report(self, prepared, resumed):
        with self.lock:
            wall = self.clock() - self.start
            marks = {key: self.marks.get(key) for key in sorted(MARKS)}
            intervals = [(a, b) for a, b in self.tools.values()
                         if a is not None and b is not None and a <= b]
            completed = sum(b is not None for _, b in self.tools.values())
            incomplete = len(self.tools) - len(intervals)
            truncated = self.truncated
        retrieval = prepared.retrieval or {}
        fallback = retrieval.get("fallback_reason")
        # Only presence is needed; no arbitrary text survives into this record.
        return {
            "schema": 1, "turn_id": self.id, "clock": "monotonic",
            "measured": {"turn_wall_ns": wall, "memory_retrieval_ns": retrieval.get("latency_ns"),
                         "offsets_ns": marks},
            "derived": {
                "spawn_call_ns": _delta(marks, "process_launch", "process_started"),
                "dispatch_to_first_event_ns": _delta(marks, "stdin_dispatched", "first_provider_event"),
                "first_event_to_completion_ns": _delta(marks, "first_provider_event", "turn_completed"),
                "checkpoint_lookup_ns": _delta(marks, "checkpoint_start", "checkpoint_end"),
                "matched_tool_event_union_ns": _union(intervals) if intervals else None,
            },
            "observed": {"matched_tools": len(intervals), "tool_completions": completed,
                         "unmatched_tools": incomplete, "tool_data_truncated": truncated,
                         "checkpoint_recovered": prepared.recovered, "thread_resume_requested": resumed,
                         "fallback": bool(fallback) or prepared.preparation == "preparation_failed"},
            "unsupported": ["provider_internal_time", "model_tool_result_delivery", "spill_recovery"],
        }
