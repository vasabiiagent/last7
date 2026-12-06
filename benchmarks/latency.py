"""Measure LAST7 optimizer latency. Core decision (in-process) and end-to-end hook (spawned process) are reported separately."""
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from last7 import guard, optimizer


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * p))]


def main(n=200):
    events = [{"ev": "tool", "kind": "read", "fp": f"f{i}", "tgt": f"t{i}", "ver": "1:1", "full": True, "scope": ""}
              for i in range(guard.store.MAX_EVENTS)]
    cand = {"kind": "read", "fp": "zz", "tgt": "tz", "ver": "1:1", "full": True, "scope": ""}
    core = []
    for _ in range(n):
        t = time.perf_counter()
        optimizer.decide(events, cand)
        core.append((time.perf_counter() - t) * 1000)
    out = {"core_decision_ms": {"events": len(events), "median": round(statistics.median(core), 3),
                                "p95": round(pct(core, .95), 3), "n": n}}
    with tempfile.TemporaryDirectory() as d:
        f = Path(d, "a.py")
        f.write_text("x\n")
        payload = json.dumps({"session_id": "lat", "hook_event_name": "PreToolUse", "cwd": d,
                              "tool_name": "Read", "tool_input": {"file_path": str(f)}})
        e2e = []
        for _ in range(30):
            t = time.perf_counter()
            subprocess.run([sys.executable, "-I", "-m", "last7", "guard", "hook"], input=payload,
                           text=True, capture_output=True, cwd=str(Path(__file__).parent.parent))
            e2e.append((time.perf_counter() - t) * 1000)
        out["end_to_end_hook_ms"] = {"median": round(statistics.median(e2e), 1), "p95": round(pct(e2e, .95), 1),
                                     "n": 30, "includes": "python interpreter startup"}
        out["runtime_storage_growth"] = "NOT MEASURED"
    out["package_bytes"] = sum(p.stat().st_size for p in Path(__file__).parent.parent.joinpath("last7").glob("*.py"))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
