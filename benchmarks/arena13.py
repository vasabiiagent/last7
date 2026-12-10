"""Mission 13.4 (arena13): competitive arena on the frozen audit-triage task (successful 18.9 KB report). A, N, R, D2 in two reversed blocks.

RTK (D1) is not run: `rtk rewrite` returns no rewrite for `python3 audit.py` (same for replay.py), so it cannot act on this task.
Limits per session: 12 turns, 240 s, $0.30; aggregate $3.00. Provider tokens only; no quota inference.
"""
import json
import os
import sys
from pathlib import Path

from . import competitive, measure, run, screen

TASK = "audit-triage"
LIMITS = {"max_turns": 12, "timeout_s": 240, "budget_usd": 0.30}
CAP_USD = 3.00
ORDERS = [("A", "N", "R", "D2"), ("D2", "R", "N", "A")]
GATE = ("python3 audit.py",)
BASH_ALLOW = "Bash(python3 audit.py)"
IMAGE = "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"


def prepare(rival_root):
    os.environ.setdefault("LAST7_GRADER_IMAGE", IMAGE)
    return run.prepare([TASK], 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", LIMITS["max_turns"],
                       LIMITS["budget_usd"], LIMITS["timeout_s"], tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True,
                       orders={TASK: ORDERS}, bash_allow=BASH_ALLOW, rival_root=rival_root, gate=GATE)


def execute(root, block):
    """Runs the sessions of one block (1 or 2); stops on any non-complete session or when the next worst case exceeds the cap."""
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    for s in plan["schedule"][(block - 1) * 4:block * 4]:
        if (root / s["id"] / "result.json").exists():
            continue
        spent = screen.cost_of(root)
        if spent + LIMITS["budget_usd"] > CAP_USD + 1e-9:
            return {"stopped_before": s["id"], "reason": "cap", "spent_usd": round(spent, 4)}
        r = run.run_trial(root, s["id"])
        if r["status"] != "complete":
            return {"stopped_after": s["id"], "reason": r["status"], "spent_usd": round(screen.cost_of(root), 4)}
    return {"block_done": block, "spent_usd": round(screen.cost_of(root), 4)}


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1], int(sys.argv[2])) if len(sys.argv) > 2 else prepare(sys.argv[1]) and "prepared", default=str))
