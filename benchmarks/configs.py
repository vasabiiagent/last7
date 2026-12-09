"""Mission 09.4 preparation: isolated arm configurations, counterbalanced plan, reports.

Offline only: this module launches no AI session and installs no competitor. Acceptance tests stay in
the suite directory (hash-pinned), never inside an agent-writable workspace.

  python3 -m benchmarks.configs plan --out DIR --claude-version V --model M --effort E [--reps N] [--competitor NAME]
  python3 -m benchmarks.configs replay            # deterministic workload replay (arms B/C hooks), no AI
  python3 -m benchmarks.configs report ROWS.json  # per-arm summary incl. cost per successful task
"""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from last7 import guard

from . import measure, run, workloads

ARMS = {
    "A": {"name": "native Claude Code", "hooks": False, "optimize": False, "intervene": False},
    "B": {"name": "Claude Code + LAST7 advisory", "hooks": True, "optimize": True, "intervene": False},
    "C": {"name": "Claude Code + LAST7 active intervention", "hooks": True, "optimize": True, "intervene": True},
}
REQUIRED_ROW = ("task", "arm", "rep", "accepted", "status")
METRICS = ("cost_usd", "wall_s", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
           "tool_calls", "last7_overhead_ms", "advisory_bytes")


def latin_orders(arms, n):
    """Cyclic Latin square: over len(arms) consecutive reps every arm holds every position once."""
    return [[arms[(i + j) % len(arms)] for j in range(len(arms))] for i in range(n)]


def arm_settings(arm, log):
    """Claude settings.json content for one arm (A: none; B/C: production Guard hooks, timed)."""
    cfg = ARMS[arm]
    return run.settings("B" if cfg["hooks"] else "A", log, optimize=cfg["optimize"])


def competitor_spec(name):
    """Adapter slot for arm D. Never installs; `available` stays False until Mission 09.4 verifies it."""
    return {"arm": "D", "name": name, "available": False, "version": None,
            "required": ["pinned version", "same model/effort/CLI", "same prompt and starter", "isolated config"]}


def plan(out, version, model, effort, reps=3, seed="last7-09.4", competitors=()):
    arms = [*ARMS, *("D:" + c for c in competitors)]
    out = Path(out).resolve()
    if reps < 1 or not version or not model or not effort:
        raise ValueError("reps >= 1 and pinned claude version, model and effort are required")
    suite = {"schema": 1, "mode": "prepared-not-run", "seed": seed, "claude_code_version": version, "model": model,
             "effort": effort, "arms": {a: ARMS.get(a, competitor_spec(a[2:])) for a in arms},
             "acceptance": {}, "schedule": [], "metrics": METRICS,
             "rules": ["report every trial including failures", "cost per success = total cost of ALL arm trials / successes",
                       "cache tokens reported separately from uncached", "acceptance runs outside the workspace"]}
    for task in sorted(run.CHALLENGES):
        starter, prompt, acceptance = run.challenge_paths(task)
        suite["acceptance"][task] = {"path": str(acceptance), "sha256": run.digest(acceptance)}
        for rep, order in enumerate(latin_orders(arms, reps), 1):
            for pos, arm in enumerate(order, 1):
                ident = f"{task}-r{rep:02d}-{arm.replace(':', '_')}"
                project = out / "workspaces" / ident / "project"
                project.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(starter, project / starter.name)
                for ref in run.reference_paths(task):
                    shutil.copyfile(ref, project / ref.name)
                suite["schedule"].append({"id": ident, "task": task, "rep": rep, "arm": arm, "position": pos,
                                          "prompt_sha256": run.digest(prompt), "starter_sha256": run.digest(starter)})
    run.write_json(out / "suite.json", suite)
    return suite


def apply_arm_state(project, arm):
    """Per-workspace state for arm C: opt in to intervention. A/B stay advisory by default."""
    if ARMS.get(arm, {}).get("intervene"):
        guard.set_intervene(Path(project), on=True)


def summarize(rows):
    """Per-arm summary. Failures stay in the denominator; unknown values stay unknown."""
    arms = {}
    for r in rows:
        if not all(k in r for k in REQUIRED_ROW):
            raise ValueError(f"row missing required fields {REQUIRED_ROW}")
        arms.setdefault(r["arm"], []).append(r)
    out = {}
    for arm, rs in sorted(arms.items()):
        wins = [r for r in rs if r["accepted"] is True and _rows_ok(r)]
        costs = [r.get("cost_usd") for r in rs]
        known = all(isinstance(c, (int, float)) for c in costs)
        med = lambda k: (statistics.median(v) if (v := [r[k] for r in rs if isinstance(r.get(k), (int, float))]) else None)  # noqa: E731
        out[arm] = {"trials": len(rs), "accepted": len(wins), "invalid": sum(1 for r in rs if not r.get("valid", True)), "failures": [r.get("id", f"{r['task']}-{r['rep']}") for r in rs if r not in wins],
                    "cost_total_usd": round(sum(costs), 6) if known else None,
                    "cost_per_success_usd": round(sum(costs) / len(wins), 6) if known and wins else None,
                    "median": {k: med(k) for k in METRICS}}
    return {"schema": 1, "arms": out,
            "note": "estimated cost is a provider estimate; no subscription-quota claim; compare only complete matched trials"}


def _rows_ok(r):
    return r["status"] == "ok" and r.get("valid", True)


def rows_from_suite(suite):
    """Flatten a benchmarks.run suite into rows. Unattempted trials stay in as `not_run` (unknown cost)."""
    suite = Path(suite)
    plan = json.loads((suite / "plan.json").read_text())
    rows = []
    for t in plan["schedule"]:
        path = suite / t["id"] / "result.json"
        row = {"id": t["id"], "task": t["challenge"], "arm": t["arm"], "rep": t["pair"], "accepted": False,
               "status": "not_run", "valid": False}
        for k in METRICS:
            row[k] = None
        if path.is_file():
            res = json.loads(path.read_text())
            m = res.get("metrics") or {}
            ok = res.get("status") == "complete"
            row.update(status="ok" if ok else str(res.get("status")),
                       accepted=(res.get("acceptance") or {}).get("status") == "passed",
                       valid=ok and bool(res.get("provider_setup_confirmed")) and bool(res.get("guard_setup_confirmed")),
                       cost_usd=m.get("estimated_cost_usd"), wall_s=m.get("wall_seconds"),
                       input_tokens=m.get("input_tokens"), output_tokens=m.get("output_tokens"),
                       cache_read_tokens=m.get("cache_read_input_tokens"),
                       cache_write_tokens=m.get("cache_creation_input_tokens"), tool_calls=m.get("tool_calls"),
                       repeated_operations=m.get("repeated_operations"), failed_operations=m.get("failed_operations"),
                       last7_overhead_ms=None if m.get("guard_seconds") is None else m["guard_seconds"] * 1000,
                       advisory_bytes=m.get("guard_context_bytes"))
        rows.append(row)
    return rows


def verdict(summary, base="A", treat="C"):
    """Descriptive only. Percentages need complete, valid, accepted trials in both arms; else INCONCLUSIVE."""
    a, b = summary["arms"].get(base), summary["arms"].get(treat)
    if not a or not b or a["invalid"] or b["invalid"] or a["cost_per_success_usd"] is None or b["cost_per_success_usd"] is None:
        return {"verdict": "INCONCLUSIVE", "cost_per_success_delta_pct": None,
                "reason": "missing, invalid, incomplete-cost or zero-success arm"}
    delta = round((b["cost_per_success_usd"] - a["cost_per_success_usd"]) / a["cost_per_success_usd"] * 100, 2)
    return {"verdict": "PRELIMINARY" if min(a["trials"], b["trials"]) < 6 else "DESCRIPTIVE",
            "cost_per_success_delta_pct": delta, "direction": "lower" if delta < 0 else "higher" if delta > 0 else "equal",
            "reason": "small matched sample; estimated API-equivalent cost, not subscription quota or charges"}


def _stream(plan, project, usage, cost):
    """Provider-shaped fixture with one failing and one passing Bash call (tests parsing only)."""
    base = run.synthetic_events(plan, project)
    ev = [json.loads(x) for x in base.decode().splitlines()]
    ev[1]["tools"] = list(plan["tools"])
    call = lambda i, cmd: {"type": "assistant", "session_id": "synthetic", "message": {"model": plan["model"], "content": [  # noqa: E731
        {"type": "tool_use", "id": i, "name": "Bash", "input": {"command": cmd}}]}}
    res = lambda i, err: {"type": "user", "session_id": "synthetic", "message": {"content": [  # noqa: E731
        {"type": "tool_result", "tool_use_id": i, "is_error": err, "content": "x"}]}}
    ev[2:2] = [call("t1", "python3 -m unittest"), res("t1", True), call("t2", "python3 -m unittest"), res("t2", False)]
    ev[-1]["usage"], ev[-1]["total_cost_usd"] = usage, cost
    return "\n".join(json.dumps(e) for e in ev).encode()


def preflight():
    """Offline checks before any model usage. Returns {check: (ok, detail)}; launches no AI session."""
    out = {}

    def check(name, fn):
        try:
            out[name] = (bool(fn()), "")
        except Exception as exc:  # noqa: BLE001 - report, never crash the preflight
            out[name] = (False, f"{type(exc).__name__}: {exc}")

    tmp = Path(tempfile.mkdtemp(prefix="last7-preflight-")).resolve()
    task = "ledger-sync"
    root = run.prepare([task], 2, "A", "claude-sonnet-4-6", "low", "2.1.311", 6, 0.35, 120,
                       second="C", tools=(*measure.TOOLS, "Bash"))
    plan = run.load_json(root / "plan.json")
    sched = plan["schedule"]
    check("order_counterbalanced", lambda: [r["arm"] for r in sched] == ["A", "C", "C", "A"])
    check("starter_digests_identical", lambda: len({run.digest(root / r["id"] / "project" / "ledger.py") for r in sched}) == 1
          and run.digest(root / sched[0]["id"] / "project" / "ledger.py") == plan["challenges"][task]["starter"])
    check("acceptance_not_in_workspace", lambda: all(
        "acceptance.py" not in {p.name for p in (root / r["id"] / "project").iterdir()} for r in sched))
    check("plan_pins_implementation", lambda: plan["implementation_sha256"] == run.implementation_id())
    cfg = lambda arm: run.settings(arm, tmp / "g.jsonl", optimize=plan["optimize"] and arm in run.HOOK_ARMS)  # noqa: E731
    check("baseline_has_no_hooks", lambda: "hooks" not in cfg("A"))
    check("treatment_hooks_with_pretooluse", lambda: "PreToolUse" in cfg("C")["hooks"] and "PostToolUseFailure" in cfg("C")["hooks"])
    cmd = run.claude_command("claude", plan, tmp / "s.json")
    check("identical_tool_capabilities", lambda: cmd[cmd.index("--tools") + 1] == "Read,Glob,Grep,Edit,Write,Bash"
          and run.BASH_ALLOW in cmd[cmd.index("--allowedTools") + 1])
    check("limits_in_command", lambda: cmd[cmd.index("--max-turns") + 1] == "6" and "--max-budget-usd" in cmd)

    proj = tmp / "proj"
    proj.mkdir()
    from last7 import guard
    guard.set_intervene(proj, on=True)
    wrapper = [sys.executable, "-I", "-B", str(run.HERE / "timed_hook.py"), str(tmp / "hook.jsonl"), "--optimize"]

    def hook(event, command, sid="pf", fail=False):
        name = "PostToolUseFailure" if fail else event
        payload = {"session_id": sid, "hook_event_name": name, "cwd": str(proj), "tool_name": "Bash",
                   "tool_input": {"command": command}}
        return subprocess.run(wrapper, input=json.dumps(payload).encode(), capture_output=True, cwd=proj, timeout=20).stdout.decode()

    for _ in range(3):
        hook("PostToolUse", "python3 -m unittest", fail=True)
    denied = json.loads(hook("PreToolUse", "python3 -m unittest") or "{}").get("hookSpecificOutput", {})
    check("active_emits_documented_deny", lambda: denied.get("permissionDecision") == "deny" and denied.get("hookEventName") == "PreToolUse")
    other = hook("PreToolUse", "python3 -m unittest test_ledger")
    check("legitimate_operation_unaffected", lambda: "permissionDecision" not in other)
    check("other_session_unaffected", lambda: "permissionDecision" not in hook("PreToolUse", "python3 -m unittest", sid="other"))
    check("hook_overhead_logged", lambda: (tmp / "hook.jsonl").is_file() and len((tmp / "hook.jsonl").read_text().splitlines()) >= 5)

    sol = tmp / "sol"
    sol.mkdir()
    chal = run.HERE / "challenges" / task
    for f in (chal / "starter").iterdir():
        shutil.copyfile(f, sol / f.name)
    check("acceptance_fails_on_starter", lambda: run.evaluate(sol, task, "A", trusted_fixture=True)["status"] == "failed")
    shutil.copyfile(chal / "solution" / "ledger.py", sol / "ledger.py")
    check("acceptance_passes_on_reference", lambda: run.evaluate(sol, task, "A", trusted_fixture=True)["status"] == "passed")
    (sol / "extra.py").write_text("x")
    check("acceptance_rejects_extra_files", lambda: run.evaluate(sol, task, "A", trusted_fixture=True)["status"] == "invalid_deliverable")

    usage = {"input_tokens": 40, "output_tokens": 8, "cache_read_input_tokens": 500, "cache_creation_input_tokens": 70}
    m, checks, _, ok = measure.provider_metrics(_stream(plan, proj, usage, 0.01), plan, proj, tuple(plan["tools"]))
    check("provider_parse_cache_and_bash", lambda: ok and all(checks.values()) and m["cache_read_input_tokens"] == 500
          and m["cache_creation_input_tokens"] == 70 and m["tool_calls"] == 2 and m["failed_operations"] == 1
          and m["repeated_operations"] == 1 and m["estimated_cost_usd"] == 0.01)
    m2, c2, _, ok2 = measure.provider_metrics(b"", plan, proj, tuple(plan["tools"]))
    check("missing_data_stays_unknown", lambda: not ok2 and not all(c2.values()) and m2["estimated_cost_usd"] is None
          and m2["tool_calls"] is None)
    t0 = time.perf_counter()
    _, _, status, _ = run.collect([sys.executable, "-c", "import time; time.sleep(30)"], tmp,
                              {**run.environment(), **{k: v for k, v in os.environ.items()
                                                       if k.upper() in {"SYSTEMROOT", "WINDIR"}}}, 1)
    check("timeout_enforced", lambda: status == "timed_out" and time.perf_counter() - t0 < 10)
    rows = [{"task": "t", "arm": "A", "rep": 1, "accepted": False, "status": "timed_out", "cost_usd": 0.2},
            {"task": "t", "arm": "C", "rep": 1, "accepted": True, "status": "ok", "cost_usd": None}]
    sm = summarize(rows)
    check("failures_and_unknown_cost_reported", lambda: sm["arms"]["A"]["failures"] and sm["arms"]["A"]["cost_per_success_usd"] is None
          and sm["arms"]["C"]["cost_per_success_usd"] is None and verdict(sm)["verdict"] == "INCONCLUSIVE")
    check("result_written_once", lambda: _write_twice_fails(tmp / "r.json"))
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(root, ignore_errors=True)
    return out


def _write_twice_fails(path):
    run.write_json(path, {"a": 1}, exclusive=True)
    try:
        run.write_json(path, {"a": 2}, exclusive=True)
    except FileExistsError:
        return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(prog="benchmarks.configs")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--claude-version", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--effort", required=True)
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--competitor", action="append", default=[])
    sub.add_parser("replay")
    sub.add_parser("preflight")
    f = sub.add_parser("suite-report")
    f.add_argument("suite", type=Path)
    r = sub.add_parser("report")
    r.add_argument("rows", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        s = plan(a.out, a.claude_version, a.model, a.effort, a.reps, competitors=a.competitor)
        print(f"prepared {len(s['schedule'])} trials in {a.out}/suite.json (nothing was run)")
    elif a.cmd == "replay":
        print(json.dumps({n: workloads.replay(n) for n in workloads.WORKLOADS}, indent=2))
    elif a.cmd == "preflight":
        res = preflight()
        for k, (ok, d) in res.items():
            print(f"{'PASS' if ok else 'FAIL'} {k} {d}")
        return int(not all(ok for ok, _ in res.values()))
    elif a.cmd == "suite-report":
        sm = summarize(rows_from_suite(a.suite))
        print(json.dumps({**sm, "verdict": verdict(sm)}, indent=2))
    else:
        print(json.dumps(summarize(json.loads(a.rows.read_text())), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
