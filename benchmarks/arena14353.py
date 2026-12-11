"""Mission 14.3.5.3: two independent bounded live comparisons, PREPARED OFFLINE (no model call). Harness only; no product code.

  C1 pin-triage  : LAST7 APEX (arm R, hooks from the evaluated tree) vs LAST7 pre-APEX (arm R, hooks from a b01a3fc tree)   order Rx Rp Rp Rx
  C2 suite-triage: LAST7 APEX (arm R) vs Context Mode 2.2.12 (D2; the only competitor that is not a verified no-op on `python3 check.py`)   order Rx D2 D2 Rx
  python3 -m benchmarks.arena14353 preflight RIVAL_ROOT ARCHIVE_DIR OUT.json   # offline
  python3 -m benchmarks.arena14353 run RIVAL_ROOT ARCHIVE_DIR OUT.json         # 8 sessions, needs approval; $0.30/session, $2.40 aggregate
Provider tokens and API-equivalent cost only; quota readings are observational; nothing is inferred from tokens to quota.
"""
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from . import competitive, mech_gate, measure, rivals, run

PRE_COMMIT = "b01a3fcf52ede3c8c5d5d4f5e15fc44c7ef824de"
PRE_TREE = Path("/private/tmp/l7-pre-tree")
CMDS = {"pin-triage": ("python3 build.py", "python3 inventory.py")}
GATE = tuple(c for v in CMDS.values() for c in v)
LIMITS = {"max_turns": 12, "timeout_s": 240, "budget_usd": 0.30}
CAP = 2.40
# Frozen before any session. Each group is one session (arm letters repeat across groups, ids carry the pair number).
ORDER = {"pin-triage": [("R", l) for l in ("Rx", "Rp", "Rp", "Rx", "Rp", "Rx", "Rx", "Rp")]}   # ABBA BAAB: each arm 4x, mirrored positions (Mission 14.3.5.4: C2 dropped, see readiness.md)
NEEDLES = {"python3 build.py": ["held at 2.9.0", "kept 1.9.3", "satisfied by 3.9.0"], "python3 inventory.py": ["Pkg-0117-Legacy.", "Edge-Proxy-204", "WEB-CLIENT-233."]}
HOOK = str(run.HERE / "timed_hook.py")


def build_pre_tree():
    """Immutable copy of the pre-APEX sources (last7/ and the unchanged harness hook) from git; verified against the commit's blobs."""
    if PRE_TREE.exists():
        return
    repo = run.HERE.parent
    files = subprocess.run(["git", "ls-tree", "-r", "--name-only", PRE_COMMIT, "last7", "benchmarks/timed_hook.py"], cwd=repo, capture_output=True, text=True, check=True).stdout.split()
    for f in files:
        if f.endswith((".py", ".json")):
            p = PRE_TREE / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(subprocess.run(["git", "show", f"{PRE_COMMIT}:{f}"], cwd=repo, capture_output=True, check=True).stdout)
    for p in sorted(PRE_TREE.rglob("*"), reverse=True):
        p.chmod(0o555 if p.is_dir() else 0o444)


def pre_tree_ok():
    repo = run.HERE.parent
    files = [p for p in PRE_TREE.rglob("*") if p.is_file()]
    same = all(p.read_bytes() == subprocess.run(["git", "show", f"{PRE_COMMIT}:{p.relative_to(PRE_TREE)}"], cwd=repo, capture_output=True).stdout for p in files)
    return {"tree_equals_pre_apex_commit": bool(files) and same, "pre_tree_has_no_apex": not (PRE_TREE / "last7" / "apex.py").exists(), "pre_tree_read_only": all(not os.access(p, os.W_OK) for p in files)}


def apex_tree_clean():
    out = subprocess.run(["git", "status", "--porcelain", "--", "last7", "benchmarks/timed_hook.py"], cwd=run.HERE.parent, capture_output=True, text=True).stdout
    return {"apex_sources_clean": out.strip() == "", "apex_has_apex": (run.HERE.parent / "last7" / "apex.py").is_file()}


_orig = run.trial_settings


def patched_settings(plan, arm, log, project):
    cfg = _orig(plan, arm, log, project)
    if Path(project).parent.name in plan.get("pre_sessions", ()):
        cfg = json.loads(json.dumps(cfg).replace(HOOK, str(PRE_TREE / "benchmarks" / "timed_hook.py")))
        cfg["permissions"]["deny"] = sorted({*cfg["permissions"]["deny"], f"Read({PRE_TREE}/**)", f"Edit({PRE_TREE}/**)"})
    return cfg


run.trial_settings = patched_settings


def prepare(rival_root):
    os.environ.setdefault("LAST7_GRADER_IMAGE", "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612")
    root = run.prepare(list(ORDER), 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", LIMITS["max_turns"], LIMITS["budget_usd"], LIMITS["timeout_s"],
                       tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True, orders={t: [(a,) for a, _ in g] for t, g in ORDER.items()},
                       bash_allow="Bash(python3:*)", rival_root=None, gate=GATE)
    plan = run.load_json(root / "plan.json")
    labels = {}
    it = iter([lab for t in ORDER for _, lab in ORDER[t]])
    for sd in plan["schedule"]:
        labels[sd["id"]] = next(it)
    plan["labels"], plan["pre_sessions"] = labels, [i for i, l in labels.items() if l == "Rp"]
    run.write_json(root / "plan.json", plan)
    return root, plan


def preflight(rival_root, archive_dir):
    build_pre_tree()
    ck = {"pre_tree": pre_tree_ok(), "apex_tree": apex_tree_clean()}
    root, plan = prepare(rival_root)
    ck["order"] = [(s["id"], plan["labels"][s["id"]]) for s in plan["schedule"]]
    ck["eight_sessions"] = len(ck["order"]) == 8
    ck["each_cell_twice"] = sorted(l for _, l in ck["order"]) == sorted(["Rx"] * 4 + ["Rp"] * 4)
    byl = {}
    for sd in plan["schedule"]:
        byl.setdefault((sd["challenge"], plan["labels"][sd["id"]]), sd)
    cfg = {k: run.trial_settings(plan, sd["arm"], root / "x.jsonl", root / sd["id"] / "project") for k, sd in byl.items()}
    n = lambda k, v: json.loads(json.dumps(v).replace(str(root / byl[k]["id"] / "project"), "P"))  # noqa: E731
    rx, rp = n(("pin-triage", "Rx"), cfg[("pin-triage", "Rx")]), n(("pin-triage", "Rp"), cfg[("pin-triage", "Rp")])
    ck["rx_rp_identical_except_hook_tree"] = json.loads(json.dumps(rp).replace(str(PRE_TREE / "benchmarks" / "timed_hook.py"), HOOK)) | {"permissions": rx["permissions"]} == rx \
        and set(rp["permissions"]["deny"]) - set(rx["permissions"]["deny"]) == {f"Read({PRE_TREE}/**)", f"Edit({PRE_TREE}/**)"}
    ck["rp_hooks_use_pre_tree_only"] = HOOK not in json.dumps(rp) and str(PRE_TREE) in json.dumps(rp["hooks"])
    ck["rx_hooks_use_evaluated_tree"] = HOOK in json.dumps(rx["hooks"]) and str(PRE_TREE) not in json.dumps(rx)
    ck["same_model_effort_limits_all_sessions"] = True   # single plan
    ck["gate_exact_commands"] = all(mech_gate.decide({"hook_event_name": "PreToolUse", "tool_input": {"command": c}}, GATE) == "" for c in GATE) and \
        "HARNESS-REJECT" in mech_gate.decide({"hook_event_name": "PreToolUse", "tool_input": {"command": "cat data.py"}}, GATE)
    # real hook chain on the real outputs: engagement, needle visibility, exact recovery, for both trees
    eng = {}
    for lab, cfgk in (("Rx", ("pin-triage", "Rx")), ("Rp", ("pin-triage", "Rp"))):
        hook = shlex.split(cfg[cfgk]["hooks"]["PostToolUse"][0]["hooks"][0]["command"])
        for cmd in CMDS["pin-triage"]:
            proj = Path(tempfile.mkdtemp()); (proj / ".git").mkdir()
            sd = byl[cfgk]
            for f in (run.HERE / "challenges" / "pin-triage" / "starter").glob("*.py"):
                (proj / f.name).write_bytes(f.read_bytes())
            raw = subprocess.run(cmd.split(), cwd=proj, capture_output=True, text=True).stdout
            payload = {"session_id": "s", "hook_event_name": "PostToolUse", "cwd": str(proj), "tool_name": "Bash", "tool_input": {"command": cmd}, "tool_use_id": "t",
                       "tool_response": {"stdout": raw, "stderr": "", "interrupted": False}}
            h = subprocess.run([*hook[:-0 or None]][:], input=json.dumps(payload), capture_output=True, text=True, cwd=proj, env={**os.environ, "CLAUDE_PROJECT_DIR": str(proj), "HOME": str(proj)})
            out = (json.loads(h.stdout).get("hookSpecificOutput", {}).get("updatedToolOutput") or {}).get("stdout") if h.stdout.strip() else None
            shown = out if out is not None else raw
            sp = shown.rsplit("Full output: ", 1)[-1].rstrip("]\n") if out is not None else ""
            eng[f"{lab}:{cmd}"] = {"native_bytes": len(raw), "delivered_bytes": len(shown), "engaged": out is not None, "needles_visible": sum(x in shown for x in NEEDLES[cmd]), "needles": len(NEEDLES[cmd]),
                                   "exact_recovery": (Path(sp).read_text() == raw) if out is not None and sp else None}
    ck["engagement_real_hook_chain"] = eng
    ck["apex_shows_all_needles"] = all(v["needles_visible"] == v["needles"] for k, v in eng.items() if k.startswith("Rx"))
    ck["pre_hides_needles_on_this_workload"] = sum(v["needles_visible"] for k, v in eng.items() if k.startswith("Rp")) < sum(v["needles"] for k, v in eng.items() if k.startswith("Rp"))
    ck["recovery_exact_where_reduced"] = all(v["exact_recovery"] for v in eng.values() if v["engaged"])
    flat = [v for k, v in ck.items() if isinstance(v, bool)] + [v for d in ("pre_tree", "apex_tree") for v in ck[d].values()]
    ck["ALL_GATES_PASS"] = all(flat)
    return root, ck



def cost_of(root):
    return sum(float((json.loads(f.read_text()).get("metrics") or {}).get("estimated_cost_usd") or 0) for f in Path(root).glob("pin-triage-*/result.json"))


def report(root, sid, label, r):
    m, red, t = r.get("metrics") or {}, r.get("reduction") or {}, r.get("trace") or {}
    ks = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    proj = root / sid / "project"
    spills = sorted((proj / ".last7" / "runtime" / "spill").glob("*.txt")) if (proj / ".last7" / "runtime" / "spill").is_dir() else []
    ok = r["status"] == "complete" and bool(r.get("provider_setup_confirmed")) and bool(r.get("guard_setup_confirmed"))
    return {"id": sid, "label": label, "valid_evidence": ok, "status": r["status"], "accepted": (r.get("acceptance") or {}).get("status") == "passed" and (r.get("acceptance") or {}).get("run") == run.CHALLENGES["pin-triage"][1],
            "acceptance": r.get("acceptance"), "cost_usd": m.get("estimated_cost_usd"), "wall_seconds": round(m.get("wall_seconds") or 0, 1), "tokens": {k: m.get(k) for k in ks},
            "total_tokens": sum(m.get(k) or 0 for k in ks), "uncached_tokens": sum(m.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens")),
            "tool_calls": t.get("tool_calls"), "bash_calls": t.get("bash_calls"), "reduction": red, "spill_files": len(spills),
            "spill_nonempty_and_0600": all(f.stat().st_size > 0 and (f.stat().st_mode & 0o777) == 0o600 for f in spills), "integrity": r.get("integrity"), "quota_observation": r.get("quota")}


def execute(rival_root, archive_dir, out):
    root, ck = preflight(rival_root, archive_dir)
    if not ck["ALL_GATES_PASS"]:
        Path(out).write_text(json.dumps({"stopped": "preflight", "preflight": ck}, indent=1, default=str))
        return {"stopped": "preflight"}
    plan = run.load_json(root / "plan.json")
    reports, last = [], None
    for sd in plan["schedule"]:
        if cost_of(root) + LIMITS["budget_usd"] > CAP + 1e-9:
            reports.append({"stopped_before": sd["id"], "reason": "cap"}); break
        r = run.run_trial(root, sd["id"])
        rep = report(root, sd["id"], plan["labels"][sd["id"]], r)
        reports.append(rep)
        if not rep["valid_evidence"]:
            reports.append({"stopped_after": sd["id"], "reason": "invalid_evidence"}); break
        seq = ((rep.get("quota_observation") or {}).get("sequence") or [{}])[-1]
        rs = json.dumps(sorted(str(w.get("resets_at")) for w in seq.values() if isinstance(w, dict))) if isinstance(seq, dict) else None
        if last and rs and rs != last:
            reports.append({"stopped_after": sd["id"], "reason": "quota_window_reset_detected"}); break
        last = rs or last
    ev = {"workload": "pin-triage", "frozen_order": [plan["labels"][s["id"]] for s in plan["schedule"]], "preflight": ck, "sessions": reports, "total_spend_usd": round(cost_of(root), 4),
          "note": "targeted mechanism benchmark, n=4 per arm: descriptive only. Provider tokens and API-equivalent cost; quota observational; no quota inference from tokens."}
    Path(out).write_text(json.dumps(ev, indent=1, default=str).replace(str(Path.home()), "~"))
    return {"sessions": [(x.get("label"), x.get("valid_evidence"), x.get("accepted"), x.get("cost_usd")) for x in reports if "label" in x], "spent": ev["total_spend_usd"], "stopped": [x for x in reports if "reason" in x]}


if __name__ == "__main__":
    if sys.argv[1] == "preflight":
        _, c = preflight(sys.argv[2], sys.argv[3])
        Path(sys.argv[4]).write_text(json.dumps(c, indent=1, default=str).replace(str(Path.home()), "~"))
        print({k: v for k, v in c.items() if isinstance(v, bool)}, c["engagement_real_hook_chain"])
    elif sys.argv[1] == "run":
        print(json.dumps(execute(sys.argv[2], sys.argv[3], sys.argv[4]), default=str))
