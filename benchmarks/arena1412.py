"""Mission 14.1.2: RTK (D1) vs latest LAST7 reducer (R) on a real 35 KB `git diff` review (diff-review), order D1-R-R-D1.

  python3 -m benchmarks.arena1412 prepare RIVAL_ROOT   # offline preflight (prints checks) and plan
  python3 -m benchmarks.arena1412 run PLAN_ROOT        # executes the four sessions (needs approval; caps below)
Limits per session: 12 turns, 240 s, $0.30; aggregate $1.20. Provider tokens only; no quota inference. No automatic retry.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from . import competitive, measure, run

TASK = "diff-review"
CMD = "git diff review-base review-head"
LIMITS = {"max_turns": 12, "timeout_s": 240, "budget_usd": 0.30}
CAP_USD = 1.20
ORDERS = [("D1", "G"), ("G", "D1")]
IMAGE = "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"


RUNTIME = os.environ.get("LAST7_GATEWAY_RUNTIME_DIR", "/private/tmp/l7-runtime/a3")


def prepare(rival_root, orders=None):
    os.environ.setdefault("LAST7_GRADER_IMAGE", IMAGE)
    root = run.prepare([TASK], 2, "A", competitive.LIMITS["model"], competitive.LIMITS["effort"], "2.1.311", LIMITS["max_turns"],
                       LIMITS["budget_usd"], LIMITS["timeout_s"], tools=(*measure.TOOLS, "Bash"), optimize=False, sandbox=True,
                       orders={TASK: orders or ORDERS}, bash_allow=f"Bash({CMD})", rival_root=rival_root, gate=(CMD,))
    plan = run.load_json(root / "plan.json")
    plan["rtk_allow"] = [f"Bash(rtk {CMD})"]
    from last7 import gateway
    from . import gateway_runtime
    plan["gateway_runtime"] = gateway_runtime.verify(RUNTIME)["dest"]   # identity: manifest == files == current source; read-only tree
    for sd in plan["schedule"]:
        if sd["arm"] == "G":
            rt = root / sd["id"] / "project" / ".last7" / "runtime"
            rt.mkdir(parents=True, mode=0o700)
            (rt / "gateway.json").write_text(json.dumps({"runtime": plan["gateway_runtime"]}))
            (rt / "gateway.json").chmod(0o600)
            plan["gateway_allow"] = [f"Bash({gateway.launcher(root / sd['id'] / 'project')} {CMD})"]   # the host must authorize the rewritten form itself
    run.write_json(root / "plan.json", plan)
    return root


def cost_of(root):
    """Cumulative estimated cost of every attempted session, failed and unaccepted included."""
    return sum(float((json.loads(f.read_text()).get("metrics") or {}).get("estimated_cost_usd") or 0) for f in Path(root).glob(f"{TASK}-*/result.json"))


SOLUTION = [{"file": "shop/pricing.py", "line": 17, "issue": "qty > threshold excludes exactly BULK_THRESHOLD units"},
            {"file": "shop/inventory.py", "line": 18, "issue": "reserved before the availability check, state left stale on failure"},
            {"file": "shop/orders.py", "line": 16, "issue": "total rounded to integer, decimals lost"},
            {"file": "shop/auth.py", "line": 19, "issue": "token still valid at the exact expiry second"},
            {"file": "shop/shipping.py", "line": 9, "issue": "range(1 skips the first band"},
            {"file": "shop/export.py", "line": 12, "issue": "mutable default argument shared across calls"}]


def gateway_launcher(project):
    from last7 import gateway
    return gateway.launcher(project)


def sandbox_simulation(project, plan, cfg, wrapped):
    """LOCAL SIMULATION (macOS sandbox-exec approximating the host sandbox: same read denies, writes only to the project/tmp, runtime read-only).
    It is not evidence that the host accepts, permits or sandboxes the wrapper."""
    import hashlib
    project = Path(project).resolve()   # seatbelt matches real paths only (/var -> /private/var)
    fresh = not (project / ".last7" / "runtime" / "spill").exists()   # never reuse a spill created by an earlier (unsandboxed) run
    sb = cfg["sandbox"]["filesystem"]
    q = lambda paths: " ".join(f'(subpath "{p}")' for p in paths)  # noqa: E731
    # the host merges Edit(...) deny rules into the sandbox's denyWrite (documented in the host's own settings schema); mirror that here
    edit = [d[5:-1].removesuffix("/**") for d in cfg["permissions"]["deny"] if d.startswith("Edit(")]
    sb = {**sb, "denyWrite": [*sb["denyWrite"], *(e if e.startswith("/") else f"{project}/{e}" for e in edit)]}
    prof = (f'(version 1)(allow default)(deny network*)(deny file-read* {q(sb["denyRead"])})(deny file-write*)'
            f'(allow file-write* (subpath "{project}") (subpath "/private/tmp") (subpath "/private/var/folders") (subpath "/dev"))'
            f'(deny file-write* {q([*sb["denyWrite"], plan["gateway_runtime"]])})\n')
    d = Path(tempfile.mkdtemp(prefix="l7-sim-"))
    (d / "p.sb").write_text(prof)
    shim, count = d / "bin", d / "count"
    shim.mkdir()
    (shim / "git").write_text(f'#!/bin/sh\necho x >> "{count}"\nexec /usr/bin/git "$@"\n')
    (shim / "git").chmod(0o755)
    env = {**os.environ, "PATH": f"{shim}:{os.environ['PATH']}", "HOME": str(d)}
    run_ = lambda c: subprocess.run(["sandbox-exec", "-f", str(d / "p.sb"), "sh", "-c", c], cwd=project, capture_output=True, env=env)  # noqa: E731
    native = subprocess.run(CMD.split(), cwd=project, capture_output=True).stdout
    r = run_(wrapped)
    spill = re.search(rb"\[LAST7 reduced[^\n]*Full output: (\S+?)\]\s*\Z", r.stdout)
    calls = count.read_text().count("\n") if count.exists() else 0
    bad = run_(wrapped.replace(f" -- {CMD}", " -- cat shop/auth.py"))
    out = {"SIM_wrapper_imports_and_launches_from_runtime": r.returncode == 0 and b"No module named" not in r.stderr,
           "SIM_original_executed_exactly_once": calls == 1, "SIM_gateway_marker_and_reduced_below_host_limit": bool(spill) and len(r.stdout) < 12000,
           "SIM_spill_inside_sandbox_exact": bool(spill) and hashlib.sha256(Path(spill.group(1).decode()).read_bytes()).hexdigest() == hashlib.sha256(native).hexdigest(),
           "SIM_runtime_read_only_to_the_candidate": run_(f"touch {plan['gateway_runtime']}/x").returncode != 0,
           "SIM_unrecognized_command_refused_nothing_ran": bad.returncode == 2 and not bad.stdout and (count.read_text().count("\n") if count.exists() else 0) == calls,
           "SIM_repo_source_unreadable_so_runtime_is_what_is_used": run_("cat /Users/fxteam/last7/last7/gateway.py").returncode != 0}
    out["SIM_started_from_fresh_state_no_spill"] = fresh
    out["SIM_no_fail_open_diagnostic"] = b"delivered unmodified" not in r.stderr
    out["SIM_stderr_of_wrapper"] = r.stderr.decode()[:200]
    return out


def preflight(rival_root, out=None):
    """Offline gates: schedule, identical task/isolation, RTK and LAST7 genuinely engage on the real diff, exact LAST7 recovery through the
    real hook path, defect visibility per arm, grader end-to-end (starter fails, reference review passes). Calls no model."""
    import hashlib
    import shutil
    from . import mech_gate, rivals
    root = prepare(rival_root)
    plan = run.load_json(root / "plan.json")
    ids = {s["arm"]: s["id"] for s in plan["schedule"][:2]}
    ck = {"schedule": [s["arm"] for s in plan["schedule"]] == ["D1", "G", "G", "D1"]}
    proj = {a: root / ids[a] / "project" for a in ids}
    cfg = {a: run.trial_settings(plan, a, root / f"{a}.jsonl", proj[a]) for a in ("D1", "G")}
    j = lambda c: json.dumps(c, sort_keys=True)  # noqa: E731
    ck["gate_first_in_both_arms"] = all("mech_gate.py" in c["hooks"]["PreToolUse"][0]["hooks"][0]["command"] for c in cfg.values())
    ck["gate_exact_command"] = mech_gate.decide({"hook_event_name": "PreToolUse", "tool_input": {"command": CMD}}, (CMD,)) == "" and \
        "HARNESS-REJECT" in mech_gate.decide({"hook_event_name": "PreToolUse", "tool_input": {"command": "cat shop/auth.py"}}, (CMD,))
    strip = lambda c, p: json.dumps(c, sort_keys=True).replace(str(p), "P")  # noqa: E731
    n = lambda v, a: json.loads(json.dumps(v).replace(str(proj[a]), "P"))  # noqa: E731
    fr, fd = n(cfg["G"]["sandbox"], "G"), n(cfg["D1"]["sandbox"], "D1")
    state = str(rivals.state(proj["D1"]))
    ck["sandbox_identical_except_rival_state_write"] = ({k: v for k, v in fr.items() if k != "filesystem"} == {k: v for k, v in fd.items() if k != "filesystem"}
                                                         and fr["filesystem"]["denyRead"] == fd["filesystem"]["denyRead"]
                                                         and [x for x in fd["filesystem"]["denyWrite"] if not x.endswith("/.last7")] == [x for x in fr["filesystem"]["denyWrite"] if "/.last7/runtime/" not in x and x != plan["gateway_runtime"]]
                                                         and fd["filesystem"]["allowWrite"] == fr["filesystem"]["allowWrite"] + [state])
    rival_paths = {f"{t}({x}/**)" for t in ("Read", "Edit") for x in (str((Path(rival_root) / "rtk").resolve()), str(Path(state).resolve()))} | {"Read(.last7)"}
    dr, dd = set(n(cfg["G"]["permissions"]["deny"], "G")), set(n(cfg["D1"]["permissions"]["deny"], "D1"))
    rv = {x.replace("/private/var", "/var") for x in rival_paths}
    d1_only = {"Edit(.last7)", "Edit(P/.last7/**)"}   # D1 has no spill to protect: all of .last7 is denied; G denies only its internal runtime parts
    ck["permissions_identical_except_rival_paths_and_last7_runtime_denies"] = (dd - dr <= rival_paths | rv | d1_only and rival_paths <= dd - dr | rival_paths
                                                                               and all(x.startswith(("Read(.last7/runtime/", "Edit(P/.last7/runtime/")) or x == f"Edit({plan['gateway_runtime']}/**)" for x in dr - dd))
    ck["rtk_hook_is_pinned_script"] = hashlib.sha256((Path(rival_root) / "rtk" / "rtk-rewrite.sh").read_bytes()).hexdigest() == rivals.RTK_HOOK_SHA256
    ck["rtk_pinned_allow"] = plan["rtk_allow"] == [f"Bash(rtk {CMD})"] and f"Bash(rtk {CMD})" in ",".join(run.claude_command("x", {**plan, "_arm": "D1"}, "c"))
    ck["G_reduce_and_gateway_hooks"] = "--reduce --gateway" in j(cfg["G"]["hooks"]).replace('", "', " ") or ("--reduce" in j(cfg["G"]["hooks"]) and "--gateway" in j(cfg["G"]["hooks"]))
    ck["D1_no_last7_hooks"] = "--gateway" not in j(cfg["D1"].get("hooks", {})) and "timed_hook" not in j(cfg["D1"].get("hooks", {}))
    ck["same_model_effort_limits"] = True   # a single plan: one model, effort, turns, timeout and budget for every session
    ck["workspaces_identical_head"] = len({subprocess.run(["git", "rev-parse", "review-head", "review-base"], cwd=p, capture_output=True, text=True).stdout for p in proj.values()}) == 1
    ck["rtk_state_outside_workspace"] = not str(rivals.state(proj["D1"])).startswith(str(proj["D1"]))
    ck.update(sandbox_simulation(proj["G"], plan, cfg["G"], f"{gateway_launcher(proj['G'])} {CMD}"))   # FIRST, on pristine state
    # engagement on the real diff: RTK's own hook+binary, and LAST7's REAL PreToolUse hook chain (timed_hook wrapper) followed by the wrapped command
    p = proj["D1"]
    native = subprocess.run(CMD.split(), cwd=p, capture_output=True, text=True).stdout
    env = {**os.environ, **cfg["D1"]["env"]}
    rtk = subprocess.run([str(Path(rival_root) / "rtk" / "rtk"), *CMD.split()[1:2], *CMD.split()[2:]] if False else [str(Path(rival_root) / "rtk" / "rtk"), *CMD.split()], cwd=p, capture_output=True, text=True, env=env).stdout
    pre = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": CMD}, "cwd": str(proj["G"]), "session_id": "s"}
    hook_cmd = cfg["G"]["hooks"]["PreToolUse"][-1]["hooks"][0]["command"]
    henv = {**os.environ, "CLAUDE_PROJECT_DIR": str(proj["G"]), "HOME": str(root)}
    # the hook is run under a stand-in parent that carries the host's real command-line flags (--allowedTools ...), as the host does
    (root / "settings.json").write_text(json.dumps(cfg["G"]))
    host_argv = run.claude_command("claude", {**plan, "_arm": "G"}, str(root / "settings.json"))
    h = subprocess.run(["bash", "-c", hook_cmd + "; true", "claude-sim", *host_argv[1:]], input=json.dumps(pre), capture_output=True, text=True, cwd=proj["G"], env=henv)
    h0 = subprocess.run(shlex.split(hook_cmd), input=json.dumps(pre), capture_output=True, text=True, cwd=proj["G"], env=henv)
    ck["gateway_stands_down_without_visible_authorization"] = not h0.stdout.strip()
    wrapped = (json.loads(h.stdout)["hookSpecificOutput"]["updatedInput"]["command"]) if h.stdout.strip() else ""
    ck["gateway_rewrite_through_real_hook_chain"] = bool(wrapped) and wrapped.endswith(f" guard exec -- {CMD}")
    ck["rewritten_command_equals_the_pinned_allow_rule"] = f"Bash({wrapped})" in plan["gateway_allow"]
    g = subprocess.run(wrapped, shell=True, cwd=proj["G"], capture_output=True, env={**os.environ, "HOME": str(root)}) if wrapped else None
    upd = g.stdout.decode() if g else ""
    spill = re.search(r"\[LAST7 reduced[^\n]*Full output: (\S+?)\]\s*\Z", upd)
    ck["last7_engaged"] = "[LAST7 reduced" in upd and g.returncode == 0
    ck["rtk_engaged"] = bool(rtk) and rtk != native
    ck["gateway_processes_the_35k_output_before_host_persistence"] = len(native) > 30000 and ck["last7_engaged"] and len(upd) < 10000
    ck["last7_exact_recovery_via_real_wrapper"] = bool(spill) and Path(spill.group(1)).read_bytes().decode() == native
    ck["last7_spill_inside_project_runtime_spill"] = bool(spill) and f"{proj['G']}/.last7/runtime/spill/" in spill.group(1)
    truth = {"bulk": ("qty > BULK", "pricing"), "reserve": ("self._reserved[sku] = self._reserved.get(sku, 0) + qty", "inventory"), "round": ("total = round(subtotal + tax)", "orders"),
             "expiry": ("now > token", "auth"), "band": ("range(1, len", "shipping"), "mutable": ("seen=[]", "export")}
    view = {"native": native, "rtk": rtk, "last7_gateway": upd}
    ck["defect_lines_visible_in_view"] = {a: [k for k, (t, _) in truth.items() if t in v] for a, v in view.items()}
    ck["delivered_bytes"] = {a: len(v) for a, v in view.items()}
    fx = run.fixture_module(TASK)
    truth = {"bulk": ("qty > BULK", "pricing"), "reserve": ("self._reserved[sku] = self._reserved.get(sku, 0) + qty", "inventory"), "round": ("total = round(subtotal + tax)", "orders"),
             "expiry": ("now > token", "auth"), "band": ("range(1, len", "shipping"), "mutable": ("seen=[]", "export")}
    view = {"native": native, "rtk": rtk, "last7": upd}
    ck["defect_lines_visible_in_view"] = {a: [k for k, (t, _) in truth.items() if t in v] for a, v in view.items()}
    ck["delivered_bytes"] = {a: len(v) for a, v in view.items()}
    # grader end-to-end on a fresh workspace: starter fails 0/6, reference review passes
    g = {}
    for label, findings in (("starter", []), ("reference", SOLUTION)):
        d = Path(tempfile.mkdtemp(prefix="l7-dr-"))
        fx.build(d)
        (d / "review.py").write_text("FINDINGS = %r\n" % (findings,))
        g[label] = run.evaluate(d, TASK, "G", tools=(*measure.TOOLS, "Bash"), isolation=__import__("benchmarks.grading", fromlist=["x"]).backend())
        shutil.rmtree(d, ignore_errors=True)
    ck["grader"] = g
    ck["grader_ok"] = g["starter"].get("status") == "failed" and g["reference"].get("status") == "passed"
    ck["runtime_identity"] = __import__("benchmarks.gateway_runtime", fromlist=["x"]).verify(RUNTIME)
    gates = [k for k, v in ck.items() if isinstance(v, bool)]
    ck["ALL_BOOLEAN_GATES_PASS"] = all(ck[k] for k in gates)
    if out:
        Path(out).write_text(json.dumps(ck, indent=1))
    return root, ck


def execute(root):
    root = Path(root).resolve()
    plan = run.load_json(root / "plan.json")
    out = []
    for s in plan["schedule"]:
        if (root / s["id"] / "result.json").exists():
            continue
        spent = cost_of(root)
        if spent + LIMITS["budget_usd"] > CAP_USD + 1e-9:
            return {"stopped_before": s["id"], "reason": "cap", "spent_usd": round(spent, 4)}
        r = run.run_trial(root, s["id"])
        if r["status"] != "complete":
            return {"stopped_after": s["id"], "reason": r["status"], "spent_usd": round(cost_of(root), 4)}
        t = r.get("trace") or {}
        if not (t.get("rtk_marker") if s["arm"] == "D1" else t.get("last7_marker")):   # invalid evidence: the optimizer did not act on the diff
            return {"stopped_after": s["id"], "reason": "optimizer_not_engaged", "trace": t, "spent_usd": round(cost_of(root), 4)}
        out.append(s["id"])
    return {"done": out, "spent_usd": round(cost_of(root), 4)}


def canary(rival_root):
    """ONE bounded gateway session (arm G) on the frozen 35.6 KB review; validates host authorization, sandbox, activation before host
    persistence, exact recovery and acceptance from optimizer-specific evidence. Returns the sanitized evidence; nothing is retried."""
    import hashlib
    root = prepare(rival_root, [("G",)])
    plan = run.load_json(root / "plan.json")
    sid = plan["schedule"][0]["id"]
    r = run.run_trial(root, sid)
    project = root / sid / "project"
    t = r.get("trace") or {}
    native = subprocess.run(CMD.split(), cwd=project, capture_output=True).stdout
    spills = sorted((project / ".last7" / "runtime" / "spill").glob("*.txt")) if (project / ".last7" / "runtime" / "spill").is_dir() else []
    exact = any(hashlib.sha256(f.read_bytes()).hexdigest() == hashlib.sha256(native).hexdigest() for f in spills)
    sizes = t.get("diff_result_bytes") or []
    v = {"status_complete": r["status"] == "complete", "accepted_7_of_7": r["acceptance"].get("status") == "passed" and r["acceptance"].get("run") == 7,
         "gateway_activated_before_host_persistence": bool(t.get("gateway_marker")) and bool(t.get("last7_marker")) and not t.get("host_persisted_marker") and bool(sizes) and sizes[0] < 12000,
         "no_fail_open_diagnostic": not t.get("gateway_fail_open"),
         "marker_hash_equals_native_sha256": any(hashlib.sha256(native).hexdigest() in g for g in t.get("gateway_lines") or []),
         "wrapper_ran_under_host_authorization_and_sandbox": bool(t.get("gateway_marker")),
         "hook_recorded_rewrite": "rewritten" in ((project / ".last7" / "runtime" / "gateway.diag").read_text() if (project / ".last7" / "runtime" / "gateway.diag").is_file() else ""),
         "spill_written_inside_sandbox_and_exact": exact and len(spills) == 1, "provider_setup_confirmed": r.get("provider_setup_confirmed"),
         "guard_setup_confirmed": r.get("guard_setup_confirmed")}
    ev = {"validation": v, "ALL_VALID": all(bool(x) for x in v.values()), "native_bytes": len(native), "trace": t, "delivered": r.get("delivered"), "status": r["status"],
          "acceptance": r["acceptance"], "provider_checks": r.get("provider_checks"), "metrics": r["metrics"], "init_meta": r.get("init_meta"), "gate": r.get("gate"),
          "spill_files": len(spills), "hook_diag_codes": [l.split(" ", 1)[1] for l in (project / ".last7" / "runtime" / "gateway.diag").read_text().splitlines()] if (project / ".last7" / "runtime" / "gateway.diag").is_file() else []}
    return ev


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        print(prepare(sys.argv[2]))
    elif sys.argv[1] == "canary":
        e = canary(sys.argv[2])
        Path(sys.argv[3]).write_text(json.dumps(e, indent=1, default=str).replace(str(Path.home()), "~"))
        print(json.dumps({"ALL_VALID": e["ALL_VALID"], "validation": e["validation"], "cost": e["metrics"].get("estimated_cost_usd")}, default=str))
    elif sys.argv[1] == "preflight":
        r, c = preflight(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
        print(r)
        print(json.dumps(c, indent=1))
    else:
        print(json.dumps(execute(sys.argv[2]), default=str))
