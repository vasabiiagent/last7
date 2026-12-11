"""Mission 14.3.5.2: bounded six-arm live comparison on ONE frozen workload (diff-review). Harness only; no product code.

  python3 -m benchmarks.arena14352 preflight RIVAL_ROOT ARCHIVE_DIR OUT.json   # offline, calls no model
  python3 -m benchmarks.arena14352 run RIVAL_ROOT ARCHIVE_DIR OUT.json         # 12 sessions (needs approval); stops on invalid evidence, reset, cap

Arms: A native, N native-optimized (host bashOutputMaxChars=8000), D1 RTK 1.3.0, D2 Context Mode 2.2.12, Gp LAST7 pre-APEX (runtime built from b01a3fc),
Gx LAST7 APEX (runtime built from the evaluated commit). Gp/Gx are the same arm `G` (reducer + gateway) with different read-only runtimes.
Per session: $0.30 cap (host --max-budget-usd), aggregate $3.60. Provider tokens/cost are reported; quota readings are observational only.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from . import arena1412 as ar, gateway_runtime, measure, rivals, run

TASK, CMD = ar.TASK, ar.CMD
RT = {"Gx": "/private/tmp/l7-runtime/apex", "Gp": "/private/tmp/l7-runtime/pre"}
PRE_COMMIT = "b01a3fcf52ede3c8c5d5d4f5e15fc44c7ef824de"
CAP = 3.60
# Frozen before any session: palindromic counterbalance over 4 groups (each arm twice, mirrored positions); one G-letter per group.
GROUPS = [("N", "D1", "Gx"), ("D2", "A", "Gp"), ("Gp", "A", "D2"), ("Gx", "D1", "N")]


def letter(label):
    return "G" if label.startswith("G") else label


def prepare(rival_root):
    os.environ.setdefault("LAST7_GRADER_IMAGE", ar.IMAGE)
    root = run.prepare([TASK], 2, "A", __import__("benchmarks.competitive", fromlist=["x"]).LIMITS["model"], __import__("benchmarks.competitive", fromlist=["x"]).LIMITS["effort"],
                       "2.1.311", ar.LIMITS["max_turns"], ar.LIMITS["budget_usd"], ar.LIMITS["timeout_s"], tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True,
                       orders={TASK: [tuple(letter(x) for x in g) for g in GROUPS]}, bash_allow=f"Bash({CMD})", rival_root=rival_root, gate=(CMD,))
    plan = run.load_json(root / "plan.json")
    plan["rtk_allow"] = [f"Bash(rtk {CMD})"]
    plan["gateway_runtime"] = RT["Gx"]
    labels, rules = {}, {}
    from last7 import gateway
    for g, sd in zip([x for grp in GROUPS for x in grp], plan["schedule"]):
        labels[sd["id"]] = g
        if sd["arm"] == "G":
            proj = root / sd["id"] / "project"
            rt = proj / ".last7" / "runtime"
            rt.mkdir(parents=True, mode=0o700)
            (rt / "gateway.json").write_text(json.dumps({"runtime": RT[g]}))
            (rt / "gateway.json").chmod(0o600)
            rules[sd["id"]] = [f"Bash({gateway.launcher(proj)} {CMD})"]
    plan["labels"], plan["gateway_allow_by_session"] = labels, rules
    run.write_json(root / "plan.json", plan)
    return root


def runtimes_ok():
    ck = {"apex_matches_current_source": bool(gateway_runtime.verify(RT["Gx"])), "pre_manifest_commit": json.loads((Path(RT["Gp"]) / "MANIFEST.json").read_text())["source_commit"] == PRE_COMMIT}
    ck["apex_has_apex"] = (Path(RT["Gx"]) / "last7" / "apex.py").is_file()
    ck["pre_has_no_apex"] = not (Path(RT["Gp"]) / "last7" / "apex.py").exists()
    return ck


def preflight(rival_root, archive_dir):
    ck = {"competitors": rivals.verify_competitors(rival_root, archive_dir), "runtimes": runtimes_ok()}
    root = prepare(rival_root)
    plan = run.load_json(root / "plan.json")
    ids = {plan["labels"][s["id"]]: s["id"] for s in plan["schedule"]}
    proj = {a: root / i / "project" for a, i in ids.items()}
    cfg = {a: run.trial_settings({**plan, "_arm": letter(a), "gateway_runtime": RT.get(a, RT["Gx"])}, letter(a), root / f"{a}.jsonl", proj[a]) for a in proj}
    ck["order"] = [plan["labels"][s["id"]] for s in plan["schedule"]]
    ck["each_arm_twice"] = sorted(ck["order"]) == sorted(["N", "D1", "Gx", "D2", "A", "Gp"] * 2)
    ck["single_model_effort_limits"] = len({(plan["model"], plan["effort"], plan["max_turns"], plan["estimated_budget_usd_per_run"], plan["timeout_seconds"])}) == 1
    norm = lambda a, v: json.loads(json.dumps(v).replace(str(proj[a]), "P").replace(str(root / f"{a}.jsonl"), "LOG").replace(str(rivals.state(proj[a])), "STATE"))  # noqa: E731
    ref = norm("A", cfg["A"])
    diffs = {}
    for a in proj:
        c = norm(a, cfg[a])
        d = {"deny_extra": sorted(set(c["permissions"]["deny"]) - set(ref["permissions"]["deny"])), "deny_missing": sorted(set(ref["permissions"]["deny"]) - set(c["permissions"]["deny"])),
             "sandbox_keys_differ": sorted(k for k in set(c.get("sandbox", {})) | set(ref.get("sandbox", {})) if k != "filesystem" and c.get("sandbox", {}).get(k) != ref.get("sandbox", {}).get(k)),
             "other_keys": sorted(k for k in set(c) | set(ref) if k not in ("hooks", "env", "permissions", "sandbox") and c.get(k) != ref.get(k))}
        diffs[a] = d
    allowed_other = {"N": ["bashOutputMaxChars"]}
    ck["config_differences_vs_native"] = diffs
    ck["only_expected_differences"] = all(not d["sandbox_keys_differ"] and d["other_keys"] == allowed_other.get(a, []) and
                                         all(x.startswith(("Read(.last7", "Edit(.last7", "Edit(P/.last7", "Read(P/.last7")) or "rivals" in x or "STATE" in x or "l7-runtime" in x or x.startswith(("Read(", "Edit("))
                                             for x in d["deny_extra"] + d["deny_missing"]) for a, d in diffs.items())
    from . import mech_gate
    first = lambda c: "mech_gate.py" in c["hooks"]["PreToolUse"][0]["hooks"][0]["command"]  # noqa: E731
    ck["gate_first_in_every_hooked_arm"] = all(first(c) for c in cfg.values() if "hooks" in c and "PreToolUse" in c["hooks"]) and all(a in ("A", "N") or "hooks" in cfg[a] for a in cfg)
    ck["gate_exact_command"] = mech_gate.decide({"hook_event_name": "PreToolUse", "tool_input": {"command": CMD}}, (CMD,)) == ""
    ck["rival_arms_have_no_last7_hooks"] = all("timed_hook" not in json.dumps(cfg[a].get("hooks", {})) for a in ("D1", "D2"))
    ck["each_gateway_arm_protects_its_own_runtime"] = all(f"Edit({RT[a]}/**)" in cfg[a]["permissions"]["deny"] and RT[a] in json.dumps(cfg[a]["sandbox"]["filesystem"]["denyWrite"])
                                                           and all(RT[b] not in json.dumps(cfg[a]) for b in RT if b != a) for a in RT)
    ck["gateway_arms_use_distinct_runtimes"] = plan["gateway_allow_by_session"][ids["Gx"]] != plan["gateway_allow_by_session"][ids["Gp"]]
    # identical delivered view and exact recovery from both runtimes on the real diff (APEX does not touch this path: incremental value expected ~0 here)
    out = {}
    for lab in ("Gx", "Gp"):
        env = {**os.environ, "HOME": str(root), "PYTHONPATH": RT[lab]}
        g = subprocess.run([sys.executable, "-B", "-m", "last7", "guard", "exec", "--", *CMD.split()], cwd=proj[lab], capture_output=True, env=env)
        native = subprocess.run(CMD.split(), cwd=proj[lab], capture_output=True).stdout
        txt = g.stdout.decode()
        spill = txt.rsplit("Full output: ", 1)[-1].split("]")[0] if "Full output: " in txt else ""
        out[lab] = {"bytes": len(g.stdout), "rc": g.returncode, "engaged": "[LAST7 reduced" in txt, "exact_recovery": bool(spill) and Path(spill).read_bytes() == native,
                    "view_sha": hashlib.sha256(g.stdout.replace(str(proj[lab]).encode(), b"P")).hexdigest()}
    ck["gateway_views"] = out
    ck["both_runtimes_engage_with_exact_recovery"] = all(v["engaged"] and v["exact_recovery"] and v["rc"] == 0 for v in out.values())
    ck["pre_and_apex_view_identical_on_this_workload"] = out["Gx"]["view_sha"] == out["Gp"]["view_sha"]
    res = {}
    import shutil, tempfile
    fx = run.fixture_module(TASK)
    for label, findings in (("starter", []), ("reference", ar.SOLUTION_A)):
        d = Path(tempfile.mkdtemp(prefix="l7-dr-")); fx.build(d); (d / "review.py").write_text("FINDINGS = %r\n" % (findings,))
        res[label] = run.evaluate(d, TASK, "G", tools=(*measure.TOOLS, "Bash"), isolation=__import__("benchmarks.grading", fromlist=["x"]).backend())
        shutil.rmtree(d, ignore_errors=True)
    ck["grader_ok"] = res["starter"].get("status") == "failed" and res["reference"].get("status") == "passed"
    flat = [v for k, v in ck.items() if isinstance(v, bool)] + list(ck["competitors"].values()) + list(ck["runtimes"].values())
    ck["ALL_GATES_PASS"] = all(flat)
    return root, ck


def report(root, sid, label, r, trusted):
    rep = ar.session_report(root, sid, "G" if label.startswith("G") else "A", r, trusted)
    t = r.get("trace") or {}
    eng = {"gateway_marker": bool(t.get("gateway_marker")), "rtk_marker": bool(t.get("rtk_marker")), "last7_marker": bool(t.get("last7_marker")),
           "context_mode": r.get("rival"), "host_persisted": bool(t.get("host_persisted_marker")), "recovery_reads": (r.get("reduction") or {}).get("recovery_reads")}
    v = rep["validity"]
    base = v["complete_and_confirmed"] and v["diff_delivered"]
    if label.startswith("G"):
        ok = all(v.values())
    elif label in ("A", "N"):
        ok = base and not (eng["gateway_marker"] or eng["rtk_marker"] or eng["last7_marker"])
    else:
        ok = base and not (eng["gateway_marker"] or eng["last7_marker"])   # competitor engagement is RECORDED, not required
    rep.update({"label": label, "valid_evidence": bool(ok), "engagement": eng, "quota_observation": r.get("quota")})
    return rep


def execute(rival_root, archive_dir, out):
    root, ck = preflight(rival_root, archive_dir)
    if not ck["ALL_GATES_PASS"]:
        Path(out).write_text(json.dumps({"stopped": "preflight", "preflight": ck}, indent=1, default=str))
        return {"stopped": "preflight"}
    trusted = ar.trusted_native_sha()
    plan = run.load_json(root / "plan.json")
    reports, last_reset = [], None
    for sd in plan["schedule"]:
        if ar.cost_of(root) + ar.LIMITS["budget_usd"] > CAP + 1e-9:
            reports.append({"stopped_before": sd["id"], "reason": "cap"}); break
        if sd["id"] in plan["gateway_allow_by_session"]:
            plan["gateway_allow"] = plan["gateway_allow_by_session"][sd["id"]]
            plan["gateway_runtime"] = RT[plan["labels"][sd["id"]]]
            run.write_json(root / "plan.json", plan)
        r = run.run_trial(root, sd["id"])
        rep = report(root, sd["id"], plan["labels"][sd["id"]], r, trusted)
        reports.append(rep)
        reset = ((rep.get("quota_observation") or {}).get("sequence") or [{}])[-1]
        if not rep["valid_evidence"]:
            reports.append({"stopped_after": sd["id"], "reason": "invalid_evidence"}); break
        rs = json.dumps([w.get("resets_at") for w in (reset.get("windows") or {}).values()] if isinstance(reset, dict) and isinstance(reset.get("windows"), dict) else None)
        if last_reset is not None and rs != last_reset and rs != "null":
            reports.append({"stopped_after": sd["id"], "reason": "quota_window_reset_detected"}); break
        last_reset = rs if rs != "null" else last_reset
    ev = {"task": TASK, "frozen_groups": GROUPS, "preflight": ck, "trusted_native_sha256": trusted[0], "sessions": reports, "total_spend_usd": round(ar.cost_of(root), 4),
          "note": "n=2 per arm: descriptive only. Provider tokens and API-equivalent cost; quota readings observational; no quota inference from tokens."}
    Path(out).write_text(json.dumps(ev, indent=1, default=str).replace(str(Path.home()), "~"))
    return {"sessions": [(x.get("label"), x.get("valid_evidence"), x.get("accepted"), x.get("cost_usd")) for x in reports if "label" in x], "spent": ev["total_spend_usd"], "stopped": [x for x in reports if "reason" in x]}


if __name__ == "__main__":
    if sys.argv[1] == "preflight":
        _, c = preflight(sys.argv[2], sys.argv[3])
        Path(sys.argv[4]).write_text(json.dumps(c, indent=1, default=str).replace(str(Path.home()), "~"))
        print({k: v for k, v in c.items() if isinstance(v, bool)}, c["competitors"], c["runtimes"])
    elif sys.argv[1] == "run":
        print(json.dumps(execute(*sys.argv[2:5]), default=str))
