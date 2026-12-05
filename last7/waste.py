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


def analyze(events: list) -> list:
    """Return findings for one session's events (oldest first). Pure function."""
    reads = {}      # (scope, fp) -> [count, ver, tgt]
    ops = {}        # (scope, fp) -> count
    fails = {}      # (scope, fp) -> count
    streak = {}     # (scope, tool) -> count
    best = {}       # finding key -> finding (max count wins)
    starts = []

    def keep(f: dict) -> None:
        cur = best.get(f["key"])
        if cur is None or f["count"] > cur["count"] or (
                f["count"] == cur["count"] and f["level"] == "confirmed"):
            best[f["key"]] = f

    for e in events:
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
                continue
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
    return sorted(best.values(), key=lambda f: (f["level"] != "confirmed", -f["count"], f["key"]))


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
