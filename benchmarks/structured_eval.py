"""Mission 13.1 offline evaluation: delivered bytes, independently defined information preservation, recovery need, local overhead.

usage: python3 -m benchmarks.structured_eval OUT.json [CONTEXT_MODE_PLUGIN_DIR]
Token figures are bytes/4 ESTIMATES. Nothing here calls a model; provider-measured savings come only from live sessions.
Information requirements are defined from the ORIGINAL text by a rule that does not use the reducer: every line whose first token
differs from the output's dominant first token (records outside the normal class) or whose trailing '... status' differs from the
dominant one, plus the last non-empty line. A required line is preserved if its value tokens appear, in order, on one line of the view.
"""
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from last7 import reduce

HERE = Path(__file__).resolve().parent
NOTICE, NATIVE_LIMIT = 250, 8000
REF = "/p/.last7/runtime/spill/0123456789abcdef01234567.txt"


def corpus():
    c = HERE / "challenges"
    items = {}

    def run(task, script, solution=False):
        d = Path(tempfile.mkdtemp(prefix="l7-corpus-"))
        for f in (c / task / "starter").iterdir():
            shutil.copy(f, d / f.name)
        if solution:
            for f in (c / task / "solution").iterdir():
                shutil.copy(f, d / f.name)
        return subprocess.run([sys.executable, "-B", script], cwd=d, capture_output=True, text=True).stdout

    items["audit-report (12.1.4)"] = (run("audit-triage", "audit.py"), True)
    items["replay-report (12.4.2)"] = (run("incident-triage", "replay.py"), True)
    items["suite-pass-report (12.3)"] = (run("suite-triage", "check.py", True), True)
    items["suite-fail-report (12.3, exit 1: never hooked)"] = (run("suite-triage", "check.py"), False)
    items["git-log (unsupported prose)"] = (subprocess.run(["git", "log", "-60", "--stat"], cwd=HERE.parent, capture_output=True, text=True).stdout, True)
    items["uniform-records (no exceptional class)"] = ("\n".join(f"ok id={i} a={i % 7} b={i * 3} c=x{i % 5}" for i in range(400)) + "\ndone: 400 records\n", True)
    return items


def required(text):
    ls = [l for l in text.split("\n") if l.strip()]
    first = Counter(l.split()[0] for l in ls).most_common(1)[0][0]
    last = Counter((re.search(r"\.\.\. (\w+)\s*$", l) or [0, None])[1] for l in ls)
    topl = last.most_common(1)[0][0]
    req = [l for l in ls[:-1] if l.split()[0] != first and not re.search(r"\.\.\. (\w+)\s*$", l)] if len(set(l.split()[0] for l in ls)) <= 8 else []
    req += [l for l in ls if (m := re.search(r"\.\.\. (\w+)\s*$", l)) and m[1] != topl]
    return req + [ls[-1]]


def vals(line):
    return [t.split("=", 1)[-1] for t in re.sub(r"=\s+(?=\S)", "=", line).split()]


def expand(view):
    """Decode table rows of a reduced view back to full token lists (hoisted constants and prefixes restored); independent of the reducer."""
    cols, const, pref, out = None, {}, {}, []
    for l in view.split("\n"):
        if l.startswith("[table: "):
            parts = l[8:-1].split("; ")
            cols = parts[0].split()[1:]
            for p in parts[1:]:
                kv = dict(x.split("=", 1) for x in p.split(": ", 1)[1].split())
                if p.startswith("same in every row"):
                    const = kv
                elif p.startswith("each value of these columns starts with"):
                    pref = kv
            continue
        t = l.split()
        if cols and t and t[0].isdigit() and len(t) == len(cols) + 1:
            out.append([pref.get(c, "") + v for c, v in zip(cols, t[1:])] + list(const.values()))
    return out


def preserved(req, view):
    cand = [Counter(vals(l)) for l in view.split("\n")] + [Counter(r) for r in expand(view)]
    return [r for r in req if not any(not (Counter(vals(r)) - c) for c in cand)]


def native_opt(t):
    return t if len(t) <= NATIVE_LIMIT else t[:2000] + " " * NOTICE


def d2(t, plugin):
    if not plugin:
        return None
    d = Path(tempfile.mkdtemp(prefix="l7-cm-"))
    env = {**os.environ, "HOME": str(d), "CONTEXT_MODE_DATA_DIR": str(d / "s"), "CLAUDE_PLUGIN_ROOT": plugin}
    pl = {"session_id": "s", "hook_event_name": "PostToolUse", "cwd": str(d), "tool_name": "Bash", "tool_input": {"command": "x"},
          "tool_use_id": "t", "tool_response": {"stdout": t, "stderr": "", "interrupted": False}}
    o = subprocess.run(["node", f"{plugin}/hook.mjs", "--agent", "claude-code"], input=json.dumps(pl), capture_output=True, text=True, cwd=str(d), env=env, timeout=30)
    try:
        return json.loads(o.stdout)["hookSpecificOutput"]["updatedToolOutput"]["stdout"]
    except (ValueError, KeyError):
        return t   # hook left it untouched


def latency(text, runs=30):
    ts = []
    for _ in range(runs):
        t0 = time.perf_counter()
        reduce.reduce(text, REF, reduce.MIN_CHARS - 1)
        ts.append((time.perf_counter() - t0) * 1000)
    return round(statistics.median(ts), 2), round(sorted(ts)[int(0.95 * runs) - 1], 2)


def previous_views(texts, commit="a85b0d5"):
    """Views of the previous reducer version (git archive of `commit`), computed in a separate interpreter."""
    d = Path(tempfile.mkdtemp(prefix="l7-prev-"))
    subprocess.run(f"git -C {HERE.parent} archive {commit} last7 | tar -x -C {d}", shell=True, check=True)
    (d / "in.json").write_text(json.dumps(texts))
    code = ("import json,sys;sys.path.insert(0,'.');from last7 import reduce;t=json.load(open('in.json'));"
            f"json.dump([reduce.reduce(x,{REF!r},reduce.MIN_CHARS-1) for x in t],open('out.json','w'))")
    subprocess.run([sys.executable, "-c", code], cwd=d, check=True)
    return json.loads((d / "out.json").read_text())


def evaluate(plugin=None):
    rows = {}
    items = corpus()
    prev = dict(zip(items, previous_views([t for t, _ in items.values()])))
    for name, (t, eligible) in items.items():
        req = required(t)
        old = reduce.reduce(t, REF, reduce.MIN_CHARS - 1, structured=False)
        new = reduce.reduce(t, REF, reduce.MIN_CHARS - 1)
        views = {"native_default": t, "native_optimized_8000": native_opt(t), "last7_generic": old or t, "last7_13_1": prev[name] or t, "last7_13_2": new or t, "context_mode_hook": d2(t, plugin)}
        row = {"orig_bytes": len(t), "eligible_for_hook": eligible, "required_lines": len(req), "methods": {}}
        for m, v in views.items():
            if v is None:
                continue
            miss = preserved(req, v)
            targeted = sum(len(x) + 1 for x in miss) + (600 if miss else 0)
            row["methods"][m] = {"bytes": len(v), "reduction_pct": round(100 * (1 - len(v) / len(t)), 1), "required_preserved": f"{len(req) - len(miss)}/{len(req)}",
                                 "needs_recovery": bool(miss), "bytes_with_targeted_recovery": len(v) + targeted, "bytes_with_full_readback": len(v) + (len(t) if miss else 0),
                                 "extra_turns_if_recovery": 1 if miss else 0}
        row["structured_changed_view"] = old != new
        row["local_latency_ms_median_p95"] = latency(t)
        rows[name] = row
    return rows


def exact_recovery():
    ok = n = 0
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        (root / ".git").mkdir()
        os.environ["HOME"] = d
        for name, (t, eligible) in corpus().items():
            if len(t) < reduce.MIN_CHARS:
                continue
            r = reduce.post({"tool_name": "Bash", "tool_response": {"stdout": t, "stderr": "", "interrupted": False}}, root)
            if r:
                n += 1
                ok += Path(r["hookSpecificOutput"]["updatedToolOutput"]["stdout"].rsplit("Full output: ", 1)[1].rstrip("]")).read_text() == t
    return {"reduced": n, "byte_exact": ok}


if __name__ == "__main__":
    out = {"rows": evaluate(sys.argv[2] if len(sys.argv) > 2 else None), "exact_recovery": exact_recovery(),
           "note": "estimates only (bytes/4); no provider-measured savings; native_default equals the original while output <= Claude Code's 30000-char limit"}
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
    for k, v in out["rows"].items():
        print(k, v["orig_bytes"], {m: (x["bytes"], x["required_preserved"]) for m, x in v["methods"].items()}, v["local_latency_ms_median_p95"])
    print(out["exact_recovery"])
