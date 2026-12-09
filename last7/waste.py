"""Bounded, deterministic waste heuristics over minimal tool events.

Events carry only fingerprints and coarse kinds, never content. Findings are
labeled:

* ``confirmed``: a directly observed fact that crossed a hard threshold
  (e.g. the same fingerprinted call failed 3 times in a row with no edit in
  between).
* ``suspected``: an inference that *may* be waste. Re-reading a file after
  compaction, re-running a flaky check, or fanning out on purpose can all be
  legitimate, so suspected findings are advisory only.
"""
from typing import Optional

READ_REPEATS = 3        # unchanged re-reads of the same target
OP_REPEATS = 3          # same non-read operation, no edit in between
FAIL_REPEATS = 3        # identical failing call, no edit in between
RETRY_STREAK = 5        # consecutive failures of one tool, no success/edit
FANOUT_COUNT = 5        # subagent starts inside FANOUT_WINDOW_S
FANOUT_WINDOW_S = 300
FANOUT_TOTAL = 12

READ_TOOLS = {"Read"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
EXEC_TOOLS = {"Bash", "PowerShell"}
SEARCH_TOOLS = {"Grep", "Glob", "WebSearch", "WebFetch"}


def kind_of(tool: str) -> str:
    if tool in READ_TOOLS:
        return "read"
    if tool in WRITE_TOOLS:
        return "write"
    if tool in EXEC_TOOLS:
        return "exec"
    if tool in SEARCH_TOOLS:
        return "search"
    return "other"


def _finding(kind: str, level: str, count: int, key: str, scope: str = "") -> dict:
    return {"kind": kind, "level": level, "count": count, "key": f"{kind}:{key}", "scope": scope}


class Analyzer:
    """Incremental form of `analyze`: feed events oldest first; `findings()` equals analyze() over everything fed."""

    def __init__(self):
        self.reads = {}      # (scope, fp) -> [count, ver, tgt]
        self.ops = {}        # (scope, fp) -> count
        self.fails = {}      # (scope, fp) -> count
        self.streak = {}     # (scope, tool) -> count
        self.best = {}       # finding key -> finding (max count wins)
        self.starts = []

    def _keep(self, f: dict) -> None:
        cur = self.best.get(f["key"])
        if cur is None or f["count"] > cur["count"] or (
                f["count"] == cur["count"] and f["level"] == "confirmed"):
            self.best[f["key"]] = f

    def feed(self, e: dict) -> None:
        reads, ops, fails, streak, starts, keep = self.reads, self.ops, self.fails, self.streak, self.starts, self._keep
        ev, scope, fp = e.get("ev"), e.get("scope") or "", e.get("fp") or ""
        tool, kind = str(e.get("tool") or ""), e.get("kind")
        if ev == "reset":
            reads.clear(), ops.clear(), fails.clear(), streak.clear()
        elif ev == "agent":
            starts.append(e["t"])
            window = [t for t in starts if e["t"] - t <= FANOUT_WINDOW_S]
            if len(window) >= FANOUT_COUNT:
                keep(_finding("subagent_fanout", "suspected", len(window), "burst"))
            if len(starts) >= FANOUT_TOTAL:
                keep(_finding("subagent_fanout", "suspected", len(starts), "total"))
        elif ev == "tool":
            if kind == "write":
                tgt = e.get("tgt")
                for k in [k for k, v in reads.items() if tgt and v[2] == tgt]:
                    del reads[k]
                ops.clear(), fails.clear(), streak.clear()
                return
            streak.pop((scope, tool), None)
            fails.pop((scope, fp), None)
            if kind == "read":
                cur = reads.get((scope, fp))
                if cur and cur[1] == e.get("ver"):
                    cur[0] += 1
                else:
                    cur = reads[(scope, fp)] = [1, e.get("ver"), e.get("tgt")]
                if cur[0] >= READ_REPEATS:
                    keep(_finding("repeated_read", "suspected", cur[0], fp, scope))
            else:
                ops[(scope, fp)] = ops.get((scope, fp), 0) + 1
                if ops[(scope, fp)] >= OP_REPEATS:
                    keep(_finding("repeated_operation", "suspected", ops[(scope, fp)], fp, scope))
        elif ev == "fail":
            fails[(scope, fp)] = fails.get((scope, fp), 0) + 1
            if fails[(scope, fp)] >= FAIL_REPEATS:
                keep(_finding("repeated_failure", "confirmed", fails[(scope, fp)], fp, scope))
            streak[(scope, tool)] = streak.get((scope, tool), 0) + 1
            if streak[(scope, tool)] >= RETRY_STREAK:
                keep(_finding("excessive_retries", "suspected", streak[(scope, tool)], tool, scope))

    def findings(self) -> list:
        return sorted(self.best.values(), key=lambda f: (f["level"] != "confirmed", -f["count"], f["key"]))

    def dump(self) -> dict:
        j = lambda d: [[list(k), v] for k, v in d.items()]  # noqa: E731
        return {"reads": j(self.reads), "ops": j(self.ops), "fails": j(self.fails), "streak": j(self.streak),
                "best": list(self.best.values()), "starts": self.starts}

    @classmethod
    def load(cls, d: dict) -> "Analyzer":
        """Raises on any malformed state; callers must fall back to a full analysis."""
        a = cls()
        for name in ("reads", "ops", "fails", "streak"):
            tgt = getattr(a, name)
            for k, v in d[name]:
                if len(k) != 2 or not all(isinstance(x, str) for x in k):
                    raise ValueError("bad key")
                tgt[tuple(k)] = v
        for v in a.reads.values():
            if not (isinstance(v, list) and len(v) == 3 and type(v[0]) is int):
                raise ValueError("bad read")
        for name in ("ops", "fails", "streak"):
            if not all(type(v) is int for v in getattr(a, name).values()):
                raise ValueError("bad count")
        for f in d["best"]:
            if not (isinstance(f, dict) and isinstance(f.get("key"), str) and type(f.get("count")) is int
                    and f.get("level") in ("confirmed", "suspected") and isinstance(f.get("kind"), str)):
                raise ValueError("bad finding")
            a.best[f["key"]] = f
        a.starts = [float(t) for t in d["starts"]]
        return a


def analyze(events: list) -> list:
    """Return findings for one session's events (oldest first). Pure function."""
    a = Analyzer()
    for e in events:
        a.feed(e)
    return a.findings()


def totals(events: list) -> dict:
    """Aggregate counts for a receipt, per-session analysis done by the caller."""
    return {
        "tool_calls": sum(1 for e in events if e.get("ev") in ("tool", "fail")),
        "failed_calls": sum(1 for e in events if e.get("ev") == "fail"),
        "subagent_starts": sum(1 for e in events if e.get("ev") == "agent"),
    }


def describe(f: dict) -> str:
    n = f["count"]
    k = f["kind"]
    if k == "repeated_read":
        return f"same file read {n} times with no observed change (suspected waste)"
    if k == "repeated_operation":
        return f"same operation run {n} times with no edit in between (suspected waste)"
    if k == "repeated_failure":
        return f"identical call failed {n} times with no edit in between (confirmed repetition)"
    if k == "excessive_retries":
        return f"{n} consecutive failures of one tool with no success or edit (suspected waste)"
    if k == "subagent_fanout":
        return f"{n} subagents started in a short span (suspected fan-out)"
    return k


def excess_repeats(findings: list) -> int:
    """Extra executions beyond the first, across repetition findings."""
    return sum(f["count"] - 1 for f in findings
               if f["kind"] in ("repeated_read", "repeated_operation", "repeated_failure"))
