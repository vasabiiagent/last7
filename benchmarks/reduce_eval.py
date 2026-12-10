"""Deterministic offline comparison: native Claude Code output limit vs the LAST7 reducer.

usage: python3 benchmarks/reduce_eval.py CORPUS.json OUT.json   (CORPUS: JSON list of output strings, kept private)
Native behaviour modelled from Claude Code 2.1.311: past `bashOutputMaxChars` the model gets the first 2000 chars
plus a path (the model call is simulated, the harness is not run). Token counts are bytes/4 ESTIMATES.
"""
import json, os, re, statistics, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from last7 import reduce  # noqa: E402

CRIT = re.compile(r"error|fail|traceback|exception|assert|warn|denied|fatal|panic|\bpassed\b|\bexit\b", re.I)
NOTICE = 250  # native path/preview notice overhead, chars


def critical(t):
    ls = t.split("\n")
    return {l for l in ls if CRIT.search(l)} | set([l for l in ls if l.strip()][-3:])


def native(t, lim):
    return (t, False) if len(t) <= lim else (t[:2000] + " " * NOTICE, True)


def last7(t):
    v = reduce.reduce(t, "/p/.last7/runtime/spill/0123456789abcdef01234567.txt", reduce.MIN_CHARS - 1)
    return (t, False) if v is None else (v, True)


def row(corpus, f):
    ob = mb = ct = cp = rec = eff = 0
    for t in corpus:
        v, cut = f(t)
        k = critical(t)
        miss = [l for l in k if l not in v]
        ob += len(t); mb += len(v); ct += len(k); cp += len(k) - len(miss); rec += bool(miss)
        eff += len(v) + (len(t) if miss else 0)  # a miss costs one full read-back (plus a turn, not counted)
    return {"orig_bytes": ob, "model_bytes": mb, "byte_reduction_pct": round(100 * (1 - mb / ob), 1),
            "critical_kept": f"{cp}/{ct}", "critical_kept_pct": round(100 * cp / ct, 1),
            "outputs_needing_recovery": rec, "bytes_incl_recovery": eff,
            "est_tokens_saved_incl_recovery": round((ob - eff) / 4)}


def exact_recovery(corpus):
    ok = n = 0
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve(); (root / ".git").mkdir()
        os.environ["HOME"] = d
        for t in corpus:
            if len(t) < reduce.MIN_CHARS:
                continue
            r = reduce.post({"tool_name": "Bash", "tool_response": {"stdout": t, "stderr": "", "interrupted": False}}, root)
            if r:
                n += 1
                v = r["hookSpecificOutput"]["updatedToolOutput"]["stdout"]
                ok += Path(v.rsplit("Full output: ", 1)[1].rstrip("]")).read_text() == t
    return {"reduced": n, "byte_exact": ok}


def latency(text, runs=40):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / ".git").mkdir()
        raw = json.dumps({"session_id": "s", "hook_event_name": "PostToolUse", "cwd": d, "tool_name": "Bash",
                          "tool_input": {"command": "x"}, "tool_use_id": "t",
                          "tool_response": {"stdout": text, "stderr": "", "interrupted": False}})
        env = {**os.environ, "HOME": d}
        ts = []
        for _ in range(runs):
            t0 = time.perf_counter()
            subprocess.run([sys.executable, "-I", "-c", f"import sys;sys.path.insert(0,{str(Path(__file__).resolve().parents[1])!r});"
                            "sys.argv=['x','guard','hook','--reduce'];import runpy;runpy.run_module('last7',run_name='__main__')"],
                           input=raw, text=True, capture_output=True, env=env)
            ts.append((time.perf_counter() - t0) * 1000)
        ts.sort()
        return {"median_ms": round(statistics.median(ts), 1), "p95_ms": round(ts[int(0.95 * len(ts)) - 1], 1), "runs": runs}


if __name__ == "__main__":
    corpus = json.load(open(sys.argv[1]))
    res = {"n": len(corpus), "arms": {"native_30000_default": row(corpus, lambda t: native(t, 30000)),
                                      "native_8000": row(corpus, lambda t: native(t, 8000)),
                                      "native_4000": row(corpus, lambda t: native(t, 4000)),
                                      "last7_reducer": row(corpus, last7)},
           "recovery": exact_recovery(corpus),
           "hook_latency_incl_interpreter_start": latency(max(corpus, key=len)),
           "note": "bytes measured; tokens estimated at 4 bytes/token; not provider-measured; critical set is "
                   "regex-defined and shares keywords with the reducer, so keyword-free information is unmeasured"}
    json.dump(res, open(sys.argv[2], "w"), indent=1)
    print(json.dumps(res, indent=1))
