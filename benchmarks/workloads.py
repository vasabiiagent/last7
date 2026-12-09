"""Deterministic waste workloads (data only) plus an offline replay through the real Guard hook.

A workload is JSON-serializable so Mission 09.4 can drive the same steps through native Claude
Code, LAST7 and other tools. Replay feeds synthetic hook payloads; it launches no AI session and
measures nothing about tokens or cost.
"""
import json
import tempfile
from pathlib import Path

from last7 import guard, optimizer, store

BIG = 80 * 1024
SRC = "".join(f"line {i}\n" for i in range(1, 41))
WORKLOADS = {
    "repeated-unchanged-read": {
        "files": {"a.py": SRC},
        "steps": [{"do": "read", "file": "a.py"}] * 3},
    "redundant-search": {
        "files": {"a.py": SRC},
        "steps": [{"do": "search", "pattern": "line 7"}] * 3},
    "excessive-output": {
        "files": {},
        "steps": [{"do": "bash", "command": "python dump.py", "out_bytes": BIG}] * 2},
    "retrieval-after-modification": {
        "files": {"a.py": SRC},
        "steps": [{"do": "read", "file": "a.py"}, {"do": "edit", "file": "a.py", "content": SRC + "new\n"},
                  {"do": "read", "file": "a.py"}]},
    "retrieval-after-compaction": {
        "files": {"a.py": SRC},
        "steps": [{"do": "read", "file": "a.py"}, {"do": "compact"}, {"do": "read", "file": "a.py"}]},
}
EXPECTED_ADVISORIES = {"repeated-unchanged-read": ["REUSE_SUGGESTED"], "redundant-search": ["REUSE_FINDINGS_SUGGESTED"],
                       "excessive-output": ["BOUND_OUTPUT_SUGGESTED"], "retrieval-after-modification": [],
                       "retrieval-after-compaction": []}


def _payload(root, event, tool=None, tin=None, response=None):
    p = {"session_id": "wl", "hook_event_name": event, "cwd": str(root)}
    if tool:
        p.update(tool_name=tool, tool_input=tin)
    if response is not None:
        p["tool_response"] = response
    return json.dumps(p)


def replay(name: str, root: Path = None, t0: float = 1_800_000_000) -> dict:
    """Run one workload through guard.handle_hook; returns advisories seen and local evidence."""
    wl = WORKLOADS[name]
    root = Path(root or tempfile.mkdtemp()).resolve()
    for rel, text in wl["files"].items():
        (root / rel).write_text(text)
    seen, t = [], t0
    for step in wl["steps"]:
        t += 60
        do = step["do"]
        if do == "compact":
            guard.handle_hook(_payload(root, "PostCompact"), now=t)
            continue
        if do == "edit":
            (root / step["file"]).write_text(step["content"])
            tool, tin, resp = "Write", {"file_path": str(root / step["file"])}, None
        elif do == "read":
            path = root / step["file"]
            lines = path.read_text().splitlines()
            tool, tin = "Read", {"file_path": str(path)}
            resp = {"type": "text", "file": {"filePath": str(path), "content": "\n".join(lines), "numLines": len(lines),
                                             "startLine": 1, "totalLines": len(lines)}}
        elif do == "search":
            tool, tin, resp = "Grep", {"pattern": step["pattern"], "path": str(root)}, "a.py:7:line 7"
        else:
            tool, tin, resp = "Bash", {"command": step["command"]}, "x" * step.get("out_bytes", 10)
        out = guard.handle_hook(_payload(root, "PreToolUse", tool, tin), now=t, verify_reads=True)
        if out:
            seen.append(json.loads(out)["hookSpecificOutput"]["additionalContext"].split("(")[1].split(")")[0])
        guard.handle_hook(_payload(root, "PostToolUse", tool, tin, resp), now=t + 1, verify_reads=True)
    return {"workload": name, "advisories": seen,
            "evidence": optimizer.intervention_evidence(store.session_events(root, "wl"))}
