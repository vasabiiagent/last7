"""Mission 13.2: minimal live proof, Native Optimized (N) vs LAST7 with the structured reducer (R), counterbalanced N R / R N.

Same task (incident-triage, independent Docker acceptance), model, effort, permissions and exact-command gate for both arms.
Four sessions at most: 8 turns, 180 s, $0.20 each, $0.80 aggregate. Provider tokens only; no quota inference.
"""
import json
import os
import sys
from pathlib import Path

from . import competitive, measure, run, screen

TASK = "incident-triage"
LIMITS = {"max_turns": 8, "timeout_s": 180, "budget_usd": 0.20}
CAP_USD = 0.80
ORDERS = [("N", "R"), ("R", "N")]
GATE = ("python3 replay.py", "cat events.log")
BASH_ALLOW = "Bash(python3 replay.py),Bash(cat events.log)"


def prepare():
    os.environ.setdefault("LAST7_GRADER_IMAGE", "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612")
    root = run.prepare([TASK], 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", LIMITS["max_turns"],
                       LIMITS["budget_usd"], LIMITS["timeout_s"], tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True,
                       orders={TASK: ORDERS}, bash_allow=BASH_ALLOW, gate=GATE)
    plan = run.load_json(root / "plan.json")
    cfg = {s["arm"]: run.trial_settings(plan, s["arm"], root / f"{s['arm']}.jsonl", root / s["id"] / "project") for s in plan["schedule"]}
    j = lambda c: json.dumps(c, sort_keys=True)  # noqa: E731
    sid = {s["arm"]: s["id"] for s in plan["schedule"]}
    strip = lambda c: {k: v for k, v in c.items() if k not in ("hooks", "bashOutputMaxChars", "permissions")}  # noqa: E731
    checks = {
        "four_sessions_counterbalanced": [s["arm"] for s in plan["schedule"]] == ["N", "R", "R", "N"],
        "limits": (plan["max_turns"], plan["timeout_seconds"], plan["estimated_budget_usd_per_run"]) == (8, 180, 0.20),
        "same_model_effort": plan["model"] == competitive.LIMITS["model"] and plan["effort"] == competitive.LIMITS["effort"],
        "gate_first_and_identical": len({c["hooks"]["PreToolUse"][0]["hooks"][0]["command"] for c in cfg.values()}) == 1
            and all(c["hooks"]["PreToolUse"][0]["matcher"] == "Bash" for c in cfg.values()),
        "N_only_native_limit": cfg["N"].get("bashOutputMaxChars") == 8000 and list(cfg["N"]["hooks"]) == ["PreToolUse"],
        "R_reducer_no_native_limit": "bashOutputMaxChars" not in cfg["R"] and "--reduce" in j(cfg["R"]["hooks"]),
        "sandbox_identical": len({j(c["sandbox"]).replace(sid[a], "ID") for a, c in cfg.items()}) == 1,
        "other_settings_identical": len({j(strip(c)).replace(sid[a], "ID") for a, c in cfg.items()}) == 1,
        "R_spill_readable_N_not_needed": "Read(.last7)" not in cfg["R"]["permissions"]["deny"],
        "acceptance_outside_workspace": not any(p.name == "acceptance.py" for p in root.rglob("acceptance.py")),
    }
    return root, checks


def execute(root):
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    for s in plan["schedule"]:
        if (root / s["id"] / "result.json").exists():
            continue
        spent = screen.cost_of(root)
        if spent + LIMITS["budget_usd"] > CAP_USD + 1e-9:
            return {"stopped_before": s["id"], "reason": "cap", "spent_usd": round(spent, 4)}
        r = run.run_trial(root, s["id"])
        if r["status"] != "complete":
            return {"stopped_after": s["id"], "reason": r["status"], "spent_usd": round(screen.cost_of(root), 4)}
    return {"complete": True, "spent_usd": round(screen.cost_of(root), 4)}


def report(root):
    return screen.report(root)


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1]) if len(sys.argv) > 1 else {"orders": ORDERS, "cap_usd": CAP_USD, **LIMITS}, indent=1))
