"""Invoke the unchanged LAST7 hook and forward its stdout verbatim."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

# The runner uses Python isolated mode. Add the pinned checkout explicitly.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from last7 import store

MAX_INPUT_BYTES = 4 * 1024 * 1024


def main():
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES)
    payload = json.loads(raw)
    session_start = payload.get("hook_event_name") == "SessionStart"
    # Preserve the registration cwd even if unrelated environment variables exist.
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(Path.cwd().resolve())}
    start = time.perf_counter()
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             "import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
             "runpy.run_module('last7', run_name='__main__')",
             str(ROOT), "guard", "hook", "--optimize" if "--optimize" in sys.argv[2:] else "--inject-context",
             *(["--reduce"] if "--reduce" in sys.argv[2:] else []), *(["--gateway"] if "--gateway" in sys.argv[2:] else [])],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=8, env=env, check=False,
        )
    except subprocess.TimeoutExpired:
        store.append_line(Path(sys.argv[1]), json.dumps({
            "seconds": time.perf_counter() - start, "session_start": session_start,
            "guard_event": False, "exit_code": None, "context_bytes": 0,
        }) + "\n")
        return
    elapsed = time.perf_counter() - start
    output = result.stdout
    context = json.loads(output).get("hookSpecificOutput", {}).get("additionalContext", "") if output else ""
    guard_event = False
    if session_start and isinstance(payload.get("session_id"), str):
        guard_event = any(event.get("ev") == "reset" for event in
                          store.session_events(Path.cwd(), payload["session_id"]))
    row = {"seconds": elapsed, "session_start": session_start, "guard_event": guard_event,
           "exit_code": result.returncode, "context_bytes": len(context.encode("utf-8"))}
    resp = payload.get("tool_response")
    if payload.get("hook_event_name") == "PostToolUse" and isinstance(resp, dict) and isinstance(resp.get("stdout"), str):
        data = resp["stdout"].encode("utf-8", "surrogateescape")  # integrity evidence only: hash and counts, never content
        row["orig"] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "lines": data.count(b"\n")}
        new = (json.loads(output).get("hookSpecificOutput", {}).get("updatedToolOutput") or {}).get("stdout") if output else None
        if isinstance(new, str):
            row["orig"]["reduced_bytes"] = len(new.encode("utf-8"))
    store.append_line(Path(sys.argv[1]), json.dumps(row) + "\n")
    sys.stdout.buffer.write(output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, UnicodeError, store.StoreError):
        # A diagnostic wrapper should not interrupt the coding agent.
        sys.exit(0)
