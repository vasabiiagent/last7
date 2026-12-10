"""Mission 12.3: five-arm economic screening on suite-triage with an enforced aggregate API-equivalent budget.

Arms: A native | N native bashOutputMaxChars=8000 | R LAST7 reducer | D1 RTK | D2 Context Mode (D1/D2 adapters are blocked, see evidence).
Order: four rows over the five arms; each arm sits in four different positions; exhaustive search found no 4-row design with fewer than one repeated predecessor pair.
"""
import json
import sys
from pathlib import Path

from . import run

TASK = "suite-triage"
ARMS = ("A", "N", "R", "D1", "D2")
CAP_USD = 2.00
PER_SESSION = {"max_turns": 12, "timeout_s": 240, "budget_usd": 0.40}
BASH_ALLOW = "Bash(python3 check.py),Bash(python3 -m unittest:*)"


ROWS = [("A", "N", "R", "D1", "D2"), ("N", "D1", "A", "D2", "R"), ("R", "D2", "N", "A", "D1"), ("D2", "A", "D1", "R", "N")]


def balance(orders=ROWS):
    pairs = [(o[p - 1], o[p]) for o in orders for p in range(1, len(o))]
    return {"each_arm_in_4_distinct_positions": all(len({o.index(a) for o in orders}) == len(orders) for a in ARMS),
            "each_row_all_arms_once": all(sorted(o) == sorted(ARMS) for o in orders),
            "repeated_predecessor_pairs": len(pairs) - len(set(pairs)), "of_pairs": len(pairs)}   # exhaustive search: 1 is the minimum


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


def execute(root, arms_available=("A", "N", "R"), cap=CAP_USD):
    """Run the scheduled sessions in order, stopping on cap, invalid evidence, or an arm without a prepared adapter."""
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    for s in plan["schedule"]:
        if (root / s["id"] / "result.json").exists():
            continue
        ok, spent = may_start(root, cap)
        if not ok or s["arm"] not in arms_available:
            return {"stopped_before": s["id"], "reason": "cap" if not ok else "arm adapter not approved/prepared", "spent_usd": round(spent, 4)}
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
