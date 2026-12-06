"""Prepare, reserve, replay and report private recovery and advisory attempts."""
import hashlib
import json
import os
import subprocess
import time
import uuid
from collections import Counter
from pathlib import Path

from . import grading, measure, run

REPO = Path(__file__).resolve().parent.parent
LIMITS = {"model": "claude-sonnet-4-6", "claude_version": "2.1.311", "effort": "medium", "max_turns": 10,
          "budget_usd": 0.30, "timeout": 240}
SCHEMA = 2


class Mismatch(Exception):
    pass


def manifest(work):
    files = {}
    if work.is_symlink():
        raise ValueError("workspace is a symlink")
    work = work.resolve()
    for path in work.iterdir():
        if path.name == ".git" and path.is_dir() and not path.is_symlink():
            continue
        if path.name == ".last7" and path.is_dir() and not path.is_symlink():
            from last7 import checkpoint
            directory = checkpoint.checkpoint_dir(work)
            for item in directory.glob("*.json"):
                files[item.relative_to(work).as_posix()] = hashlib.sha256(grading.workspace_file(item)).hexdigest()
            continue
        files[path.name] = hashlib.sha256(grading.workspace_file(path)).hexdigest()
    return files


def prepare(suite, plan, order, tools):
    plan = {**plan, "schema": SCHEMA, "pair_id": uuid.uuid4().hex, "order": list(order),
            "implementation": run.implementation_id(), "tools": tools["tools"],
            "starting_files": {arm: manifest(suite / arm) for arm in order}}
    run.write_json(suite / "plan.json", plan, exclusive=True)


def signature(path):
    return hashlib.sha256(grading.workspace_file(path)).hexdigest()


def protocol(plan):
    return {**plan, "claude_code_version": plan["claude_version"],
            "estimated_budget_usd_per_run": plan["budget_usd"]}


def measure_session(raw, plan, work, guard):
    m, checks, inventory, success = measure.provider_metrics(raw, protocol(plan), work, plan["tools"])
    events, _ = measure.records(raw)
    hooks = [e for e in events if e.get("type") == "system" and str(e.get("subtype")).startswith("hook_")]
    checks["guard"] = bool(hooks) == guard
    terminal = next((e for e in events if e.get("type") == "result"), {})
    summary = {"session_ok": success, "tokens": {k: m[k] for k in measure.TOKEN_KEYS},
               "est_cost_usd": m["estimated_cost_usd"], "duration_ms": terminal.get("duration_ms"),
               "turns": terminal.get("num_turns"), "tool_calls": m["tool_calls"],
               "repeated_operations": m["repeated_operations"], "failed_operations": m["failed_operations"],
               "advisories": sum("LAST7 advisory" in str(e.get("output", "")) for e in hooks
                                 if e.get("subtype") == "hook_response"),
               "reply": str(terminal.get("result") or "")}
    return summary, checks, inventory


def attempt(suite, arm, plan, tools, prompt, grade, *, guard=False, needs_grader=True):
    """Reserve an attempt before preflight. Publish a separate result, even on failure."""
    suite = suite.resolve()
    out, marker = (suite / f"{stem}-{arm}.json" for stem in ("result", "attempt"))
    order = plan.get("order")
    if (plan.get("schema") != SCHEMA or not isinstance(order, list) or len(order) != 2
            or set(order) != set(plan["arms"]) or arm not in order or plan.get("tools") != tools["tools"]
            or plan.get("implementation") != run.implementation_id() or out.exists()):
        raise Mismatch("suite requires a fresh validated plan and an unused arm")
    position = order.index(arm) + 1
    if position == 2 and not (suite / f"result-{order[0]}.json").exists():
        raise Mismatch("run arms in the preregistered order")
    work = suite / arm
    identity = {"schema": SCHEMA, "mode": "live", "pair_id": plan["pair_id"], "arm": arm, "position": position,
                "plan_sha256": signature(suite / "plan.json"), "attempt_id": uuid.uuid4().hex,
                "started": time.time()}
    write_once(marker, identity)
    summary = {**identity, "status": "preflight_failed", "accepted": False, "session_ok": False}
    try:
        if manifest(work) != plan["starting_files"][arm]:
            raise Mismatch("starting files differ from plan")
        isolation = grading.backend() if needs_grader else None
        env = run.environment()
        p = protocol(plan)
        exe = run.preflight(p, work, env)
        log = suite / f"hook-{arm}.jsonl"
        config = suite / f"settings-{arm}.json"
        run.write_json(config, run.settings("B" if guard else "A", log, optimize=guard), exclusive=True)
        cmd = run.claude_command(exe, p, config, plan["tools"])
        summary["status"] = "launch_failed"
        raw, code, status, elapsed = run.collect(cmd, work, env, plan["timeout"],
                                                input_bytes=run.claude_input(prompt))
        with os.fdopen(os.open(suite / f"stream-{arm}.jsonl", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       "wb") as stream:
            stream.write(raw)
        metrics, checks, inventory = measure_session(raw, plan, work, guard)
        guard_metrics, guard_ok = measure.guard_metrics(log, "B" if guard else "A")
        checks["guard"] = checks["guard"] and guard_ok
        summary.update(metrics, status=status, exit_code=code, wall_seconds=elapsed, provider_checks=checks,
                       provider_builtin_plugins=inventory, stream_sha256=hashlib.sha256(raw).hexdigest(),
                       guard_metrics=guard_metrics)
        if status == "complete":
            if code != 0 or not metrics["session_ok"]:
                summary["status"] = "provider_failure"
            elif not all(checks.values()):
                summary["status"] = "protocol_mismatch"
            else:
                summary["status"] = "grading_failed"
                summary["accepted"] = grade(work, metrics["reply"], isolation)
                summary["status"] = "validated"
    finally:
        write_once(out, {k: v for k, v in summary.items() if k != "reply"})
    return summary


def validate_attempt(suite, plan, arm, row):
    """Replay the recorded provider protocol and verify pair/attempt identities before aggregation."""
    try:
        marker = run.load_json(suite / f"attempt-{arm}.json")
        if (row["status"] != "validated" or row["schema"] != SCHEMA or row["mode"] != "live"
                or row["pair_id"] != plan["pair_id"] or row["arm"] != arm
                or row["position"] != plan["order"].index(arm) + 1
                or row["plan_sha256"] != signature(suite / "plan.json")
                or row["exit_code"] != 0 or row["session_ok"] is not True
                or measure.number(row.get("wall_seconds")) is None
                or type(row["accepted"]) is not bool
                or not marker or any(row.get(k) != v for k, v in marker.items())
                or not isinstance(marker.get("attempt_id"), str) or not marker["attempt_id"]):
            return False
        raw = (suite / f"stream-{arm}.jsonl").read_bytes()
        if hashlib.sha256(raw).hexdigest() != row["stream_sha256"]:
            return False
        replay, checks, inventory = measure_session(raw, plan, (suite / arm).resolve(), arm == "L")
        guard, guard_ok = measure.guard_metrics(suite / f"hook-{arm}.jsonl", "B" if arm == "L" else "A")
        return (all(checks.values()) and guard_ok and row["guard_metrics"] == guard
                and inventory == row["provider_builtin_plugins"]
                and row["provider_checks"] == checks
                and all(row.get(k) == v for k, v in replay.items() if k != "reply"))
    except (OSError, KeyError, TypeError, ValueError):
        return False


def metrics(lines, plan, tools):
    """Inspect historical streams without granting them validated attempt status."""
    ev, malformed = measure.records("\n".join(lines))
    starts = [e for e in ev if e.get("type") == "system" and e.get("subtype") == "init"]
    init = starts[0] if len(starts) == 1 else {}
    res = [e for e in ev if e.get("type") == "result"]
    r = res[0] if len(res) == 1 else {}
    u = r.get("usage") if isinstance(r.get("usage"), dict) else {}
    calls = {}
    bad = ["malformed stream"] if malformed else []
    for e in ev:
        if e.get("type") == "assistant":
            for b in (e.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    key = (b.get("name"), json.dumps(b.get("input"), sort_keys=True))
                    identifier = b.get("id")
                    if not isinstance(identifier, str) or identifier in calls and calls[identifier] != key:
                        bad.append("missing or inconsistent tool-use ID")
                        continue
                    calls[identifier] = key
    hooks = [e for e in ev if "hook" in f"{e.get('type')}/{e.get('subtype')}".lower()]
    if not init or not r or ev.index(init) >= ev.index(r):
        bad.append("stream lacks ordered init and result")
    if r.get("subtype") != "success" or r.get("is_error") is not False:
        bad.append("provider did not complete successfully")
    if init.get("model") != plan["model"]:
        bad.append(f"model {init.get('model')!r}")
    if init.get("claude_code_version") != plan["claude_version"]:
        bad.append(f"version {init.get('claude_code_version')!r}")
    if set(init.get("tools") or []) != set(tools["tools"]):
        bad.append("tool list differs from plan")
    if init.get("mcp_servers") != []:
        bad.append("mcp servers present")
    out = {"tokens": {k: measure.number(u.get(k), integer=True) for k in measure.TOKEN_KEYS},
           "est_cost_usd": r.get("total_cost_usd"), "duration_ms": r.get("duration_ms"),
           "turns": r.get("num_turns"), "tool_calls": len(calls),
           "repeated_operations": sum(c - 1 for c in Counter(calls.values()).values()),
           "advisories": sum("LAST7 advisory" in json.dumps(e) for e in hooks),
           "session_ok": r.get("subtype") == "success" and r.get("is_error") is False,
           "reply": str(r.get("result") or "")}
    return out, bad


def write_once(path, value):
    """Refuse to overwrite a recorded result (one attempt per arm)."""
    run.write_json(path, value, exclusive=True)


def delta(a, b):
    return None if a is None or b is None else round(b - a, 6)
