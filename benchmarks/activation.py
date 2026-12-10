"""Mission 12.4.2: minimal live activation checks. One short, identical task per mechanism, to prove each optimizer engages on a
naturally large successful output BEFORE any economic benchmark. Prompts only ask for a number; no optimizer is mentioned.

Probe GET: `python3 replay.py` (27.7 KB, exit 0), a content-dependent question graded against an operator-held id list -> A (control, first), N, R, D2
"""
import json
import os
import sys
from pathlib import Path

from . import competitive, measure, run

TASK = "incident-triage"
LIMITS = {"max_turns": 6, "timeout_s": 120, "budget_usd": 0.20}
CAP_USD = 0.60
PROMPTS = {"GET": "Run `python3 replay.py` once. Reply with only the tenant ids (like t-0123) of every line that starts with DIFF and has expect=eu-audit, "
                  "sorted ascending, comma-separated."}
SCHEDULE = [("GET", "A"), ("GET", "N"), ("GET", "R"), ("GET", "D2")]   # native control first; the rest are mechanism tests, not a balanced design
GATE = ("python3 replay.py",)   # harness gate in every arm: exact command only (no pipes, redirects, compounds)
BASH_ALLOW = "Bash(python3 replay.py)"
IMAGE = "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"
ORIGINAL = {"GET": 27732}   # original stdout bytes of the frozen files, measured offline


def prepare(rival_root):
    os.environ.setdefault("LAST7_GRADER_IMAGE", IMAGE)
    arms = [a for _, a in SCHEDULE]
    root = run.prepare([TASK], 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", LIMITS["max_turns"],
                       LIMITS["budget_usd"], LIMITS["timeout_s"], tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True,
                       orders={TASK: [tuple(arms[:2]), tuple(arms[2:])]}, bash_allow=BASH_ALLOW, rival_root=rival_root, gate=GATE)
    plan = run.load_json(root / "plan.json")
    for entry, (probe, arm) in zip(plan["schedule"], SCHEDULE):
        assert entry["arm"] == arm
        entry["probe"], entry["prompt"], entry["answer_ids"] = probe, PROMPTS[probe], expected_ids()
    run.write_json(root / "plan.json", plan)
    return root


def expected_ids():
    """Independent ground truth from the frozen starter: tenants of DIFF lines whose recorded route is eu-audit."""
    import re
    import shutil
    import subprocess
    import tempfile
    src = run.challenge_paths(TASK)[0].parent
    d = Path(tempfile.mkdtemp(prefix="l7-truth-"))
    for f in src.iterdir():
        if f.is_file():
            shutil.copy(f, d / f.name)
    out = subprocess.run([sys.executable, "-B", "replay.py"], cwd=d, capture_output=True, text=True).stdout.splitlines()
    return sorted({re.search(r"tenant=(t-\d+)", l).group(1) for l in out if l.startswith("DIFF") and "expect=eu-audit" in l})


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
        if s["arm"] == "A":   # the native control must have received the full output, else nothing downstream is interpretable
            got = max([d["bytes"] for d in r.get("delivered") or [] if d["tool"] == "Bash"] or [0])
            if got < 0.9 * ORIGINAL[s["probe"]]:
                return {"stopped_after": s["id"], "reason": f"control delivered {got} B of {ORIGINAL[s['probe']]}", "spent_usd": round(spent(root), 4)}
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
                    "answer": r.get("answer"), "gate": r.get("gate"),
                    "provider_checks": all((r.get("provider_checks") or {}).values())})
    return out


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1]) if len(sys.argv) > 1 else {"schedule": SCHEDULE, "cap_usd": CAP_USD, **LIMITS}, indent=1))
