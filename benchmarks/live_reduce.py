"""Mission 12.1.4: offline preparation of the live reducer proof (canary + three-arm screening). Never calls a provider.

Arms: A native default | N native bashOutputMaxChars=8000 | R LAST7 reducer (PostToolUse updatedToolOutput).
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import competitive, measure, run

TASK = "audit-triage"
LIMITS = {"max_turns": 12, "timeout_s": 240, "budget_usd_per_run": 0.40}
CANARY = {TASK: [("R",)]}
SCREENING = {TASK: [("A", "N", "R"), ("R", "N", "A")]}   # two cyclic rows: every arm in positions 1 and 3 once, 2 for N
IMAGE = "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"


def _plan(orders):
    os.environ.setdefault("LAST7_GRADER_IMAGE", IMAGE)
    return run.prepare(list(orders), 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311",
                       LIMITS["max_turns"], LIMITS["budget_usd_per_run"], LIMITS["timeout_s"],
                       tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True, orders=orders,
                       bash_allow="Bash(python3 audit.py),Bash(python3 -m unittest:*)")


def prepare(out):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    plans, ev = {}, {}
    for name, orders in (("canary", CANARY), ("screening", SCREENING)):
        root = _plan(orders)
        plan = run.load_json(root / "plan.json")
        cfg = {a: run.trial_settings(plan, a, root / f"{a}.jsonl", root / next(s["id"] for s in plan["schedule"] if s["arm"] == a) / "project")
               for a in {s["arm"] for s in plan["schedule"]}}
        plans[name] = (root, plan, cfg)
    root, plan, cfg = plans["screening"]
    sched = plan["schedule"]
    strip = lambda c, *drop: {k: v for k, v in c.items() if k not in drop}  # noqa: E731
    pj = lambda c: json.dumps(c, sort_keys=True)  # noqa: E731
    base = {a: json.loads(pj(c)) for a, c in cfg.items()}
    for a in base:  # per-project sandbox paths differ only by workspace name; compare shape
        base[a]["sandbox"]["filesystem"]["allowWrite"] = ["W"]
        base[a]["sandbox"]["filesystem"]["denyWrite"] = []
        base[a]["sandbox"]["filesystem"]["denyRead"] = [d for d in base[a]["sandbox"]["filesystem"]["denyRead"] if "/project/" not in d]
        base[a]["permissions"]["deny"] = sorted(d for d in base[a]["permissions"]["deny"] if "/project" not in d)
    checks = {
        "arms_A_N_R": {s["arm"] for s in sched} == {"A", "N", "R"},
        "each_arm_once_per_row": all(sorted(g) == ["A", "N", "R"] for g in SCREENING[TASK]),
        "positions_balanced": [g.index("A") for g in SCREENING[TASK]] == [0, 2] and [g.index("R") for g in SCREENING[TASK]] == [2, 0],
        "starters_identical": len({run.digest(root / s["id"] / "project" / "ledger.py") for s in sched}) == 1,
        "acceptance_outside_workspaces": not any(p.name == "acceptance.py" for p in root.rglob("acceptance.py")),
        "sandbox_on_and_identical": plan["sandbox"] is True and len({pj(base[a]["sandbox"]) for a in base}) == 1,
        "A_has_no_hooks_no_limit": "hooks" not in cfg["A"] and "bashOutputMaxChars" not in cfg["A"],
        "N_only_adds_output_limit_8000": cfg["N"].get("bashOutputMaxChars") == 8000 and "hooks" not in cfg["N"]
            and pj(strip(base["N"], "bashOutputMaxChars")) == pj(base["A"]),
        "R_reducer_hook_no_limit": "bashOutputMaxChars" not in cfg["R"] and "--reduce" in pj(cfg["R"]["hooks"]["PostToolUse"]),
        "R_only_permission_difference_is_spill_readable": base["A"]["permissions"]["deny"] != base["R"]["permissions"]["deny"]
            and "Read(.last7)" not in base["R"]["permissions"]["deny"] and "Read(.last7/runtime/events/**)" in base["R"]["permissions"]["deny"],
        "os_sandbox_hides_last7_state_not_spill": all(
            any(d.endswith(f"/project/.last7/runtime/{n}") for d in c["sandbox"]["filesystem"]["denyRead"]) for n in ("events", "state", "salt")
            for c in cfg.values()) and not any("spill" in d for c in cfg.values() for d in c["sandbox"]["filesystem"]["denyRead"]),
        "canary_is_single_R_session": [s["arm"] for s in plans["canary"][1]["schedule"]] == ["R"],
    }
    # end-to-end offline integration through the real wrapper with the frozen workload's own verbose output
    proj = Path(tempfile.mkdtemp(prefix="l7-e2e-"))
    src = run.challenge_paths(TASK)[0].parent
    for f in src.iterdir():
        (proj / f.name).write_bytes(f.read_bytes())
    (proj / ".git").mkdir()
    text = subprocess.run([sys.executable, "-B", "audit.py"], cwd=proj, capture_output=True, text=True).stdout
    payload = json.dumps({"session_id": "e2e", "hook_event_name": "PostToolUse", "cwd": str(proj), "tool_name": "Bash",
                          "tool_input": {"command": "python3 audit.py"}, "tool_use_id": "t1",
                          "tool_response": {"stdout": text, "stderr": "", "interrupted": False, "isImage": False}})
    log = proj / "hook.jsonl"
    w = subprocess.run([sys.executable, "-I", "-B", str(run.HERE / "timed_hook.py"), str(log), "--reduce"], input=payload.encode(),
                       cwd=proj, capture_output=True, timeout=20)
    o = json.loads(w.stdout)["hookSpecificOutput"]
    new = o["updatedToolOutput"]["stdout"]
    ref = Path(new.rsplit("Full output: ", 1)[1].rstrip("]"))
    checks["e2e_wrapper_emits_updatedToolOutput_same_schema"] = o["hookEventName"] == "PostToolUse" and set(o["updatedToolOutput"]) == {"stdout", "stderr", "interrupted", "isImage"}
    checks["e2e_warnings_and_summary_visible_after_reduction"] = new.count("WARN ") == text.count("WARN ") == 7 and "audit complete: 170 accounts, 7 warnings" in new
    checks["e2e_exact_recovery"] = ref.read_text() == text
    rows = [json.loads(l) for l in log.read_text().splitlines()]
    import hashlib
    checks["e2e_wrapper_logs_original_hash_equal_to_spill"] = any(
        r.get("orig", {}).get("sha256") == hashlib.sha256(ref.read_bytes()).hexdigest() and r["orig"]["bytes"] == len(text.encode())
        and r["orig"]["lines"] == text.count("\n") and "reduced_bytes" in r["orig"] for r in rows)
    ev_stream = [{"message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": [{"type": "text", "text": new}]}]}}]
    integ = measure.reduction_integrity(ev_stream, log, proj)
    checks["e2e_integrity_verifier"] = (integ["results"] and integ["results"][0]["recovered_identical"]
                                        and integ["results"][0]["model_facing_contains_expected_view"]
                                        and integ["results"][0]["warn_model_facing"] == integ["results"][0]["warn_original"] == 7
                                        and integ["unmatched_stream_results"] == 0)
    checks["e2e_reduction_pct"] = round(100 * (1 - len(new) / len(text)), 1)
    ev = {"schema": 1, "mission": "12.1.4", "kind": "offline preparation (no AI session)", "live_sessions_run": 0,
          "workload": TASK, "workload_stdout_bytes": len(text), "limits": LIMITS, "checks": checks,
          "canary_root": str(plans["canary"][0]), "screening_root": str(root),
          "canary_pass_criteria": ["acceptance passed", "provider checks all true", "reduced_results >= 1",
                                   "spill file byte-exact (checked offline from the kept workspace)", "no hook errors"],
          "worst_case_usd": {"canary": LIMITS["budget_usd_per_run"], "screening": round(6 * LIMITS["budget_usd_per_run"], 2)}}
    run.write_json(out / "mission-12-1-4-offline.json", ev)
    return ev


def report(root):
    """Per arm: acceptance, provider tokens, cost, tool calls, time, reducer counts; paired reductions vs A (valid only if both accepted)."""
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    rows = {}
    for s in plan["schedule"]:
        f = root / s["id"] / "result.json"
        if f.exists():
            r = run.load_json(f)
            m, red = r.get("metrics") or {}, r.get("reduction") or {}
            k = lambda n: m.get(n) or 0  # noqa: E731
            rows.setdefault((s["pair"]), {})[s["arm"]] = {
                "accepted": (r.get("acceptance") or {}).get("status") == "passed",
                "total": k("input_tokens") + k("output_tokens") + k("cache_read_input_tokens") + k("cache_creation_input_tokens"),
                "uncached": k("input_tokens") + k("output_tokens") + k("cache_creation_input_tokens"),
                "cost_usd": m.get("estimated_cost_usd"), "tool_calls": m.get("tool_calls"), "wall_s": m.get("wall_seconds"), **red}
    pairs = []
    for g, arms in sorted(rows.items()):
        a = arms.get("A")
        for x in ("N", "R"):
            if a and x in arms:
                v = a["accepted"] and arms[x]["accepted"] and a["total"] > 0
                pairs.append({"group": g, "arm": x, "valid": v,
                              **{n: round(100 * (a[n] - arms[x][n]) / a[n], 1) if v else None for n in ("total", "uncached")}})
    return {"groups": rows, "paired_reduction_vs_A_pct": pairs,
            "note": "provider-reported tokens only; two groups = preliminary; quota unmeasurable; reducer counts are counts, not savings"}
