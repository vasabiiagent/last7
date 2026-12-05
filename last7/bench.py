"""Reproducible benchmark harness: `last7 bench`.

Everything here is SYNTHETIC: hand-built event sequences and payloads that
exercise LAST7's own code. Results measure detector accuracy against labeled
fixtures and local runtime cost on this machine. They say nothing about how
many tokens or dollars LAST7 saves in a real AI coding mission; for that see
docs/BENCHMARK.md (A/B protocol).
"""
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import __version__, git, guard, mission, receipt, store, waste

T0 = 1_700_000_000.0


def _ev(i, kind, fp, ev="tool", scope="", tgt=None, ver=None, tool=None):
    e = {"t": T0 + i, "ev": ev, "tool": tool or {"read": "Read", "write": "Edit", "exec": "Bash"}.get(kind, "X"),
         "kind": kind, "fp": fp, "scope": scope}
    if tgt:
        e["tgt"] = tgt
    if ver:
        e["ver"] = ver
    return e


def _reads(n, fp="r1", ver="v1", scope=""):
    return [_ev(i, "read", fp, tgt="f1", ver=ver, scope=scope) for i in range(n)]


def fixtures() -> list:
    """(name, events, expected finding kinds). Labeled synthetic."""
    reps = [(f"read x{n}", _reads(n), {"repeated_read"}) for n in (3, 6)]
    pos = reps + [
        ("same failing call x3", [_ev(i, "exec", "c1", ev="fail", tool="Bash") for i in range(3)], {"repeated_failure"}),
        ("5 distinct failures, same tool", [_ev(i, "exec", f"c{i}", ev="fail", tool="Bash") for i in range(5)],
         {"excessive_retries"}),
        ("same command x3, no edits", [_ev(i, "exec", "c1") for i in range(3)], {"repeated_operation"}),
        ("5 subagents in 60s", [{"t": T0 + i * 10, "ev": "agent", "tool": "Explore", "scope": ""} for i in range(5)],
         {"subagent_fanout"}),
    ]
    neg = [
        ("read, edit, read x4", sum(([_ev(2 * i, "read", "r1", tgt="f1", ver=f"v{i}"),
                                      _ev(2 * i + 1, "write", "f1", tgt="f1")] for i in range(4)), []), set()),
        ("read changing version x5", [_ev(i, "read", "r1", tgt="f1", ver=f"v{i}") for i in range(5)], set()),
        ("read twice", _reads(2), set()),
        ("30 different files", [_ev(i, "read", f"r{i}", tgt=f"f{i}", ver="v") for i in range(30)], set()),
        ("tests re-run after each edit", sum(([_ev(2 * i, "write", "f1", tgt="f1"), _ev(2 * i + 1, "exec", "t1")]
                                              for i in range(5)), []), set()),
        ("re-read after compaction", _reads(2) + [{"t": T0 + 5, "ev": "reset"}] + _reads(2), set()),
        ("4 subagents in 60s", [{"t": T0 + i * 10, "ev": "agent", "scope": ""} for i in range(4)], set()),
        ("failures interleaved with edits",
         sum(([_ev(2 * i, "exec", "c1", ev="fail", tool="Bash"), _ev(2 * i + 1, "write", "f1", tgt="f1")]
              for i in range(5)), []), set()),
        ("2 reads each in 2 agent scopes", _reads(2, scope="a") + _reads(2, scope="b"), set()),
    ]
    return [("positive", *p) for p in pos] + [("negative", *n) for n in neg]


def detector_accuracy() -> dict:
    rows, tp, fn, fp_cases = [], 0, 0, 0
    pos = neg = 0
    for label, name, events, expected in fixtures():
        got = {f["kind"] for f in waste.analyze(events)}
        ok = got == expected
        if label == "positive":
            pos += 1
            tp += ok
            fn += not ok
        else:
            neg += 1
            fp_cases += bool(got)
        rows.append({"fixture": name, "label": label, "expected": sorted(expected), "got": sorted(got), "pass": ok})
    return {"positive_fixtures": pos, "detected_exactly": tp, "missed_or_wrong": fn,
            "negative_fixtures": neg, "false_positive_fixtures": fp_cases, "rows": rows}


def mission_evidence() -> dict:
    if not git.run(Path("."), "--version"):
        return {"skipped": "git not available"}
    results = []
    saved = os.environ.get("LAST7_HOME")
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as home:
        os.environ["LAST7_HOME"] = home  # keep the benchmark's signing key out of the real home
        root = Path(d).resolve()
        run = lambda *a: subprocess.run(["git", "-c", "user.name=b", "-c", "user.email=b@b", "-C", str(root), *a],
                                        capture_output=True, check=True)
        run("init", "-q")
        (root / "old.txt").write_text("x")
        run("add", "."), run("commit", "-qm", "init")
        time.sleep(0.05)
        m = mission.start(root, "bench", [("file", "old.txt"), ("file", "new.txt"), ("file", "missing.txt"),
                                          ("test", f'"{sys.executable}" -c "pass"'), ("git_commit", ""),
                                          ("manual", "looks right")])
        (root / "new.txt").write_text("y")
        mission.evaluate(root, m, run_tests=False)
        got = [o["result"]["status"] for o in m["objectives"]]
        want = ["unverified", "verified", "failed", "unverified", "failed", "unverified"]
        results.append(("pre-existing file, test not run, no commit, unconfirmed manual", got == want))
        mission.evaluate(root, m, run_tests=True)
        results.append(("authorized test run passes", m["objectives"][3]["result"]["status"] == "verified"))
        m["objectives"][5]["result"] = None
        results.append(("clean tree is not success", mission.progress(m)["verified"] == 2))
        if saved is None:
            os.environ.pop("LAST7_HOME", None)
        else:
            os.environ["LAST7_HOME"] = saved
    return {"checks": [{"check": n, "pass": ok} for n, ok in results],
            "passed": sum(ok for _, ok in results), "total": len(results)}


def _payload(i, root):
    names = ["Read", "Edit", "Bash", "Grep"]
    tool = names[i % 4]
    tin = {"file_path": str(root / f"f{i % 50}.py")} if tool in ("Read", "Edit") else \
        {"command": f"cmd {i % 30}"} if tool == "Bash" else {"pattern": f"p{i % 20}"}
    return json.dumps({"session_id": "bench", "hook_event_name": "PostToolUse", "cwd": str(root),
                       "tool_name": tool, "tool_input": tin, "tool_response": {}, "tool_use_id": f"t{i}"})


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def runtime_cost(iterations: int) -> dict:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        times = []
        for i in range(iterations):
            raw = _payload(i, root)
            t = time.perf_counter()
            guard.handle_hook(raw, now=T0 + i)
            times.append((time.perf_counter() - t) * 1000)
        ev_file = next((root / ".last7/runtime/events").glob("*.jsonl"))
        stored = len(store.read_events(ev_file))
        size = ev_file.stat().st_size
        t = time.perf_counter()
        data = receipt.collect(root, None, now=T0 + iterations)
        receipt.to_markdown(data), receipt.to_json(data), receipt.to_svg(data)
        report_ms = (time.perf_counter() - t) * 1000
        # Subprocess: what Claude Code actually pays per hook (interpreter start + handler).
        n = min(iterations, 20)
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(root)}
        sub = []
        for i in range(n):
            t = time.perf_counter()
            subprocess.run([sys.executable, "-m", "last7", "guard", "hook"], input=_payload(i, root),
                           text=True, capture_output=True, env=env)
            sub.append((time.perf_counter() - t) * 1000)
    return {"iterations": iterations,
            "in_process_ms": {"median": round(statistics.median(times), 3), "p95": round(_pct(times, .95), 3),
                              "max": round(max(times), 3)},
            "subprocess_ms": {"runs": n, "median": round(statistics.median(sub), 1), "p95": round(_pct(sub, .95), 1)},
            "storage": {"events_sent": iterations, "events_retained": stored, "file_bytes": size,
                        "bound_events": store.MAX_EVENTS},
            "report_generation_ms": round(report_ms, 2)}


def run(iterations: int) -> dict:
    return {"synthetic": True, "last7_version": __version__, "python": platform.python_version(),
            "platform": f"{platform.system()} {platform.machine()}",
            "detector": detector_accuracy(), "mission_evidence": mission_evidence(),
            "runtime": runtime_cost(max(20, iterations))}


def render(r: dict) -> str:
    d, m, rt = r["detector"], r["mission_evidence"], r["runtime"]
    L = [f"LAST7 benchmark v{r['last7_version']} | Python {r['python']} | {r['platform']}",
         "SYNTHETIC fixtures only: measures LAST7's own accuracy and overhead, not real-mission savings.", "",
         f"Detector, positive fixtures: {d['detected_exactly']}/{d['positive_fixtures']} detected exactly",
         f"Detector, negative fixtures: {d['false_positive_fixtures']}/{d['negative_fixtures']} false positives"]
    L += [f"  [{'OK' if x['pass'] else 'XX'}] {x['label']:8} {x['fixture']}: expected {x['expected']} got {x['got']}"
          for x in d["rows"] if not x["pass"]]
    L.append("Mission evidence: " + (f"skipped ({m['skipped']})" if "skipped" in m
                                     else f"{m['passed']}/{m['total']} checks passed"))
    L += [f"Hook, in-process ({rt['iterations']} calls): median {rt['in_process_ms']['median']} ms, "
          f"p95 {rt['in_process_ms']['p95']} ms",
          f"Hook, end-to-end subprocess ({rt['subprocess_ms']['runs']} runs): median {rt['subprocess_ms']['median']} ms, "
          f"p95 {rt['subprocess_ms']['p95']} ms",
          f"Storage: {rt['storage']['events_sent']} events sent, {rt['storage']['events_retained']} retained "
          f"(bound {rt['storage']['bound_events']}), {rt['storage']['file_bytes']} bytes",
          f"Report + receipt (md, json, svg) generation: {rt['report_generation_ms']} ms",
          "", "No claim about tokens or cost saved is made. See docs/BENCHMARK.md for the real A/B protocol."]
    return "\n".join(L)


def run_cli(a) -> int:
    saved = os.environ.get("LAST7_HOME")
    try:
        r = run(a.iterations)
    finally:
        if saved is None:
            os.environ.pop("LAST7_HOME", None)
        else:
            os.environ["LAST7_HOME"] = saved
    print(json.dumps(r, indent=2) if a.json else render(r))
    d = r["detector"]
    bad = d["missed_or_wrong"] or d["false_positive_fixtures"] or r["mission_evidence"].get("passed") != r["mission_evidence"].get("total", r["mission_evidence"].get("passed"))
    return 1 if bad else 0
