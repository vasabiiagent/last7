"""Mission 09.4 preparation: isolated arm configurations, counterbalanced plan, reports.

Offline only: this module launches no AI session and installs no competitor. Acceptance tests stay in
the suite directory (hash-pinned), never inside an agent-writable workspace.

  python3 -m benchmarks.configs plan --out DIR --claude-version V --model M --effort E [--reps N] [--competitor NAME]
  python3 -m benchmarks.configs replay            # deterministic workload replay (arms B/C hooks), no AI
  python3 -m benchmarks.configs report ROWS.json  # per-arm summary incl. cost per successful task
"""
import argparse
import json
import shutil
import statistics
import sys
from pathlib import Path

from last7 import guard

from . import run, workloads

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
        wins = [r for r in rs if r["accepted"] is True and r["status"] == "ok"]
        costs = [r.get("cost_usd") for r in rs]
        known = all(isinstance(c, (int, float)) for c in costs)
        med = lambda k: (statistics.median(v) if (v := [r[k] for r in rs if isinstance(r.get(k), (int, float))]) else None)  # noqa: E731
        out[arm] = {"trials": len(rs), "accepted": len(wins), "failures": [r.get("id", f"{r['task']}-{r['rep']}") for r in rs if r not in wins],
                    "cost_total_usd": round(sum(costs), 6) if known else None,
                    "cost_per_success_usd": round(sum(costs) / len(wins), 6) if known and wins else None,
                    "median": {k: med(k) for k in METRICS}}
    return {"schema": 1, "arms": out,
            "note": "estimated cost is a provider estimate; no subscription-quota claim; compare only complete matched trials"}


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
    r = sub.add_parser("report")
    r.add_argument("rows", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        s = plan(a.out, a.claude_version, a.model, a.effort, a.reps, competitors=a.competitor)
        print(f"prepared {len(s['schedule'])} trials in {a.out}/suite.json (nothing was run)")
    elif a.cmd == "replay":
        print(json.dumps({n: workloads.replay(n) for n in workloads.WORKLOADS}, indent=2))
    else:
        print(json.dumps(summarize(json.loads(a.rows.read_text())), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
