"""Mission 14.1.2b offline arena for the pre-execution gateway: native vs RTK 1.3.0 vs previous LAST7 (PostToolUse reducer) vs gateway LAST7.

usage: python3 -m benchmarks.arena_gateway RTK_BINARY OUT.json
The gateway arm runs the REAL rewritten command (`sh -c`) in a project whose settings allow the original; bytes, exit status, wall time and
exact spill recovery are measured end to end. This is an offline simulation: it does not show that Claude Code accepts, permits or sandboxes
the rewritten command (live compatibility is unproven). 'previous LAST7' is only reachable below the host's native persistence size; at
35.6 KB the host replaced the output with a 2,301-byte preview before any hook ran (observed live, Mission 14.1.2).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from last7 import gateway, reduce

from . import arena14
from .run import fixture_module

ROOT = Path(__file__).resolve().parent.parent
HOST_PERSISTED_PREVIEW = 2301
KNOWN_UNPERSISTED_MAX = 19000   # largest output observed delivered intact in live sessions before Mission 14.1.2


def sh(cmd, cwd, env):
    t0 = time.perf_counter()
    r = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, capture_output=True, env=env)
    return r.stdout, r.stderr, r.returncode, time.perf_counter() - t0


def main(rtk, out):
    tmp = Path(tempfile.mkdtemp(prefix="l7-gw-")).resolve()
    home, shim = tmp / "home", tmp / "bin"
    for d in (home, shim, tmp / "tee"):
        d.mkdir()
    review = tmp / "review"
    review.mkdir()
    fixture_module("diff-review").build(review)
    ROOT_ENV = {**os.environ, "HOME": str(home), "PATH": f"{shim}:{os.environ['PATH']}", "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1",
                "RTK_TELEMETRY_DISABLED": "1", "RTK_DB_PATH": str(tmp / "rtk.db"), "RTK_TEE_DIR": str(tmp / "tee")}
    work = {  # name: (cwd, command, kind, synthetic report or None, exit code)
        "git-review-35k (frozen 14.1.2 workload)": (review, "git diff review-base review-head", "diff", None, 0),
        "git-diff-178k": (ROOT, "git diff a757988~12 a757988", "diff", None, 0),
        "git-diff-stress-big": (ROOT, "git diff a757988~40 a757988", "diff", None, 0),
        "git-diff-medium-9.7k": (ROOT, "git diff a85b0d5~1 a85b0d5 -- last7 tests", "diff", None, 0),
        "git-diff-small-2.9k": (ROOT, "git diff e9d8ac8~1 e9d8ac8 -- last7/reduce.py", "diff", None, 0),
        "git-log-stat-40": (ROOT, "git log -40 --stat a757988", "log", None, 0),
        "git-log-oneline-3 (low output)": (ROOT, "git log -3 --oneline a757988", "log", None, 0),
        "pytest-pass-verbose": (ROOT, "pytest -v", "pass", arena14.pytest_report(False), 0),
        "pytest-fail-verbose": (ROOT, "pytest -v", "fail", arena14.pytest_report(True), 1),
    }
    rows = []
    for name, (cwd, cmd, kind, synth, rc) in work.items():
        env = dict(ROOT_ENV)
        if synth is not None:
            f = tmp / "synth.txt"
            f.write_text(synth)
            e = shim / "pytest"
            e.write_text('#!/bin/sh\ncat "%s"\nexit %d\n' % (f, rc))
            e.chmod(0o755)
        cwd = Path(cwd)
        s = cwd / ".claude"
        s.mkdir(exist_ok=True)
        sf = s / "settings.local.json"
        had = sf.exists()
        old = sf.read_text() if had else None
        sf.write_text(json.dumps({"permissions": {"allow": [f"Bash({cmd})", f"Bash({gateway.launcher()} {cmd})"]}}))
        try:
            native, nerr, nrc, nsec = sh(cmd, cwd, env)
            text = native.decode("utf-8", "surrogateescape")
            payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd)}
            os.environ["HOME"] = str(home)
            os.environ["CLAUDE_PROJECT_DIR"] = str(cwd)
            rw = gateway.rewrite(payload, cwd)
            wrapped = rw["hookSpecificOutput"]["updatedInput"]["command"] if rw else None
            g_out, g_err, g_rc, g_sec = sh(wrapped, cwd, env) if wrapped else (native, nerr, nrc, nsec)
            r_out, r_err, r_rc, r_sec = sh([str(rtk), *cmd.split(" ")], cwd, env)
            hook_prev = None
            if len(native) <= KNOWN_UNPERSISTED_MAX and nrc == 0 and len(text) >= reduce.MIN_CHARS:
                hook_prev = (reduce.reduce(text, "/p/.last7/runtime/spill/0123456789abcdef01234567.txt", 0) or text).encode()
            prev_bytes = len(hook_prev) if hook_prev is not None else (len(native) if len(native) <= KNOWN_UNPERSISTED_MAX else None)
            spill = re.search(rb"\[LAST7 reduced[^\n]*Full output: (\S+?)\]\s*\Z", g_out)
            view = g_out.decode("utf-8", "surrogateescape")
            row = {"workload": name, "command": cmd, "exit_native": nrc, "exit_gateway": g_rc, "exit_rtk": r_rc, "native_bytes": len(native),
                   "gateway_rewrote": bool(wrapped), "gateway_reduced": bool(spill),
                   "bytes": {"native": len(native), "rtk": len(r_out), "previous_last7": prev_bytes, "gateway_last7": len(g_out)},
                   "previous_last7_note": None if prev_bytes is not None else f"unreachable: host persists the output first (preview {HOST_PERSISTED_PREVIEW} B observed at 35.6 KB)",
                   "wall_seconds": {"native": round(nsec, 3), "rtk": round(r_sec, 3), "gateway": round(g_sec, 3)},
                   "gateway_exact_recovery": (Path(spill.group(1).decode()).read_bytes() == native) if spill else (g_out == native),
                   "stderr_identical": g_err == nerr if kind != "diff" else g_err == nerr}
            if kind in ("diff", "log", "fail", "pass"):
                row["preservation"] = {a: arena14.score(kind, text, v.decode("utf-8", "surrogateescape")) for a, v in
                                       (("rtk", r_out), ("gateway_last7", g_out), *((("previous_last7", hook_prev),) if hook_prev else ()))}
            if name.startswith("git-review"):
                row["_views"] = {"native": view if False else text, "rtk": r_out.decode(), "gateway_last7": view}
            rows.append(row)
        finally:
            if had:
                sf.write_text(old)
            else:
                sf.unlink(missing_ok=True)
                try:
                    s.rmdir()
                except OSError:
                    pass
    truth = {"bulk": "qty > BULK", "reserve": "self._reserved[sku] = self._reserved.get(sku, 0) + qty", "round": "total = round(subtotal + tax)", "expiry": "now > token",
             "band": "range(1, len", "mutable": "seen=[]"}   # lines of the six planted defects (independent of both optimizers)
    rows[0]["defect_lines_visible"] = {a: [k for k, t in truth.items() if t in v] for a, v in rows[0].pop("_views").items()}
    Path(out).write_text(json.dumps(rows, indent=1))
    for r in rows[:-1]:
        print(r["workload"], r["bytes"], "exit", r["exit_native"], r["exit_gateway"], "recover", r["gateway_exact_recovery"], r["wall_seconds"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
