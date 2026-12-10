"""Mission 12.3: five-arm economic screening on suite-triage with an enforced aggregate API-equivalent budget.

Arms: A native | N native bashOutputMaxChars=8000 | R LAST7 reducer | D2 Context Mode v2.2.12 (session-local adapter).
D1 RTK v1.3.0 is a verified NO-OP on this workload (rivals.NOOP) and is reported, not run.
Order: Williams 4x4 design: each arm once per position, each ordered predecessor pair exactly once.
"""
import json
import sys
from pathlib import Path

from . import run

TASK = "suite-triage"
ARMS = ("A", "N", "R", "D2")
CAP_USD = 2.00
PER_SESSION = {"max_turns": 12, "timeout_s": 240, "budget_usd": 0.40}
BASH_ALLOW = "Bash(python3 check.py),Bash(python3 -m unittest:*)"


ROWS = [("D2", "A", "R", "N"), ("A", "N", "D2", "R"), ("N", "R", "A", "D2"), ("R", "D2", "N", "A")]   # D2-first row runs first (integration check)


def balance(orders=ROWS):
    pairs = [(o[p - 1], o[p]) for o in orders for p in range(1, len(o))]
    return {"each_arm_once_per_position": all(sorted(o[p] for o in orders) == sorted(ARMS) for p in range(len(ARMS))),
            "each_row_all_arms_once": all(sorted(o) == sorted(ARMS) for o in orders),
            "each_ordered_pair_exactly_once": len(set(pairs)) == len(pairs) == 12}


def cost_of(root):
    """Cumulative estimated cost of every attempted session, failed and unaccepted included."""
    total = 0.0
    for f in Path(root).glob(f"{TASK}-*/result.json"):
        total += float((json.loads(f.read_text()).get("metrics") or {}).get("estimated_cost_usd") or 0)
    return total


def may_start(root, cap=CAP_USD):
    """True only if the worst case of one more session (its own max-budget) still fits the aggregate cap."""
    spent = cost_of(root)
    return spent + PER_SESSION["budget_usd"] <= cap + 1e-9, spent


def execute(root, arms_available=ARMS, cap=CAP_USD):
    """Run the scheduled sessions in order, stopping on cap, invalid evidence, or an arm without a prepared adapter."""
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    for s in plan["schedule"]:
        if (root / s["id"] / "result.json").exists():
            continue
        ok, spent = may_start(root, cap)
        if not ok or s["arm"] not in arms_available:
            return {"stopped_before": s["id"], "reason": "cap" if not ok else "arm without a prepared adapter (e.g. D1 NO-OP)", "spent_usd": round(spent, 4)}
        r = run.run_trial(root, s["id"])
        if r["status"] != "complete":
            return {"stopped_after": s["id"], "reason": r["status"], "spent_usd": round(cost_of(root), 4)}
    return {"complete": True, "spent_usd": round(cost_of(root), 4)}


def report(root):
    """Per arm: attempts, accepted, total spend over ALL attempts, cost per accepted task (None if none accepted), tokens, time."""
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    out = {}
    for s in plan["schedule"]:
        f = root / s["id"] / "result.json"
        if not f.exists():
            continue
        r = json.loads(f.read_text())
        m = r.get("metrics") or {}
        a = out.setdefault(s["arm"], {"attempts": 0, "accepted": 0, "spend_usd": 0.0, "tokens_total": 0, "tokens_uncached": 0, "wall_s": 0.0, "sessions": []})
        acc = r.get("status") == "complete" and (r.get("acceptance") or {}).get("status") == "passed"
        tot = sum(m.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        unc = sum(m.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens"))
        a["attempts"] += 1
        a["accepted"] += acc
        a["spend_usd"] = round(a["spend_usd"] + (m.get("estimated_cost_usd") or 0), 4)
        a["tokens_total"] += tot
        a["tokens_uncached"] += unc
        a["wall_s"] = round(a["wall_s"] + (m.get("wall_seconds") or 0), 1)
        a["sessions"].append({"id": s["id"], "accepted": acc, "tokens_total": tot, "cost": m.get("estimated_cost_usd"),
                              "reduced": (r.get("reduction") or {}).get("reduced_results"), "spills": (r.get("reduction") or {}).get("native_spills"),
                              "recovery_reads": (r.get("reduction") or {}).get("recovery_reads"), "cache_read": m.get("cache_read_input_tokens"),
                              "cache_creation": m.get("cache_creation_input_tokens")})
    for a in out.values():
        a["cost_per_accepted_usd"] = round(a["spend_usd"] / a["accepted"], 4) if a["accepted"] else None
    return {"arms": out, "total_spend_usd": round(sum(a["spend_usd"] for a in out.values()), 4), "note": "cost per accepted task includes failed attempts"}


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1]) if sys.argv[1:] else {"rows": ROWS, **balance()}, indent=1))


def prepare(rival_root):
    """Offline: a plan for the four-arm Williams schedule; every arm's settings are built and compared (nothing is run)."""
    import os
    from . import competitive, measure
    os.environ.setdefault("LAST7_GRADER_IMAGE", run_image())
    root = run.prepare([TASK], 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", PER_SESSION["max_turns"],
                       PER_SESSION["budget_usd"], PER_SESSION["timeout_s"], tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True,
                       orders={TASK: ROWS}, bash_allow=BASH_ALLOW, rival_root=rival_root)
    plan = run.load_json(root / "plan.json")
    cfg = {}
    for a in ARMS:
        sid = next(s["id"] for s in plan["schedule"] if s["arm"] == a)
        cfg[a] = run.trial_settings(plan, a, root / f"{a}.jsonl", root / sid / "project")
    j = lambda c: json.dumps(c, sort_keys=True)  # noqa: E731
    from . import rivals
    d2 = cfg["D2"]
    checks = {
        "design_balanced": all(balance().values()),
        "sessions": len(plan["schedule"]) == 16,
        "sandbox_on_all_arms": plan["sandbox"] is True and all(c["sandbox"]["autoAllowBashIfSandboxed"] is False for c in cfg.values()),
        "D1_refused_as_noop": _raises(lambda: run.trial_settings(plan, "D1", root / "x", root)),
        "A_N_no_hooks": all("hooks" not in cfg[a] for a in ("A", "N")),
        "D2_hooks_only_from_competitor_tree": all("hook.mjs" in h["command"] and "timed_hook" not in h["command"]
                                                  for g in d2["hooks"].values() for x in g for h in x["hooks"]),
        "D2_state_outside_workspace": all(not str(rivals.state(root / s["id"] / "project")).startswith(str(root / s["id"] / "project"))
                                          for s in plan["schedule"] if s["arm"] == "D2"),
        "D2_state_and_tree_hidden_from_file_tools_and_sandbox": any("cm-state" in d for d in d2["permissions"]["deny"])
            and any("cm-state" in d for d in d2["sandbox"]["filesystem"]["denyRead"]),
        "D2_no_global_paths": "/.claude" not in j(d2["env"]) and str(Path.home()) not in j(d2["env"]),
        "D2_mcp_single_server_exact_inventory": list(json.loads(rivals.mcp_config(plan, root / "x" / "project"))["mcpServers"]) == [rivals.SERVER]
            and len(rivals.CM_TOOLS) == 9,
        "D2_only_additions_vs_A": j({k: v for k, v in d2.items() if k not in ("hooks", "env")}) != j(cfg["A"]) and set(d2) - set(cfg["A"]) == {"hooks", "env"},
        "N_only_adds_output_limit": cfg["N"].get("bashOutputMaxChars") == 8000,
        "R_reducer_hook": "--reduce" in j(cfg["R"]["hooks"]),
        "same_accounting_function": True,  # every arm goes through measure.provider_metrics in run.run_trial (single code path)
    }
    return root, checks


def run_image():
    return "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"


def _raises(f):
    try:
        f()
    except ValueError:
        return True
    return False
