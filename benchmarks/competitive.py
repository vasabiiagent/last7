"""Mission 11.3 offline preparation: three-arm economic benchmark (native, published v0.8.0, current LAST7) + competitor gate.

Launches no AI session and installs nothing. Competitors stay NOT TESTED until their install is reviewed and approved.

  python3 -m benchmarks.competitive prepare --out DIR      # offline checks + live plan (private, fresh workspaces)
  python3 -m benchmarks.competitive report PLAN_ROOT       # per-arm economics from completed trials
"""
import argparse
import json
import statistics
import subprocess
import sys
import tarfile
import io
from pathlib import Path

from . import measure, run
from .mission11 import LIMITS, arm_config

TASKS = ("report-trace", "resume-import")   # multi-file investigation, interrupted-project recovery
ARMS = ("A", "V", "C")                      # native, published v0.8.0 (active), current LAST7 (active)
ORDERS = {"report-trace": [("A", "V", "C")], "resume-import": [("V", "C", "A")]}  # cyclic Latin rows: each arm once per task


def extract_v080(dest):
    """Published tag as a plain file tree (git archive; no repository state or global settings touched)."""
    repo = run.HERE.parent
    commit = subprocess.run(["git", "rev-parse", "v0.8.0^{commit}"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
    data = subprocess.run(["git", "archive", "v0.8.0"], cwd=repo, capture_output=True, check=True).stdout
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter="data")
    return commit


def prepare(out):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    checks = {}

    def check(name, fn):
        try:
            checks[name] = bool(fn())
        except Exception as exc:  # noqa: BLE001
            checks[name] = f"FAIL {type(exc).__name__}: {exc}"

    tree = out / "v080"
    commit = extract_v080(tree)
    check("v080_tree_is_published_tag", lambda: '__version__ = "0.8.0"' in (tree / "last7/__init__.py").read_text()
          and (tree / "benchmarks/timed_hook.py").is_file())
    root = run.prepare(list(TASKS), 2, "A", LIMITS["model"], LIMITS["effort"], "2.1.311", LIMITS["max_turns"],
                       LIMITS["budget_usd_per_run"], LIMITS["timeout_s"], synthetic=False, tools=(*measure.TOOLS, "Bash"),
                       optimize=True, sandbox=True, orders=ORDERS, v080_root=tree)
    plan = run.load_json(root / "plan.json")
    sched = plan["schedule"]
    check("each_arm_once_per_task", lambda: all(sorted(s["arm"] for s in sched if s["challenge"] == t) == sorted(ARMS) for t in TASKS))
    check("positions_rotated", lambda: {s["arm"] for s in sched if s["challenge"] == TASKS[0]} == set(ARMS)
          and [s["arm"] for s in sched][0] != [s["arm"] for s in sched][3])
    cfg = {a: run.trial_settings(plan, a, root / f"{a}.jsonl", root / "ws") for a in ARMS}
    check("sandbox_and_permissions_identical", lambda: len({json.dumps([c["sandbox"], c["permissions"]], sort_keys=True) for c in cfg.values()}) == 1)
    cmd = lambda a: json.dumps(cfg[a].get("hooks", {}))  # noqa: E731
    check("published_tree_hidden_from_agent", lambda: all(str(tree) in c["sandbox"]["filesystem"]["denyRead"]
                                                          and f"Read({tree}/**)" in c["permissions"]["deny"] for c in cfg.values()))
    check("arm_A_no_hooks", lambda: "hooks" not in cfg["A"])
    check("arm_V_uses_published_wrapper_only", lambda: str(tree) in cmd("V") and str(run.HERE) not in cmd("V"))
    check("arm_C_uses_current_wrapper_only", lambda: str(run.HERE) in cmd("C") and str(tree) not in cmd("C"))
    check("same_event_registrations_V_C", lambda: cfg["V"]["hooks"].keys() == cfg["C"]["hooks"].keys())
    # published tree hook executes (offline SessionStart through its own wrapper); never a provider
    hook_log = root / "V-check.jsonl"
    p = subprocess.run([sys.executable, "-I", "-B", str(tree / "benchmarks/timed_hook.py"), str(hook_log), "--optimize"],
                       input=json.dumps({"hook_event_name": "SessionStart", "session_id": "x", "cwd": str(root)}).encode(),
                       capture_output=True, cwd=root, timeout=20)
    check("published_hook_runs_offline", lambda: p.returncode == 0 and hook_log.is_file())
    ev = {"schema": 1, "mission": "11.3", "kind": "offline preparation (no AI session, no install)", "live_sessions_run": 0,
          "v080_commit": commit, "implementation_sha256": run.implementation_id(), "checks": checks,
          "plan_root": str(root), "schedule": [(s["id"], s["arm"]) for s in sched], "limits": LIMITS}
    run.write_json(out / "mission-11-3-offline.json", ev)
    return ev


ARENA_LIMITS = {"max_turns": 20, "timeout_s": 400, "budget_usd_per_run": 0.8}   # proposed: bottle.py is ~4,000 lines
ARENA_TASKS = ("bottle-router-wildcard", "bottle-route-repr", "bottle-setattr-descriptor", "bottle-sendfile-resume", "bottle-config-filter")
SCREENING = {"bottle-router-wildcard": [("A", "C")], "bottle-route-repr": [("C", "A")]}   # at most two matched pairs


def arena_orders(reps=2):
    """Replicated benchmark: every task x {A, C} x reps, order alternating by task index and rep (counterbalanced)."""
    return {t: [("A", "C") if (i + r) % 2 == 0 else ("C", "A") for r in range(reps)] for i, t in enumerate(ARENA_TASKS)}


def prepare_arena(out, phase="screening"):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    orders = SCREENING if phase == "screening" else arena_orders()
    root = run.prepare(list(orders), 2, "A", LIMITS["model"], LIMITS["effort"], "2.1.311", ARENA_LIMITS["max_turns"],
                       ARENA_LIMITS["budget_usd_per_run"], ARENA_LIMITS["timeout_s"], tools=(*measure.TOOLS, "Bash"),
                       optimize=True, sandbox=True, orders=orders)
    plan = run.load_json(root / "plan.json")
    sched = plan["schedule"]
    checks = {
        "arms_A_C_only": {s["arm"] for s in sched} == {"A", "C"},
        "each_task_has_both_arms_per_group": all(sorted(a for a in g) == ["A", "C"] for o in orders.values() for g in o),
        "positions_balanced": phase == "screening" or sum(g[0] == "A" for o in orders.values() for g in o) == sum(len(o) for o in orders.values()) // 2,
        "starters_identical_across_arms": all(len({run.digest(root / s["id"] / "project" / "bottle.py") for s in sched if s["challenge"] == t}) == 1 for t in orders),
        "acceptance_outside_workspaces": not any(p.name == "acceptance.py" for p in root.rglob("acceptance.py")),
        "sandbox_on": plan["sandbox"] is True,
    }
    ev = {"schema": 1, "mission": "12.1", "phase": phase, "kind": "offline preparation (no AI session)", "checks": checks,
          "sessions": len(sched), "limits": {**LIMITS, **ARENA_LIMITS}, "worst_case_usd": round(len(sched) * ARENA_LIMITS["budget_usd_per_run"], 2),
          "schedule": [(s["id"], s["arm"]) for s in sched], "plan_root": str(root)}
    run.write_json(out / f"mission-12-1-{phase}.json", ev)
    return ev


def net_value(rows):
    """Cost per accepted task and net value vs native (positive = LAST7 cheaper). API-equivalent dollars, not subscription value."""
    a, c = rows.get("A"), rows.get("C")
    if not (a and c and a["cost_per_accepted_task_usd"] is not None and c["cost_per_accepted_task_usd"] is not None):
        return {"net_value_usd_per_accepted_task": None, "reason": "missing arm, no accepted task or unknown cost"}
    return {"net_value_usd_per_accepted_task": a["cost_per_accepted_task_usd"] - c["cost_per_accepted_task_usd"],
            "note": "time, quota and quality are reported separately; no subscription value is implied"}


def token_reduction(root):
    """Paired reductions (A -> C) per task in total processed and uncached tokens; target 30% needs all pairs, accepted both arms."""
    plan = run.load_json(Path(root) / "plan.json")
    by = {}
    for s in plan["schedule"]:
        f = Path(root) / s["id"] / "result.json"
        if not f.exists():
            continue
        r = run.load_json(f)
        m = r.get("metrics") or {}
        k = lambda n: m.get(n) or 0  # noqa: E731
        by.setdefault((s["challenge"], s["pair"]), {})[s["arm"]] = {
            "accepted": r.get("acceptance", {}).get("status") == "passed",
            "total": k("input_tokens") + k("output_tokens") + k("cache_read_input_tokens") + k("cache_creation_input_tokens"),
            "uncached": k("input_tokens") + k("output_tokens") + k("cache_creation_input_tokens")}
    pairs = [(key, v) for key, v in by.items() if {"A", "C"} <= v.keys()]
    rows = []
    for key, v in pairs:
        valid = v["A"]["accepted"] and v["C"]["accepted"]
        rows.append({"pair": f"{key[0]}#{key[1]}", "valid": valid,
                     **{n: (round(100 * (v["A"][n] - v["C"][n]) / v["A"][n], 1) if valid and v["A"][n] else None) for n in ("total", "uncached")}})
    vals = [r["total"] for r in rows if r["total"] is not None]
    verdict = ("NO DATA" if not vals else "PRELIMINARY: >=30% lower in every valid pair (needs independent replication)"
               if all(x >= 30 for x in vals) else "NOT SUPPORTED: not every valid pair is >=30% lower")
    return {"pairs": rows, "target_30pct_total_tokens": verdict, "note": "provider-reported tokens only; avoided bytes, denials and estimates never count"}


def report(root):
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    rows = {}
    for s in plan["schedule"]:
        f = root / s["id"] / "result.json"
        r = run.load_json(f) if f.exists() else None
        if r and r.get("status") != "started":
            rows.setdefault(s["arm"], []).append((s["challenge"], r))
    out = {"note": "single run per arm per task: preliminary; no variance estimate; no quota data", "arms": {}}
    for arm, items in rows.items():
        cost = [r["metrics"].get("estimated_cost_usd") for _, r in items]
        acc = [r.get("acceptance", {}).get("status") == "passed" for _, r in items]
        known = all(c is not None for c in cost)
        out["arms"][arm] = {"runs": len(items), "accepted": sum(acc), "total_cost_usd": sum(cost) if known else None,
                            "cost_per_accepted_task_usd": (sum(cost) / sum(acc)) if known and sum(acc) else None,
                            "tokens": {k: sum(r["metrics"].get(k) or 0 for _, r in items) for k in (
                                "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")},
                            "tool_calls": sum(r["metrics"].get("tool_calls") or 0 for _, r in items),
                            "repeated_operations": sum(r["metrics"].get("repeated_operations") or 0 for _, r in items),
                            "failed_operations": sum(r["metrics"].get("failed_operations") or 0 for _, r in items),
                            "wall_s_median": statistics.median(r["metrics"].get("wall_seconds") or 0 for _, r in items),
                            "guard_seconds": sum(r["metrics"].get("guard_seconds") or 0 for _, r in items)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("prepare", "report"))
    ap.add_argument("target")
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        ev = prepare(a.target)
        for k, v in ev["checks"].items():
            print(("PASS " if v is True else "FAIL ") + k, "" if v is True else v)
        print("plan:", ev["plan_root"])
        return 0 if all(v is True for v in ev["checks"].values()) else 1
    print(json.dumps(report(a.target), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
