"""Mission 12.4.2: minimal live activation checks. One short, identical task per mechanism, to prove each optimizer engages on a
naturally large successful output BEFORE any economic benchmark. Prompts only ask for a number; no optimizer is mentioned.

Probe RUN : `python3 replay.py` (27.7 KB, exit 0, no WARN-style marker) -> arms A (control), N, R, D2
Probe CAT : `cat events.log`    (23.6 KB, exit 0)                      -> arms A (control), D1 (RTK rewrites cat to `rtk read`)
"""
import json
import os
import sys
from pathlib import Path

from . import competitive, measure, run

TASK = "incident-triage"
LIMITS = {"max_turns": 6, "timeout_s": 120, "budget_usd": 0.20}
CAP_USD = 0.60
PROMPTS = {"RUN": "Run `python3 replay.py` once and reply with only the number of lines it printed that start with DIFF. Do not edit anything.",
           "CAT": "Run `cat events.log` once and reply with only the number of lines in it that contain `kind=retry`. Do not edit anything."}
SCHEDULE = [("RUN", "A"), ("RUN", "N"), ("RUN", "R"), ("RUN", "D2"), ("CAT", "A"), ("CAT", "D1")]
BASH_ALLOW = "Bash(python3 replay.py),Bash(cat events.log)"
IMAGE = "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"
ORIGINAL = {"RUN": 27732, "CAT": 23579}   # original stdout bytes of the frozen files, measured offline


def prepare(rival_root):
    os.environ.setdefault("LAST7_GRADER_IMAGE", IMAGE)
    arms = [a for _, a in SCHEDULE]
    root = run.prepare([TASK], 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", LIMITS["max_turns"],
                       LIMITS["budget_usd"], LIMITS["timeout_s"], tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True,
                       orders={TASK: [tuple(arms[:2]), tuple(arms[2:4]), tuple(arms[4:])]}, bash_allow=BASH_ALLOW, rival_root=rival_root)
    plan = run.load_json(root / "plan.json")
    for entry, (probe, arm) in zip(plan["schedule"], SCHEDULE):
        assert entry["arm"] == arm
        entry["probe"], entry["prompt"] = probe, PROMPTS[probe]
    run.write_json(root / "plan.json", plan)
    return root


def spent(root):
    return sum(float((json.loads(f.read_text()).get("metrics") or {}).get("estimated_cost_usd") or 0) for f in Path(root).glob(f"{TASK}-*/result.json"))


def execute(root):
    """Sequential; a session starts only if its worst case fits the aggregate cap; stops on any non-complete status."""
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    for s in plan["schedule"]:
        if (root / s["id"] / "result.json").exists():
            continue
        if spent(root) + LIMITS["budget_usd"] > CAP_USD + 1e-9:
            return {"stopped_before": s["id"], "reason": "cap", "spent_usd": round(spent(root), 4)}
        r = run.run_trial(root, s["id"])
        if r["status"] != "complete":
            return {"stopped_after": s["id"], "reason": r["status"], "spent_usd": round(spent(root), 4)}
    return {"complete": True, "spent_usd": round(spent(root), 4)}


def report(root):
    """Per session: delivered bytes per tool call vs the known original, mechanism counters, tokens, cost. Counts and sizes only."""
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    out = []
    for s in plan["schedule"]:
        f = root / s["id"] / "result.json"
        if not f.exists():
            continue
        r = json.loads(f.read_text())
        m = r.get("metrics") or {}
        bash = [d["bytes"] for d in r.get("delivered") or [] if d["tool"] == "Bash"]
        out.append({"id": s["id"], "probe": s["probe"], "arm": s["arm"], "status": r["status"], "original_bytes": ORIGINAL[s["probe"]],
                    "bash_results_delivered_bytes": bash,
                    "other_tool_results": [(d["tool"], d["bytes"]) for d in r.get("delivered") or [] if d["tool"] != "Bash"],
                    "engaged": any(0 < b < ORIGINAL[s["probe"]] / 2 for b in bash), "reduction": r.get("reduction"), "rival": r.get("rival"),
                    "tokens_total": sum(m.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
                    "cost_usd": m.get("estimated_cost_usd"), "wall_s": m.get("wall_seconds"), "tool_calls": m.get("tool_calls"),
                    "provider_checks": all((r.get("provider_checks") or {}).values())})
    return out


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1]) if len(sys.argv) > 1 else {"schedule": SCHEDULE, "cap_usd": CAP_USD, **LIMITS}, indent=1))
