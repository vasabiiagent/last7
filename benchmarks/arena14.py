"""Mission 14.1 offline competitive arena vs RTK v1.3.0 on RTK-supported commands. No model is called; token figures are bytes/4 ESTIMATES.

usage: python3 -m benchmarks.arena14 RTK_BINARY OUT.json
Arms: native (raw), native-optimized (head 2000 + notice when > 8000), RTK (`rtk <cmd>`, isolated state), LAST7-old (reducers of 13.x only),
LAST7-new (14.1 git reducers). pytest/tsc/npm workloads are SYNTHETIC frozen reports served through shim executables so RTK's own
wrapper genuinely runs them. LAST7's hook sees only successful (exit 0) Bash output >= 8000 chars; other rows are delivered raw by LAST7.
Preservation is defined from the ORIGINAL text, never from a reducer: diff = file paths + changed-line coverage + hunk headers;
log = commit hashes + subjects; failures = failing test ids / error locations / final summary line.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

from last7 import reduce

ROOT = Path(__file__).resolve().parent.parent
MIN_CHARS, NATIVE_LIMIT = reduce.MIN_CHARS, 8000
REF = "/p/.last7/runtime/spill/0123456789abcdef01234567.txt"


def pytest_report(fail, n=300):
    ls = ["============================= test session starts =============================", "collected %d items" % n]
    bad = set(range(7, n, 53)) if fail else set()
    for i in range(n):
        ls.append("tests/test_mod%d.py::test_case_%d %s [%3d%%]" % (i // 20, i, "FAILED" if i in bad else "PASSED", 100 * (i + 1) // n))
    if fail:
        ls.append("=================================== FAILURES ===================================")
        for i in sorted(bad):
            ls += ["_______________________ test_case_%d _______________________" % i, "", "    def test_case_%d():" % i,
                   ">       assert compute(%d) == %d" % (i, i * 2), "E       assert %d == %d" % (i * 2 + 1, i * 2),
                   "E        +  where %d = compute(%d)" % (i * 2 + 1, i), "", "tests/test_mod%d.py:%d: AssertionError" % (i // 20, 10 + i % 20)]
        ls.append("=========================== short test summary info ============================")
        ls += ["FAILED tests/test_mod%d.py::test_case_%d - assert %d == %d" % (i // 20, i, i * 2 + 1, i * 2) for i in sorted(bad)]
        ls.append("======================== %d failed, %d passed in 4.21s =========================" % (len(bad), n - len(bad)))
    else:
        ls.append("============================= %d passed in 4.21s ==============================" % n)
    return "\n".join(ls) + "\n"


def tsc_report(n=80):
    return "\n".join("src/feature%d/mod%d.ts(%d,%d): error TS%d: Type 'string' is not assignable to type 'number' (symbol%d)." % (i % 9, i, 10 + i, 5 + i % 7, 2322 + i % 3, i)
                     for i in range(n)) + "\nFound %d errors in %d files.\n" % (n, n)


def build_report(n=400):
    ls = ["> app@1.0.0 build", "> webpack --mode production"]
    ls += ["asset chunk-%d.js %d KiB [emitted] [minimized] (name: chunk%d)" % (i, 10 + i % 50, i) for i in range(n)]
    ls += ["WARNING in ./src/legacy%d.js 12:4 Module Warning (from ./loader.js): deprecated API usage" % i for i in range(3)]
    ls.append("webpack 5.90.0 compiled with 3 warnings in 8123 ms")
    return "\n".join(ls) + "\n"


def small(cmdout):
    return cmdout


WORK = {  # name: (command, kind, exit code, synthetic text or None for a real command)
    "git-diff-large": ("git diff a757988~12 a757988", "diff", 0, None),
    "git-diff-small": ("git diff e9d8ac8~1 e9d8ac8 -- last7/reduce.py", "diff", 0, None),
    "git-diff-medium": ("git diff a85b0d5~1 a85b0d5 -- last7 tests", "diff", 0, None),
    "git-log-stat": ("git log -40 --stat a757988", "log", 0, None),
    "git-status": ("git status --short", "status", 0, None),
    "pytest-pass-verbose": ("pytest -v", "pass", 0, pytest_report(False)),
    "pytest-fail": ("pytest -v", "fail", 1, pytest_report(True)),
    "tsc-errors": ("tsc --noEmit", "fail", 2, tsc_report()),
    "npm-build-ok": ("npm run build", "pass", 0, build_report()),
}


def _subjects(text):
    out, want = [], False
    for l in text.split("\n"):
        if l.startswith("commit "):
            want = True
        elif want and l.startswith("    "):
            out.append(l.strip())
            want = False
    return out


def required(kind, text):
    if kind == "diff":
        files = re.findall(r"^diff --git a/(\S+) b/", text, re.M)
        ch = [l[1:].strip() for l in text.split("\n") if l[:1] in "+-" and l[:3] not in ("+++", "---") and len(l.strip()) > 3]
        mod = [l[1:].strip() for sec in re.split(r"^(?=diff --git )", text, flags=re.M) if sec and "\nnew file mode" not in sec for l in sec.split("\n")
               if l[:1] in "+-" and l[:3] not in ("+++", "---") and len(l.strip()) > 3]
        return {"files": files, "changed": ch, "changed_in_modified_files": mod, "hunks": [l for l in text.split("\n") if l.startswith("@@")]}
    if kind == "log":
        return {"commits": re.findall(r"^commit ([0-9a-f]{12})", text, re.M), "subjects": _subjects(text)}
    if kind == "fail":
        return {"ids": re.findall(r"^FAILED (\S+)", text, re.M) or re.findall(r"^(\S+\.ts)\(\d+,\d+\): error (TS\d+)", text, re.M), "final": [text.rstrip().split("\n")[-1]]}
    return {"final": [text.rstrip().split("\n")[-1]], "warn": [l for l in text.split("\n") if "WARNING" in l or "warn" in l.lower()]}


def score(kind, text, view):
    req, out = required(kind, text), {}
    for k, items in req.items():
        items = [" ".join(i) if isinstance(i, tuple) else i for i in items]
        if kind == "fail" and k == "ids":
            items = [i for i in req[k]]
            hit = [i for i in req[k] if (i if isinstance(i, str) else i[0]) in view]
            out[k] = (len(hit), len(items))
            continue
        out[k] = (sum(1 for i in items if i in view), len(items))
    return out


def run_rtk(rtk, cmd, kind, rc, synth, shim, env):
    t0 = time.perf_counter()
    r = subprocess.run([rtk, *cmd.split()], cwd=ROOT, capture_output=True, text=True, env=env)
    return r.stdout + r.stderr, r.returncode, time.perf_counter() - t0


def main(rtk, out):
    tmp = Path(tempfile.mkdtemp(prefix="l7-a14-"))
    shim = tmp / "bin"
    shim.mkdir()
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "RTK_TELEMETRY_DISABLED": "1", "RTK_DB_PATH": str(tmp / "rtk.db"), "RTK_TEE_DIR": str(tmp / "tee")}
    (tmp / "tee").mkdir()
    rows = []
    for name, (cmd, kind, rc, synth) in WORK.items():
        if synth is None:
            text = subprocess.run(cmd.split(), cwd=ROOT, capture_output=True, text=True).stdout
        else:
            text = synth
            f = tmp / (name + ".txt")
            f.write_text(text)
            exe = shim / cmd.split()[0]
            exe.write_text('#!/bin/sh\ncat "%s"\nexit %d\n' % (f, rc))
            exe.chmod(0o755)
        rtk_out, rtk_rc, rtk_s = run_rtk(rtk, cmd, kind, rc, synth, shim, env)
        engaged = rtk_out.strip() != text.strip()
        t0 = time.perf_counter()
        hooked = rc == 0 and len(text) >= MIN_CHARS
        with mock.patch.object(reduce, "_git_diff", lambda ls: None), mock.patch.object(reduce, "_git_log", lambda ls: None):
            old = (reduce.reduce(text, REF, 0) if hooked else None) or text
        new_t0 = time.perf_counter()
        new = (reduce.reduce(text, REF, 0) if hooked else None) or text
        new_s = time.perf_counter() - new_t0
        nat_opt = text if len(text) <= NATIVE_LIMIT else text[:2000] + " " * 250
        arms = {"native": text, "native_optimized": nat_opt, "rtk": rtk_out, "last7_old": old, "last7_new": new}
        row = {"workload": name, "command": cmd, "kind": kind, "exit": rc, "native_bytes": len(text), "rtk_engaged": engaged, "rtk_exit": rtk_rc,
               "last7_hooked": hooked, "rtk_seconds": round(rtk_s, 3), "last7_reduce_seconds": round(new_s, 4), "arms": {}}
        for a, v in arms.items():
            row["arms"][a] = {"bytes": len(v), "est_tokens": len(v) // 4, "preservation": score(kind, text, v)}
        row["last7_recovery_ref_needed"] = new != text
        rows.append(row)
    Path(out).write_text(json.dumps(rows, indent=1))
    for r in rows:
        print(r["workload"], "engaged" if r["rtk_engaged"] else "NOT-engaged", {a: v["bytes"] for a, v in r["arms"].items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
