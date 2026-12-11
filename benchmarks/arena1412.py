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

TASK = os.environ.get("LAST7_ARENA_TASK", "diff-review")   # "diff-review" (35.6 KB) or "diff-review-b" (54 KB)
CMD = "git diff review-base review-head"
LIMITS = {"max_turns": 12, "timeout_s": 240, "budget_usd": 0.30}
CAP_USD = 1.20
ORDERS = [("D1", "G"), ("G", "D1")]
IMAGE = "python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612"


RUNTIME = os.environ.get("LAST7_GATEWAY_RUNTIME_DIR", "/private/tmp/l7-runtime/a5")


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


SOLUTION_B = [{"file": "ledger/accounts.py", "line": 24, "issue": "withdrawing the exact balance is refused (boundary)"},
              {"file": "ledger/transfer.py", "line": 7, "issue": "withdraws before the same-account check: not atomic, money lost"},
              {"file": "ledger/fees.py", "line": 9, "issue": "amount equal to the threshold does not reach the tier (boundary)"},
              {"file": "ledger/rates.py", "line": 17, "issue": "conversion formula inverted"},
              {"file": "ledger/audit.py", "line": 20, "issue": "slice drops the last entry (off by one)"}]
SOLUTION_A = [{"file": "shop/pricing.py", "line": 17, "issue": "qty > threshold excludes exactly BULK_THRESHOLD units"},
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
           "SIM_repo_source_unreadable_so_runtime_is_what_is_used": run_("cat " + str(run.HERE.parent / "last7" / "gateway.py")).returncode != 0}
    out["SIM_started_from_fresh_state_no_spill"] = fresh
    out["SIM_no_fail_open_diagnostic"] = b"delivered unmodified" not in r.stderr
    out["SIM_stderr_of_wrapper"] = r.stderr.decode()[:200]
    return out


SOLUTION = None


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
    from .arena_exec import TRUTH
    truth = {k: (v[2], v[0]) for k, v in TRUTH[TASK].items()}
    view = {"native": native, "rtk": rtk, "last7_gateway": upd}
    ck["defect_lines_visible_in_view"] = {a: [k for k, (t, _) in truth.items() if t in v] for a, v in view.items()}
    ck["delivered_bytes"] = {a: len(v) for a, v in view.items()}
    fx = run.fixture_module(TASK)
    # grader end-to-end on a fresh workspace: starter fails 0/6, reference review passes
    g = {}
    for label, findings in (("starter", []), ("reference", SOLUTION_A if TASK == "diff-review" else SOLUTION_B)):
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


def trusted_native_sha():
    """sha256 of the review diff computed from a fresh, harness-owned build of the fixture (independent of every candidate workspace and optimizer)."""
    import hashlib
    d = Path(tempfile.mkdtemp(prefix="l7-trusted-"))
    run.fixture_module(TASK).build(d)
    out = subprocess.run(CMD.split(), cwd=d, capture_output=True).stdout
    return hashlib.sha256(out).hexdigest(), len(out)


def session_report(root, sid, arm, r, trusted):
    """Per-session validity (optimizer-specific) and measurements from the stored result and the workspace; nothing is inferred across sessions."""
    import hashlib
    project = root / sid / "project"
    t = r.get("trace") or {}
    sha, nbytes = trusted
    sizes = t.get("diff_result_bytes") or []
    spills = sorted((project / ".last7" / "runtime" / "spill").glob("*.txt")) if (project / ".last7" / "runtime" / "spill").is_dir() else []
    v = {"complete_and_confirmed": r["status"] == "complete" and bool(r.get("provider_setup_confirmed")) and bool(r.get("guard_setup_confirmed")),
         "diff_delivered": bool(sizes), "not_host_persisted": not t.get("host_persisted_marker")}
    if arm == "G":
        v.update({"gateway_marker_with_trusted_sha": any(sha in g for g in t.get("gateway_lines") or []), "no_fail_open_diagnostic": not t.get("gateway_fail_open"),
                  "spill_equals_trusted_sha": len(spills) == 1 and hashlib.sha256(spills[0].read_bytes()).hexdigest() == sha,
                  "delivered_below_host_limit": bool(sizes) and sizes[0] < 12000})
    elif arm == "A":   # native Claude: natural host persistence of a large output is EXPECTED (recorded, not required); no optimizer may have acted
        v = {"complete_and_confirmed": v["complete_and_confirmed"], "diff_delivered": v["diff_delivered"],
             "no_optimizer_acted": not t.get("gateway_marker") and not t.get("last7_marker") and not t.get("rtk_marker") and not r.get("reduction", {}).get("reduced_results")}
    else:
        v.update({"rtk_engaged_not_gateway_not_native": bool(sizes) and sizes[0] < 0.5 * nbytes and not t.get("gateway_marker") and not t.get("last7_marker")})
    m = r["metrics"]
    uncached = (m.get("input_tokens") or 0) + (m.get("cache_creation_input_tokens") or 0) + (m.get("output_tokens") or 0)
    return {"id": sid, "arm": arm, "valid_evidence": all(v.values()), "validity": v, "status": r["status"], "accepted": r["acceptance"].get("status") == "passed" and r["acceptance"].get("run") == run.CHALLENGES[TASK][1],
            "cost_usd": m.get("estimated_cost_usd"), "wall_seconds": round(m.get("wall_seconds") or 0, 1), "tokens": {k: m.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")},
            "total_tokens": sum(m.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")), "uncached_tokens": uncached,
            "delivered_diff_bytes": sizes, "host_persisted_output": bool(t.get("host_persisted_marker")), "plugins": [p["name"] for p in (r.get("init_meta") or {}).get("plugins") or []], "tool_calls": t.get("tool_calls"), "bash_calls": t.get("bash_calls"), "reads_after_diff": t.get("reads_after_diff"),
            "harness_rejects": t.get("harness_rejects"), "errors": t.get("errors"), "calls": t.get("calls"), "gateway_lines": t.get("gateway_lines"),
            "hook_diag_codes": [l.split(" ", 1)[1] for l in (project / ".last7" / "runtime" / "gateway.diag").read_text().splitlines()] if (project / ".last7" / "runtime" / "gateway.diag").is_file() else None}


def compete(rival_root, out, orders=None, cap=None):
    """Preflight gates, then the counterbalanced D1-G-G-D1 sessions with per-session validation; stops on invalid evidence, failure or the cap."""
    _, ck = preflight(rival_root)
    if not ck["ALL_BOOLEAN_GATES_PASS"]:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps({"stopped": "preflight", "preflight": ck}, indent=1, default=str))
        return {"stopped": "preflight"}
    trusted = trusted_native_sha()
    root = prepare(rival_root, orders)
    plan = run.load_json(root / "plan.json")
    reports = []
    for sd in plan["schedule"]:
        if cost_of(root) + LIMITS["budget_usd"] > (cap or CAP_USD) + 1e-9:
            reports.append({"stopped_before": sd["id"], "reason": "cap"})
            break
        r = run.run_trial(root, sd["id"])
        rep = session_report(root, sd["id"], sd["arm"], r, trusted)
        reports.append(rep)
        if not rep["valid_evidence"]:
            reports.append({"stopped_after": sd["id"], "reason": "invalid_evidence"})
            break
    spent = cost_of(root)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    ev = {"task": TASK, "order": [s["arm"] for s in plan["schedule"]], "trusted_native_sha256": trusted[0], "native_bytes": trusted[1], "sessions": reports, "total_spend_usd": round(spent, 4),
          "note": "Provider tokens and estimated API-equivalent cost only; no subscription-quota inference. n=2 per arm at most; controlled comparison only."}
    Path(out).write_text(json.dumps(ev, indent=1, default=str).replace(str(Path.home()), "~"))
    return {"sessions": [(x.get("arm"), x.get("valid_evidence"), x.get("accepted"), x.get("cost_usd")) for x in reports if "arm" in x], "spent": round(spent, 4),
            "stopped": [x for x in reports if "reason" in x]}


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        print(prepare(sys.argv[2]))
    elif sys.argv[1] == "compete":
        print(json.dumps(compete(sys.argv[2], sys.argv[3], [("D1", "G")] if len(sys.argv) > 4 and sys.argv[4] == "pair" else [("G", "D1"), ("D1", "G")] if len(sys.argv) > 4 and sys.argv[4] == "gddg" else None, 0.60 if len(sys.argv) > 4 and sys.argv[4] == "pair" else None), default=str))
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
