"""Prepare, execute, and score a predeclared LAST7 experiment."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

from . import grading, measure, quota, report, rivals

HERE = Path(__file__).resolve().parent
CHALLENGES = {
    "billing-window": ("billing.py", 4),
    "config-overlay": ("config.py", 5),
    "parcel-rates": ("rates.py", 3),
    "export-reconciliation": ("reconcile.py", 6),
    "ledger-sync": ("ledger.py", 5),
    # Mission 11.1 representative workloads (frozen before live execution)
    "alloc-orders": ("alloc.py", 5),
    "report-trace": ("report.py", 4),
    "resume-import": ("importer.py", 5),
    "slug-clean": ("slug.py", 2),
    # Mission 12.1 arena: real upstream Bottle bug fixes (benchmarks/arena.json)
    "bottle-router-wildcard": ("bottle.py", 36),
    "bottle-route-repr": ("bottle.py", 8),
    "bottle-setattr-descriptor": ("bottle.py", 5),
    "bottle-sendfile-resume": ("bottle.py", 16),
    "bottle-config-filter": ("bottle.py", 11),
    # Mission 12.1.4: a report tool that exits 0 and prints ~19 KB (a naturally large successful Bash result)
    "audit-triage": ("ledger.py", 6),
    # Mission 12.3: maintenance task whose verbose test report (stdout) is large on both failing and passing runs
    "suite-triage": ("pricing.py", 8),
    # Mission 12.4.2: a successful (exit 0) 28 KB replay report whose differences carry no WARN-style marker
    "incident-triage": ("router.py", 8),
    # Mission 14.1.2: review of a 35 KB `git diff` (planted defects in modified and new files); the workspace is a generated git repository
    "diff-review": ("review.py", 7),
    # Mission 14.1.3: second independent RTK-supported review workload (prepared offline for replication; not yet run live)
    "diff-review-b": ("review.py", 6),
    # Mission 14.1.5.1: diff-review-b with an explicit domain contract for the conversion rates (same fixture and grader, frozen byte-identical)
    "diff-review-c": ("review.py", 6),
    # Mission 14.3.5.3: two successful (exit 0) report tools: a templated build log with keyword-free exceptional records and a dense inventory (authored to exercise APEX; not a representativeness claim)
    "pin-triage": ("resolver.py", 7),
}


def fixture_module(challenge):
    """The challenge's repository fixture (build(project), NAMES) or None."""
    f = HERE / "challenges" / challenge / "fixture.py"
    if not f.is_file():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"fixture_{challenge.replace('-', '_')}", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
HOOK_ARMS = ("B", "C", "V", "R", "G")  # R: reducer only (Mission 12.1.4); N: native bashOutputMaxChars=8000, no hooks   # B: LAST7 advisory hooks; C: same hooks plus opted-in active intervention; V: published v0.8.0 tree, active
BASH_ALLOW = "Bash(python3 -m unittest:*)"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def implementation_id():
    digest_all = hashlib.sha256()
    for path in sorted([*(HERE.parent / "last7").glob("*.py"), *HERE.glob("*.py")]):
        digest_all.update(path.relative_to(HERE.parent).as_posix().encode() + b"\0")
        digest_all.update(bytes.fromhex(digest(path)))
    return digest_all.hexdigest()


def challenge_paths(challenge):
    source, _ = CHALLENGES[challenge]
    directory = HERE / "challenges" / challenge
    return (directory / "starter" / source, directory / "prompt.txt",
            directory / "acceptance.py")


def challenge_hashes(challenge):
    starter, prompt, tests = challenge_paths(challenge)
    return {"starter": digest(starter), "prompt": digest(prompt), "acceptance": digest(tests),
            **{f"reference:{path.name}": digest(path) for path in reference_paths(challenge)}}


def reference_paths(challenge):
    starter, _, _ = challenge_paths(challenge)
    return sorted(path for path in starter.parent.iterdir() if path != starter)


def write_json(path, value, *, exclusive=False):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write("\n")
    try:
        if exclusive:
            os.link(handle.name, path)
        else:
            os.replace(handle.name, path)
    finally:
        Path(handle.name).unlink(missing_ok=True)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def settings(arm, log, *, optimize=False):
    """Use the production Guard event registrations without installing a statusline."""
    from last7.guard import HOOK_EVENTS

    config = {
        "autoMemoryEnabled": False,
        "permissions": {
            "deny": ["Read(.last7)", "Edit(.last7)"],
        },
    }
    if arm == "N":
        config["bashOutputMaxChars"] = 8000
    if arm in ("R", "G"):  # G (Mission 14.1.2b): reducer + pre-execution gateway. The reducer's spill file lives in .last7/runtime/spill and must stay readable by the model
        config["permissions"]["deny"] = ["Edit(.last7)", "Read(.last7/runtime/events/**)", "Read(.last7/runtime/state/**)",
                                         "Read(.last7/runtime/salt)", "Read(.last7/runtime/*.json)", "Read(.last7/runtime/*.jsonl)"]
    if arm in HOOK_ARMS:
        command = shlex.join([sys.executable, "-I", "-B", str(HERE / "timed_hook.py"), str(log),
                              *(["--optimize"] if optimize else []), *(["--reduce"] if arm in ("R", "G") else []), *(["--gateway"] if arm == "G" else [])])
        descriptor = {"type": "command", "command": command, "timeout": 10}
        events = HOOK_EVENTS + ((("PreToolUse", "*"),) if optimize else (("PreToolUse", "Bash"),) if arm == "G" else ())
        config["hooks"] = {
            event: [{"hooks": [descriptor], **({"matcher": matcher} if matcher else {})}]
            for event, matcher in events
        }
    return config


def trial_settings(plan, arm, log, project):
    """Arm settings; Mission 11.1 plans add the identical OS sandbox + file-tool deny rules to every arm."""
    if arm in ("D1", "D2") and not plan.get("rival_root"):
        raise ValueError(f"arm {arm}: competitor adapter not prepared or approved")
    cfg = settings(arm, log, optimize=plan.get("optimize", False) and arm in HOOK_ARMS)
    if arm == "V":  # published tree: same wrapper and flags, executed from the extracted v0.8.0 checkout
        if not plan.get("v080_root"):
            raise ValueError("arm V needs a prepared v0.8.0 tree")
        mine, theirs = str(HERE / "timed_hook.py"), str(Path(plan["v080_root"]) / "benchmarks" / "timed_hook.py")
        for groups in cfg["hooks"].values():
            for group in groups:
                for h in group["hooks"]:
                    h["command"] = h["command"].replace(shlex.quote(mine) if " " in mine else mine, shlex.quote(theirs) if " " in theirs else theirs)
    if plan.get("sandbox"):
        from .mission11 import sandbox_settings
        iso = sandbox_settings(project)
        iso["sandbox"]["autoAllowBashIfSandboxed"] = False  # only the pinned allow rule admits a Bash command
        if plan.get("v080_root"):  # the published tree ships acceptance tests: hide it from every arm
            v = plan["v080_root"]
            iso["sandbox"]["filesystem"]["denyRead"] = [*iso["sandbox"]["filesystem"]["denyRead"], v]
            iso["permissions"]["deny"] = [*iso["permissions"]["deny"], f"Read({v}/**)", f"Edit({v}/**)"]
        fs = iso["sandbox"]["filesystem"]  # OS-level: even sandboxed `cat`/`grep` cannot read LAST7 internals (spill stays readable)
        fs["denyRead"] = [*fs["denyRead"], *(str(Path(project) / ".last7" / "runtime" / n) for n in ("events", "state", "salt"))]
        if arm == "G":   # the sandboxed wrapper must write the exact original into .last7/runtime/spill: deny the other runtime parts, not all of .last7
            wd = iso["sandbox"]["filesystem"]["denyWrite"]
            iso["sandbox"]["filesystem"]["denyWrite"] = [x for x in wd if not x.endswith("/.last7")] + [f"{project}/.last7/runtime/{n}" for n in ("events", "state", "salt")]
            if plan.get("gateway_runtime"):   # the dedicated runtime is read-only to the candidate (OS sandbox and file tools)
                iso["sandbox"]["filesystem"]["denyWrite"] += [plan["gateway_runtime"]]
                iso["permissions"]["deny"] = [*iso["permissions"]["deny"], f"Edit({plan['gateway_runtime']}/**)"]
        cfg["sandbox"] = iso["sandbox"]
        cfg["permissions"]["deny"] = sorted({*cfg["permissions"]["deny"], *iso["permissions"]["deny"]})
        if arm == "G":   # the host merges Edit(...) deny rules into the sandbox's denyWrite: denying all of .last7 would block the wrapper's spill write
            keep = [d for d in cfg["permissions"]["deny"] if d not in ("Edit(.last7)", f"Edit({project}/.last7/**)")]
            cfg["permissions"]["deny"] = sorted({*keep, *(f"Edit({project}/.last7/runtime/{n})" for n in ("events/**", "state/**", "salt", "gateway.json"))})
    if arm in ("D1", "D2"):
        from . import rivals
        (rivals.rtk_settings if arm == "D1" else rivals.settings)(cfg, plan, project)
    if plan.get("gate"):  # Mission 12.4.4: identical harness gate in every arm, first in line: only the exact commands run (no pipes, redirects, compounds)
        gate = {"type": "command", "command": shlex.join([sys.executable, "-I", "-B", str(HERE / "mech_gate.py"), *plan["gate"]]), "timeout": 10}
        cfg.setdefault("hooks", {}).setdefault("PreToolUse", []).insert(0, {"matcher": "Bash", "hooks": [gate]})
        cfg["sandbox"]["autoAllowBashIfSandboxed"] = False
    return cfg


def prepare(challenges, pairs, first, model, effort, version, turns, budget, timeout,
            *, synthetic=False, second="B", tools=measure.TOOLS, optimize=None, sandbox=False, orders=None, v080_root=None, bash_allow=BASH_ALLOW, rival_root=None, gate=None):
    """`orders` ({challenge: [arm tuple per group]}) replaces the two-arm pair schedule (Mission 11.3 multi-arm plans)."""
    if orders is None and not (2 <= pairs <= 100 and pairs % 2 == 0):
        raise ValueError("use an even number of pairs per challenge for balanced order")
    root = Path(tempfile.mkdtemp(prefix="last7-efficiency-")).resolve()
    plan = {
        "schema": 2,
        "tools": list(tools),
        "optimize": second == "C" if optimize is None else optimize,
        "sandbox": bool(sandbox),
        "bash_allow": bash_allow,
        "v080_root": str(v080_root) if v080_root else None,
        "rival_root": str(rival_root) if rival_root else None,
        "gate": list(gate) if gate else None,
        "mode": "synthetic" if synthetic else "live",
        "model": model,
        "effort": effort,
        "claude_code_version": version,
        "max_turns": turns,
        "estimated_budget_usd_per_run": budget,
        "timeout_seconds": timeout,
        "platform": platform.system(),
        "python": platform.python_version(),
        "implementation_sha256": implementation_id(),
        "challenges": {challenge: challenge_hashes(challenge) for challenge in challenges},
        "schedule": [],
    }
    for challenge in challenges:
        source, _, _ = challenge_paths(challenge)
        groups = orders[challenge] if orders else range(1, pairs + 1)
        for pair, group in enumerate(groups, 1):
            order = tuple(group) if orders else (first, second if first == "A" else "A")
            if not orders and pair % 2 == 0:
                order = order[::-1]
            for arm in order:
                identifier = f"{challenge}-{pair:02d}-{arm}"
                project = root / identifier / "project"
                project.mkdir(parents=True)
                shutil.copyfile(source, project / source.name)
                for reference in reference_paths(challenge):
                    shutil.copyfile(reference, project / reference.name)
                if fixture_module(challenge):
                    fixture_module(challenge).build(project)
                plan["schedule"].append({"id": identifier, "challenge": challenge,
                                         "pair": pair, "arm": arm})
    write_json(root / "plan.json", plan)
    return root


def evaluate(project, challenge, arm, *, trusted_fixture=False, isolation=None, tools=()):
    """Only grade the named deliverable with operator-owned tests."""
    starter, _, acceptance = challenge_paths(challenge)
    expected = CHALLENGES[challenge][1]
    try:
        children = {entry.name for entry in project.iterdir()}
        references = reference_paths(challenge)
        allowed = {starter.name, *(path.name for path in references)} | (
            {".last7"} if arm in HOOK_ARMS else set()) | (
            {"__pycache__"} if "Bash" in tools else set()) | (
            fixture_module(challenge).NAMES if fixture_module(challenge) else set())
        candidate = project / starter.name
        meta = project / ".claude"  # Claude Code sandbox metadata: only the exact empty real directory `.cc-writes`
        if "Bash" in tools and ".claude" in children:
            mark = meta / ".cc-writes"
            if (meta.is_symlink() or not meta.is_dir() or {e.name for e in meta.iterdir()} - {".cc-writes", *(("settings.local.json",) if arm == "G" else ())}
                    or (mark.exists() and (mark.is_symlink() or not mark.is_dir() or any(mark.iterdir())))):
                return {"status": "invalid_deliverable"}
            children.discard(".claude")
        if (children - allowed or candidate.is_symlink() or not candidate.is_file()
                or not all(unchanged(project / path.name, path) for path in references)
                or candidate.stat().st_size > 1024 * 1024):
            return {"status": "invalid_deliverable"}
        with tempfile.TemporaryDirectory(prefix="last7-grading-") as directory:
            work = Path(directory).resolve()
            work.chmod(0o755)
            (work / starter.name).write_bytes(grading.workspace_file(candidate))
            for path in references:
                shutil.copyfile(path, work / path.name)
            shutil.copyfile(acceptance, work / "_acceptance.py")
            worker = ("import os, sys; os.chdir(sys.argv[1]); "
                      "sys.argv = [sys.argv[0], '_acceptance.py'];\n"
                      + (HERE / "evaluate.py").read_text(encoding="utf-8"))
            check = grading.run_worker(work, worker, [], None, trusted_fixture=trusted_fixture,
                                       isolation=isolation)
        if check.returncode:
            return {"status": "evaluator_error"}
        result = json.loads(check.stdout)
        if result["run"] != expected:
            return {"status": "evaluator_error"}
        return {"status": "passed" if result["passed"] else "failed",
                **{key: result[key] for key in ("run", "failed", "errors", "skipped")}}
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return {"status": "evaluator_error"}


def environment():
    # Keep local Claude sign-in, and avoid inheriting API keys, gateways,
    # environment-driven provider switches or shell-level Claude customizations.
    return {key: os.environ[key] for key in (
        "HOME", "PATH", "TMPDIR", "LANG", "LC_ALL", "TERM", "USER", "LOGNAME"
    ) if key in os.environ}


def unchanged(candidate, original):
    return (not candidate.is_symlink() and candidate.is_file()
            and candidate.stat().st_size == original.stat().st_size
            and digest(candidate) == digest(original))


def preflight(plan, cwd, env):
    executable = shutil.which("claude", path=env.get("PATH"))
    if not executable:
        raise ValueError("Claude Code is missing from PATH")
    version = subprocess.run([executable, "--version"], cwd=cwd, env=env, timeout=15,
                             capture_output=True, text=True, check=False)
    if version.returncode or not version.stdout.startswith(plan["claude_code_version"] + " "):
        raise ValueError("Claude Code version differs from the prepared plan")
    auth = subprocess.run([executable, "auth", "status", "--json"], cwd=cwd, env=env,
                          timeout=15, capture_output=True, check=False)
    try:
        info = json.loads(auth.stdout)
    except ValueError:
        info = {}
    if (auth.returncode or not isinstance(info, dict) or info.get("loggedIn") is not True
            or info.get("authMethod") != "claude.ai"
            or info.get("apiProvider") != "firstParty"
            or info.get("subscriptionType") not in {"pro", "max", "team", "enterprise"}):
        raise ValueError("a supported Claude subscription sign-in is required")
    return executable


def claude_command(executable, plan, config, tools=None, mcp=None):
    tools = tuple(tools or plan.get("tools", measure.TOOLS))
    allowed = [plan.get("bash_allow", BASH_ALLOW) if tool == "Bash" else tool for tool in tools]
    if plan.get("_arm") == "D1":
        allowed += plan.get("rtk_allow", ["Bash(rtk read:*)"])
    if plan.get("_arm") == "G":
        allowed += plan.get("gateway_allow", [])   # the rewritten form of an allowed command; rewriting is RTK's own mechanism
    if mcp:  # Mission 12.4: the one competitor MCP server of this session, its tools allowed by exact name
        from . import rivals
        allowed += list(rivals.CM_TOOLS)
    return [
        executable, "--print", "--restricted", "--no-session-persistence", "--no-chrome",
        "--disable-slash-commands", "--strict-mcp-config", "--mcp-config", mcp or '{"mcpServers":{}}',
        "--settings", str(config), "--tools", ",".join(tools),
        "--allowedTools", ",".join(allowed), "--permission-mode", "acceptEdits",
        "--permission-prompts", "none", "--model", plan["model"], "--effort", plan["effort"],
        "--max-turns", str(plan["max_turns"]), "--max-budget-usd",
        str(plan["estimated_budget_usd_per_run"]), "--verbose", "--output-format", "stream-json",
        "--include-hook-events", "--input-format", "stream-json",
    ]


def claude_input(prompt):
    events = [
        {"type": "control_request", "request_id": measure.SETTINGS_REQUEST,
         "request": {"subtype": "get_settings"}},
        {"type": "user", "session_id": "", "parent_tool_use_id": None,
         "message": {"role": "user", "content": prompt}},
    ]
    return "".join(json.dumps(event) + "\n" for event in events).encode()


def collect(command, project, env, timeout, *, input_bytes=None):
    start = time.perf_counter()
    status = "complete"
    raw, exit_code = b"", None
    try:
        with subprocess.Popen(command, cwd=project, env=env,
                              stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              start_new_session=True) as process:
            try:
                raw, _ = process.communicate(input_bytes, timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
                status = "timed_out" if isinstance(error, subprocess.TimeoutExpired) else "interrupted"
                try:
                    if hasattr(os, "killpg"):
                        os.killpg(process.pid, signal.SIGKILL)
                    else:  # Windows has no process groups here
                        process.kill()
                except ProcessLookupError:
                    pass
                raw, _ = process.communicate()
            exit_code = process.returncode
    except OSError:
        status = "launch_failed"
    return raw, exit_code, status, time.perf_counter() - start


def run_trial(root, identifier, *, synthetic_stream=None):
    plan = load_json(root / "plan.json")
    synthetic = synthetic_stream is not None
    if plan["mode"] != ("synthetic" if synthetic else "live"):
        raise ValueError("trial evidence type differs from the plan")
    if implementation_id() != plan["implementation_sha256"]:
        raise ValueError("benchmark or LAST7 source changed after preparation")
    if (platform.system(), platform.python_version()) != (plan["platform"], plan["python"]):
        raise ValueError("platform or Python version differs from the prepared plan")
    for run in plan["schedule"]:
        directory = root / run["id"]
        result_path = directory / "result.json"
        if run["id"] == identifier:
            break
        if not result_path.exists() or load_json(result_path)["status"] == "started":
            raise ValueError(f"next scheduled trial is {run['id']}")
    else:
        raise ValueError("unknown trial ID")
    if result_path.exists():
        raise ValueError("trial already attempted; retain it and use a new plan for a retry")
    challenge, arm = run["challenge"], run["arm"]
    project, log = directory / "project", directory / "guard.jsonl"
    starter, prompt, _ = challenge_paths(challenge)
    files = [starter, *reference_paths(challenge)]
    if (challenge_hashes(challenge) != plan["challenges"][challenge]
            or {path.name for path in project.iterdir()} != {path.name for path in files} | (fixture_module(challenge).NAMES if fixture_module(challenge) else set()) | ({".last7"} if arm == "G" else set())
            or not all(unchanged(project / path.name, path) for path in files) or log.exists()):
        raise ValueError("prepared starting files changed")
    config = directory / "settings.json"
    write_json(config, trial_settings(plan, arm, log, project))
    if arm in ("C", "V"):  # explicit opt-in lives in the project's LAST7 runtime; the agent cannot read or edit .last7
        from last7 import guard as last7_guard
        last7_guard.set_intervene(project, on=True)

    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # Exclusive creation reserves each trial before a provider can be called.
    try:
        write_json(result_path, {"started_utc": started, "status": "started"}, exclusive=True)
    except FileExistsError as error:
        raise ValueError("trial already has an attempt") from error

    isolation = None
    if synthetic:
        raw, exit_code, status, elapsed = synthetic_stream, 0, "complete", None
        if arm in HOOK_ARMS:
            # Use the real wrapper for an offline SessionStart, never a provider.
            subprocess.run(
                [sys.executable, "-I", "-B", str(HERE / "timed_hook.py"), str(log)],
                cwd=project, input=json.dumps(
                    {"hook_event_name": "SessionStart", "session_id": "synthetic", "cwd": str(project)}
                ).encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
                timeout=12,
            )
    else:
        env = environment()
        try:
            executable = preflight(plan, project, env)
            isolation = grading.backend()
        except (ValueError, OSError, subprocess.TimeoutExpired):
            write_json(result_path, {"status": "preflight_failed", "started_utc": started})
            raise
        rival = arm == "D2"
        mcp = rivals.mcp_config(plan, project) if rival else None
        command = claude_command(executable, {**plan, "_arm": arm}, config, mcp=mcp)
        raw, exit_code, status, elapsed = collect(
            command, project, env, plan["timeout_seconds"],
            input_bytes=claude_input(run.get("prompt") or prompt.read_text(encoding="utf-8")),
        )

    rival = arm == "D2"
    expected = (*plan.get("tools", measure.TOOLS), *(rivals.CM_TOOLS if rival else ()))
    metrics, provider_checks, inventory, session_ok = measure.provider_metrics(raw, plan, project, tuple(expected), expect_mcp=rivals.SERVER if rival else None)
    setup_ok = all(provider_checks.values())
    guard, guard_ok = measure.guard_metrics(log, "B" if arm in HOOK_ARMS else "A")
    if arm in ("A", "N") and any(event.get("type") == "system" and
                          event.get("subtype") == "hook_started" and not (plan.get("gate") and event.get("hook_event") == "PreToolUse")
                          for event in measure.records(raw)[0]):
        guard_ok = False
    if status == "complete":
        if exit_code != 0 or not session_ok:
            status = "provider_failure"
        elif not setup_ok or not guard_ok:
            status = "protocol_mismatch"
    init = next((e for e in measure.records(raw)[0]
                 if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = {
        "init_meta": measure.init_meta(init),
        "quota": quota.observe(measure.records(raw)[0]),
        "reduction": measure.reduction_evidence(measure.records(raw)[0]),
        "answer": measure.grade_answer(measure.records(raw)[0], run.get("answer_ids")),
        "trace": measure.trace(measure.records(raw)[0]),
        "gate": measure.gate_evidence(measure.records(raw)[0]) if plan.get("gate") else None,
        "delivered": measure.delivered_sizes(measure.records(raw)[0]),
        "rival": rivals.evidence(measure.records(raw)[0]) if arm == "D2" else None,
        "integrity": measure.reduction_integrity(measure.records(raw)[0], log, project) if arm == "R" else None,
        "status": status, "started_utc": started, "exit_code": exit_code,
        "provider_setup_confirmed": setup_ok, "guard_setup_confirmed": guard_ok,
        "provider_checks": provider_checks, "provider_builtin_plugins": inventory,
        "metrics": {**metrics, **guard, "wall_seconds": elapsed},
        "acceptance": evaluate(project, challenge, arm, trusted_fixture=synthetic, isolation=isolation,
                               tools=plan.get("tools", ())),
    }
    write_json(result_path, result)
    return result


def synthetic_events(plan, project):
    """Stable provider-shaped fixture. Counts are invented solely to test parsing."""
    model, effort, version = (plan[key] for key in ("model", "effort", "claude_code_version"))
    events = [
        {"type": "control_response", "response": {
            "request_id": measure.SETTINGS_REQUEST, "subtype": "success",
            "response": {"applied": {"model": model, "effort": effort}},
        }},
        {"type": "system", "subtype": "init", "model": model, "tools": list(measure.TOOLS),
         "mcp_servers": [], "plugins": [], "session_id": "synthetic",
         "cwd": str(project), "permissionMode": "acceptEdits", "claude_code_version": version},
        {"type": "result", "subtype": "success", "is_error": False, "session_id": "synthetic",
         "usage": {"input_tokens": 40, "output_tokens": 8, "cache_read_input_tokens": 0},
         "modelUsage": {model: {"inputTokens": 40}},
         "total_cost_usd": 0.001},
    ]
    return "\n".join(json.dumps(event) for event in events).encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest="action", required=True)
    setup = steps.add_parser("prepare", help="create a private plan and fresh workspaces")
    setup.add_argument("--challenge", choices=(*CHALLENGES, "all"), default="billing-window")
    setup.add_argument("--pairs", type=int, default=2, help="even number of pairs per challenge")
    setup.add_argument("--first", choices=("A", "B", "C"), default="A")
    setup.add_argument("--treatment", choices=("B", "C"), default="B", help="second arm: B advisory (default) or C active")
    setup.add_argument("--with-bash", action="store_true",
                       help="add Bash limited to `python3 -m unittest` for every arm (needed to exercise failed-operation recovery)")
    setup.add_argument("--sandbox", action="store_true", help="add the identical OS sandbox to every arm (Mission 11.1)")
    setup.add_argument("--model", default="claude-sonnet-4-6")
    setup.add_argument("--effort", choices=("low", "medium", "high"), default="low")
    setup.add_argument("--claude-version", required=True)
    setup.add_argument("--max-turns", type=int, default=8)
    setup.add_argument("--budget-usd", type=float, default=0.35)
    setup.add_argument("--timeout", type=int, default=180)
    trial = steps.add_parser("run", help="run exactly one scheduled trial")
    trial.add_argument("suite", type=Path)
    trial.add_argument("trial")
    trial.add_argument("--execute-subscription", action="store_true",
                       help="authorize one live session on an unmanaged Claude subscription with extra usage disabled")
    export = steps.add_parser("report", help="render Markdown, JSON and local HTML")
    export.add_argument("suite", type=Path)
    export.add_argument("--out", type=Path, required=True)
    dry = steps.add_parser("dry-run", help="run all starters against synthetic CLI fixtures, offline")
    dry.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.action == "prepare":
            if args.claude_version not in measure.BUILTIN_PLUGINS:
                supported = ", ".join(sorted(measure.BUILTIN_PLUGINS))
                raise ValueError(f"offline provider protocol verified for Claude Code {supported}")
            if not (args.max_turns > 0 and args.timeout > 0
                    and measure.number(args.budget_usd) and re.fullmatch(r"claude-[a-z0-9-]+", args.model)):
                raise ValueError("invalid trial limit or model ID")
            challenges = CHALLENGES if args.challenge == "all" else (args.challenge,)
            root = prepare(challenges, args.pairs, args.first, args.model, args.effort,
                           args.claude_version, args.max_turns, args.budget_usd, args.timeout,
                           second=args.treatment, sandbox=args.sandbox,
                           tools=(*measure.TOOLS, "Bash") if args.with_bash else measure.TOOLS)
            print(root)
        elif args.action == "run":
            if not args.execute_subscription:
                raise ValueError("live trials require explicit --execute-subscription authorization")
            if os.name != "posix":
                raise ValueError("live trials require a POSIX host")
            result = run_trial(args.suite.resolve(), args.trial)
            print(f"{args.trial} · {result['status']} · acceptance {result['acceptance']['status']}")
            return int(result["status"] != "complete" or result["acceptance"]["status"] != "passed")
        elif args.action == "report":
            report.export(args.suite.resolve(), args.out)
        else:
            model = "claude-sonnet-4-6"
            root = prepare(CHALLENGES, 2, "A", model, "low", "2.1.311", 8, 0.35, 180, synthetic=True)
            plan = load_json(root / "plan.json")
            for trial in plan["schedule"]:
                project = root / trial["id"] / "project"
                run_trial(root, trial["id"], synthetic_stream=synthetic_events(plan, project))
            report.export(root, args.out)
            print(f"SYNTHETIC dry run · {root}")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f"Benchmark error: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
