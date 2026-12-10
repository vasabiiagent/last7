"""Mission 14.1.4 offline evaluation of decision-readiness: RTK vs the Gateway view before (fa04762) and after line-number annotation, on both frozen review workloads.

usage: python3 -m benchmarks.arena_exec RTK_BINARY OUT.json
Independent requirement per planted defect: its source line is visible in the view AND its head-file line number can be read from the view without
arithmetic (explicit `N:` prefix equal to the true head line). 'lookups_estimate' counts defects failing either test: each needs at least one extra
retrieval before a correct finding with a line number can be written. It is an estimate of retrieval need, NOT a measured number of model turns.
"""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from last7 import reduce

from .run import fixture_module

ROOT = Path(__file__).resolve().parent.parent
PREV = "fa04762"
TRUTH = {  # workload -> {defect: (file, head line, source text)}  (independent of every optimizer; from the fixtures' ground truth)
    "diff-review": {"bulk": ("shop/pricing.py", 17, "qty > BULK"), "reserve": ("shop/inventory.py", 18, "self._reserved[sku] = self._reserved.get(sku, 0) + qty"),
                    "round": ("shop/orders.py", 16, "total = round(subtotal + tax)"), "expiry": ("shop/auth.py", 19, "now > token"),
                    "band": ("shop/shipping.py", 9, "range(1, len"), "mutable": ("shop/export.py", 12, "seen=[]")},
    "diff-review-b": {"withdraw": ("ledger/accounts.py", 24, "amount < self.balance"), "order": ("ledger/transfer.py", 7, "src.withdraw(amount)"),
                      "tier": ("ledger/fees.py", 9, "amount > threshold"), "rate": ("ledger/rates.py", 17, "amount * table[src] / table[dst]"),
                      "slice": ("ledger/audit.py", 20, "entries[-count:-1]")},
}


TRUTH["diff-review-c"] = TRUTH["diff-review-b"]   # identical fixture and grader


def previous_reducer(tmp):
    pkg = tmp / "last7p"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "store.py").write_text((ROOT / "last7" / "store.py").read_text())
    (pkg / "reduce.py").write_text(subprocess.run(["git", "show", f"{PREV}:last7/reduce.py"], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    sys.path.insert(0, str(tmp))
    import importlib
    return importlib.import_module("last7p.reduce")


def judge(view, truth):
    out = {}
    for name, (f, line, src) in truth.items():
        visible = src in view
        numbered = any(re.match(rf"[+ ]{line}: ", l) and src in l for l in view.split("\n"))
        out[name] = {"visible": visible, "line_number_explicit": numbered}
    out["_lookups_estimate"] = sum(1 for k, v in out.items() if not (v["visible"] and v["line_number_explicit"]))
    return out


def main(rtk, outp):
    tmp = Path(tempfile.mkdtemp(prefix="l7-exec-"))
    prev = previous_reducer(tmp)
    rows = []
    for wl, truth in TRUTH.items():
        d = tmp / wl
        d.mkdir()
        fixture_module(wl).build(d)
        cmd = ["git", "diff", "review-base", "review-head"]
        native = subprocess.run(cmd, cwd=d, capture_output=True, text=True).stdout
        env = {**os.environ, "RTK_TELEMETRY_DISABLED": "1", "RTK_DB_PATH": str(tmp / "rtk.db"), "RTK_TEE_DIR": str(tmp / "tee")}
        (tmp / "tee").mkdir(exist_ok=True)
        t0 = time.perf_counter()
        r = subprocess.run([rtk, *cmd], cwd=d, capture_output=True, text=True, env=env).stdout
        rtk_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        p = prev.reduce(native, "/p/.last7/runtime/spill/0123456789abcdef01234567.txt", 0)
        prev_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        n = reduce.reduce(native, "/p/.last7/runtime/spill/0123456789abcdef01234567.txt", 0)
        new_s = time.perf_counter() - t0
        # recovery integrity through the real wrapper in a fresh project (exact spill)
        proj = tmp / (wl + "-w")
        proj.mkdir()
        fixture_module(wl).build(proj)
        w = subprocess.run([sys.executable, "-B", "-m", "last7", "guard", "exec", "--", *cmd], cwd=proj, capture_output=True, text=True,
                           env={**os.environ, "PYTHONPATH": str(ROOT), "CLAUDE_PROJECT_DIR": str(proj), "PYTHONDONTWRITEBYTECODE": "1"})
        m = re.search(r"\[LAST7 gateway: original (\d+) bytes, sha256 (\w+)\]", w.stdout)
        sp = re.search(r"Full output: (\S+?)\]\s*\Z", w.stdout)
        rows.append({"workload": wl, "native_bytes": len(native),
                     "delivered_bytes": {"native": len(native), "rtk": len(r), "gateway_fa04762": len(p or native), "gateway_improved": len(n or native)},
                     "local_reduce_seconds": {"rtk_process": round(rtk_s, 4), "gateway_fa04762": round(prev_s, 4), "gateway_improved": round(new_s, 4)},
                     "decision_readiness": {"rtk": judge(r, truth), "gateway_fa04762": judge(p or native, truth), "gateway_improved": judge(n or native, truth)},
                     "wrapper_exit": w.returncode, "wrapper_view_bytes": len(w.stdout),
                     "exact_recovery_sha256": bool(m and sp and hashlib.sha256(Path(sp.group(1)).read_bytes()).hexdigest() == m.group(2) == hashlib.sha256(native.encode()).hexdigest())})
    Path(outp).write_text(json.dumps(rows, indent=1))
    for r in rows:
        print(r["workload"], r["delivered_bytes"], {a: v["_lookups_estimate"] for a, v in r["decision_readiness"].items()}, "recovery", r["exact_recovery_sha256"], r["local_reduce_seconds"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
