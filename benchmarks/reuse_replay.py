"""Offline replay of read-reuse scenarios through the real Guard hook (SYNTHETIC fixtures, not real sessions).

Reports detection, advisory payload bytes, an upper-bound estimate of avoidable retrieval bytes (size of the
repeated read, NOT proven token or quota savings) and false positives. No intervention is ever issued by reads.

  python3 -m benchmarks.reuse_replay
"""
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

from last7 import guard

T0 = 1_800_000_000.0
BODY = "".join(f"line {i}\n" for i in range(1, 61))
# step: ("read", offset, limit) | ("edit",) | ("compact",) | ("sid", name) | ("agent", name|None) | ("touch",) | ("noevidence",)
SCENARIOS = {
    "unchanged_full_reread": ([("read", None, None), ("read", None, None)], 1),
    "partial_then_covered_range": ([("read", None, None), ("read", 10, 5)], 1),
    "partial_not_covered": ([("read", 1, 10), ("read", 5, 30)], 0),
    "modified_between": ([("read", None, None), ("edit",), ("read", None, None)], 0),
    "touched_same_size_between": ([("read", None, None), ("touch",), ("read", None, None)], 0),
    "after_compaction": ([("read", None, None), ("compact",), ("read", None, None)], 0),
    "other_session": ([("read", None, None), ("sid", "other"), ("read", None, None)], 0),
    "other_agent_scope": ([("read", None, None), ("agent", "sub1"), ("read", None, None)], 0),
    "missing_evidence_truncated": ([("noevidence", None, None), ("read", None, None)], 0),
    "legit_verify_after_edit": ([("read", None, None), ("edit",), ("read", None, None), ("read", None, None)], 1),
}


def _read(root, path, sid, agent, step, t, evidence=True, event="PostToolUse"):
    lines = BODY.splitlines() if path.read_text() == BODY else path.read_text().splitlines()
    off, lim = step[1], step[2]
    start = off or 1
    end = len(lines) if lim is None else min(len(lines), start + lim - 1)
    tin = {"file_path": str(path), **({} if off is None else {"offset": off}), **({} if lim is None else {"limit": lim})}
    base = {"session_id": sid, "cwd": str(root), "tool_name": "Read", "tool_input": tin, **({"agent_id": agent} if agent else {})}
    resp = {"type": "text", "file": {"filePath": str(path), "content": "\n".join(lines[start - 1:end]), "numLines": end - start + 1,
                                     "startLine": start, "totalLines": len(lines)}}
    if not evidence:
        resp["truncated"] = True
    adv = guard.handle_hook(json.dumps({**base, "hook_event_name": "PreToolUse"}), now=t, verify_reads=True)
    guard.handle_hook(json.dumps({**base, "hook_event_name": event, "tool_response": resp}), now=t + 1, verify_reads=True)
    return adv


def run_scenario(steps):
    root = Path(tempfile.mkdtemp()).resolve()
    (root / ".git").mkdir()
    path = root / "a.py"
    path.write_text(BODY)
    sid, agent, t, adv_bytes, adv, reads = "s", None, T0, 0, 0, 0
    for step in steps:
        t += 60
        kind = step[0]
        if kind in ("read", "noevidence"):
            out = _read(root, path, sid, agent, step, t, evidence=kind == "read")
            reads += 1
            if out:
                msg = json.loads(out)["hookSpecificOutput"]["additionalContext"]
                if "REUSE_SUGGESTED" in msg:
                    adv += 1
                    adv_bytes += len(out.encode())
        elif kind == "edit":
            path.write_text(BODY + "added\n")
            guard.handle_hook(json.dumps({"session_id": sid, "cwd": str(root), "hook_event_name": "PostToolUse", "tool_name": "Edit",
                                          "tool_input": {"file_path": str(path)}}), now=t)
        elif kind == "touch":
            st = path.stat()
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        elif kind == "compact":
            guard.handle_hook(json.dumps({"session_id": sid, "cwd": str(root), "hook_event_name": "PostCompact"}), now=t)
        elif kind == "sid":
            sid = step[1]
        elif kind == "agent":
            agent = step[1]
    return adv, adv_bytes, len(BODY.encode())


def report():
    rows, fp, missed, detected, adv_bytes, avoid = [], 0, 0, 0, 0, 0
    for name, (steps, expected) in SCENARIOS.items():
        adv, b, size = run_scenario(steps)
        fp += max(0, adv - expected)
        missed += max(0, expected - adv)
        detected += adv
        adv_bytes += b
        avoid += adv * size
        rows.append({"scenario": name, "expected_reuse_advisories": expected, "reuse_advisories": adv})
    return {"kind": "SYNTHETIC replay through the real Guard hook; not real-session evidence", "scenarios": rows,
            "verified_reuse_advisories": detected, "false_positives": fp, "missed_expected": missed,
            "interventions_issued_for_reads": 0, "confirmed_prevented_operations": 0,
            "advisory_payload_bytes": adv_bytes,
            "estimated_avoidable_retrieval_bytes_upper_bound": avoid,
            "note": "avoidable bytes are not token or quota savings; advisories never block a read"}


def overhead_ms(n=300):
    root = Path(tempfile.mkdtemp()).resolve()
    (root / ".git").mkdir()
    (root / "a.py").write_text(BODY)
    pay = json.dumps({"session_id": "o", "cwd": str(root), "hook_event_name": "PreToolUse", "tool_name": "Read",
                      "tool_input": {"file_path": str(root / "a.py")}})
    ts = []
    for i in range(n):
        a = time.perf_counter()
        guard.handle_hook(pay, now=T0 + i * 60, verify_reads=True)
        ts.append((time.perf_counter() - a) * 1000)
    return round(statistics.median(ts), 3)


if __name__ == "__main__":
    out = report()
    out["in_process_pretool_read_median_ms"] = overhead_ms()
    print(json.dumps(out, indent=1))
    sys.exit(0 if not out["false_positives"] and not out["missed_expected"] else 1)
