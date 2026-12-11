"""Reduce Claude Code events to numeric measurements without retaining raw data."""

import json
import os
import re
import math
from collections import Counter
from pathlib import Path, PurePosixPath, PureWindowsPath

TOOLS = ("Read", "Glob", "Grep", "Edit", "Write")
SETTINGS_REQUEST = "benchmark-settings"
BUILTIN_PLUGINS = {
    # cc-plugin-easel: bundled in the 2.1.311 binary itself and listed by the host from 2026-12-10 (host-side gating, same version string); init shows no extra tool or MCP server.
    # Added by amendment A1 (benchmarks/evidence/mission-14-3-3/amendment-A1.md); the path/source/errors checks are unchanged and experiments require an identical inventory in every session.
    "2.1.311": ("cc-plugin-agents-md", "cc-plugin-plugin-authoring", "cc-plugin-telemetry", "cc-plugin-easel"),
}
TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens",
              "cache_creation_input_tokens")
METRICS = {
    **{key: label for key, label in zip(TOKEN_KEYS, (
        "Uncached input tokens", "Output tokens", "Cache read tokens", "Cache write tokens"
    ))},
    "estimated_cost_usd": "Estimated session cost (USD)",
    "wall_seconds": "Session wall time (s)",
    "tool_calls": "Tool calls",
    "repeated_operations": "Repeated operations",
    "failed_operations": "Failed operations",
    "guard_calls": "Guard hook calls",
    "guard_seconds": "Summed Guard child time (s)",
    "guard_advisories": "Guard context outputs",
    "guard_context_bytes": "Guard context bytes (UTF-8)",
}


def number(value, *, integer=False):
    if type(value) is int and value >= 0:
        return value
    if not integer and type(value) is float and math.isfinite(value) and value >= 0:
        return value
    return None


def records(raw):
    """Return decoded object records and a flag indicating malformed input."""
    output = []
    malformed = False
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            event = None
        if isinstance(event, dict):
            output.append(event)
        else:
            malformed = True
    return output, malformed


def plugin_inventory(init, version):
    plugins = init.get("plugins")
    if not isinstance(plugins, list) or init.get("plugin_errors") or init.get("plugin_warnings"):
        return None
    names = []
    for plugin in plugins:
        name = plugin.get("name") if isinstance(plugin, dict) else None
        if (name not in BUILTIN_PLUGINS.get(version, ()) or plugin.get("path") != "builtin"
                or plugin.get("source") != f"{name}@builtin" or name in names):
            return None
        names.append(name)
    return sorted(names)


def init_meta(init):
    """Sanitized init facts for diagnosing protocol mismatches: names and flags only, no paths or content."""
    def item(plugin):
        return {key: plugin.get(key) for key in ("name", "source") if isinstance(plugin.get(key), str)} | {
            "builtin_path": plugin.get("path") == "builtin"} if isinstance(plugin, dict) else {"malformed": True}
    plugins = init.get("plugins")
    return {"plugins": [item(p) for p in plugins] if isinstance(plugins, list) else None,
            "plugin_errors": len(init.get("plugin_errors") or []),
            "plugin_warnings": len(init.get("plugin_warnings") or []),
            "tools": sorted(t for t in init.get("tools", []) if isinstance(t, str)),
            "mcp_servers": len(init.get("mcp_servers") or []),
            "additional_directories": len(init.get("additional_directories") or []),
            "claude_code_version": init.get("claude_code_version")}


def provider_metrics(raw, plan, project, expected_tools=TOOLS, expect_mcp=None):
    model, effort, version = (plan[key] for key in ("model", "effort", "claude_code_version"))
    events, malformed = records(raw)
    terminals = [event for event in events if event.get("type") == "result"]
    result = terminals[0] if len(terminals) == 1 else {}
    usage = result.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    metrics = {key: number(usage.get(key), integer=True) for key in TOKEN_KEYS}
    metrics["estimated_cost_usd"] = number(result.get("total_cost_usd"))

    starts = [event for event in events if event.get("type") == "system"
              and event.get("subtype") == "init"]
    init = starts[0] if len(starts) == 1 else {}
    tools = init.get("tools")
    per_model = result.get("modelUsage")
    replies = [event for event in events if event.get("type") == "control_response"
               and isinstance(event.get("response"), dict)
               and event["response"].get("request_id") == SETTINGS_REQUEST]
    reply = replies[0]["response"] if (len(replies) == 1 and init
                                     and events.index(replies[0]) < events.index(init)) else {}
    settings = reply.get("response")
    applied = settings.get("applied") if isinstance(settings, dict) else None
    applied = applied if reply.get("subtype") == "success" and isinstance(applied, dict) else {}
    session_id, cwd = init.get("session_id"), init.get("cwd")
    inventory = plugin_inventory(init, version)
    checks = {
        "stream_integrity": not malformed and bool(init) and bool(result)
        and events.index(init) < events.index(result),
        "model": init.get("model") == applied.get("model") == model
        and isinstance(per_model, dict) and set(per_model) == {model}
        and isinstance(per_model[model], dict) and bool(per_model[model]),
        "effort": applied.get("effort") == effort,
        "session": isinstance(session_id, str) and bool(session_id.strip())
        and result.get("session_id") == session_id
        and all(event.get("session_id", session_id) == session_id for event in events),
        "workspace": isinstance(cwd, str) and (PurePosixPath(cwd).is_absolute() or bool(PureWindowsPath(cwd).root))
        and Path(cwd).resolve() == Path(project).resolve() and init.get("additional_directories", []) == [],
        "version": init.get("claude_code_version") == version,
        "permission_mode": init.get("permissionMode") == "acceptEdits",
        "tools": isinstance(tools, list) and all(isinstance(tool, str) for tool in tools)
        and len(tools) == len(expected_tools) and set(tools) == set(expected_tools),
        "mcp": (init.get("mcp_servers") == [] if expect_mcp is None else
                [(x.get("name"), x.get("status")) for x in init.get("mcp_servers") or [] if isinstance(x, dict)] == [(expect_mcp, "connected")])
        and not init.get("mcp_server_errors"),
        "plugins": inventory is not None,
    }

    calls = {}
    finished = {}
    trace_ok = bool(result) and not malformed
    for event in events:
        if event.get("type") not in ("assistant", "user"):
            continue
        message = event.get("message")
        if event["type"] == "assistant":
            checks["model"] = checks["model"] and isinstance(message, dict) and message.get("model") == model
        blocks = message.get("content") if isinstance(message, dict) else None
        if not isinstance(blocks, list):
            continue
        for block in blocks:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and event["type"] == "assistant":
                identifier, tool, args = block.get("id"), block.get("name"), block.get("input")
                if not isinstance(identifier, str) or not isinstance(tool, str) or not isinstance(args, dict):
                    trace_ok = False
                    continue
                call = (tool, json.dumps(args, sort_keys=True))
                if identifier in calls and calls[identifier] != call:
                    trace_ok = False
                calls[identifier] = call
                checks["tools"] = checks["tools"] and tool in expected_tools
            if block.get("type") == "tool_result" and event["type"] == "user":
                identifier = block.get("tool_use_id")
                if isinstance(identifier, str):
                    failed = block.get("is_error") is True
                    finished[identifier] = finished.get(identifier, False) or failed

    denials = result.get("permission_denials")
    if isinstance(denials, list):
        for denial in denials:
            if isinstance(denial, dict):
                identifier = denial.get("tool_use_id")
                if isinstance(identifier, str):
                    finished[identifier] = True
                else:
                    trace_ok = False
    for identifier in finished:
        if identifier not in calls:
            trace_ok = False
    metrics["tool_calls"] = len(calls) if trace_ok else None
    repeats = sum(count - 1 for count in Counter(calls.values()).values())
    metrics["repeated_operations"] = repeats if trace_ok else None
    metrics["failed_operations"] = (
        sum(finished.values()) if trace_ok and calls.keys() <= finished.keys() else None
    )
    session_ok = result.get("subtype") == "success" and result.get("is_error") is False
    checks["stream_integrity"] = checks["stream_integrity"] and trace_ok
    return metrics, checks, inventory, session_ok


def guard_metrics(path, arm):
    """Read completed wrapper measurements. Return values and startup evidence."""
    zero = dict.fromkeys(("guard_calls", "guard_seconds", "guard_advisories",
                          "guard_context_bytes"), 0)
    if arm == "A":
        return zero, not path.exists()
    if not path.is_file():
        return dict.fromkeys(zero), False
    entries, malformed = records(path.read_bytes())
    valid = entries and not malformed and all(
        type(row.get("session_start")) is bool and type(row.get("guard_event")) is bool
        and number(row.get("seconds")) is not None
        and number(row.get("context_bytes"), integer=True) is not None
        and row.get("exit_code") == 0 for row in entries
    )
    if not valid:
        return dict.fromkeys(zero), False
    measurements = {
        "guard_calls": len(entries),
        "guard_seconds": sum(row["seconds"] for row in entries),
        "guard_advisories": sum(row["context_bytes"] > 0 for row in entries),
        "guard_context_bytes": sum(row["context_bytes"] for row in entries),
    }
    return measurements, any(row["session_start"] and row["guard_event"] for row in entries)


def reduction_evidence(events):
    """Counts only (no content): tool-result bytes, reduced or natively spilled results, reads that fetch a saved output."""
    uses, out = {}, {"tool_result_bytes": 0, "reduced_results": 0, "native_spills": 0, "recovery_reads": 0, "hook_starts": {}}
    for e in events:
        if e.get("type") == "system" and e.get("subtype") == "hook_started":
            k = f"{e.get('hook_event')}:{str(e.get('hook_name'))[:40]}"
            out["hook_starts"][k] = out["hook_starts"].get(k, 0) + 1
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        content = msg.get("content")
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                uses[b.get("id")] = b
                s = json.dumps(b.get("input", {}))
                out["recovery_reads"] += b.get("name") in ("Read", "Bash", "Grep") and ("runtime/spill" in s or "tool-results" in s)
            elif b.get("type") == "tool_result":
                c = b.get("content")
                t = c if isinstance(c, str) else json.dumps(c)
                out["tool_result_bytes"] += len(t.encode("utf-8", "replace"))
                out["reduced_results"] += "[LAST7 reduced successful output" in t
                out["native_spills"] += "Output too large" in t
    return out


def reduction_integrity(events, log_path, project):
    """Hashes and counts only. Ties together: the original output the hook received (wrapper log), the spill file,
    and the reduced text the model's stream actually contains. Critical lines are counted by the workload's own markers."""
    import hashlib
    from pathlib import Path
    from last7 import reduce
    rows = [json.loads(l)["orig"] for l in Path(log_path).read_text().splitlines() if l.strip().startswith("{") and '"orig"' in l] \
        if Path(log_path).is_file() else []
    spill = Path(project) / ".last7" / "runtime" / "spill"
    stream = []
    for e in events:
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        for b in msg.get("content") if isinstance(msg.get("content"), list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                c = b.get("content")
                t = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
                if "[LAST7 reduced successful output" in t:
                    stream.append(t)
    out = {"hook_outputs_seen": len(rows), "hook_reductions": sum("reduced_bytes" in r for r in rows), "stream_reduced_results": len(stream), "results": []}
    for r in (r for r in rows if "reduced_bytes" in r):
        f = spill / (r["sha256"][:24] + ".txt")
        item = {"orig_sha256": r["sha256"][:16], "orig_bytes": r["bytes"], "orig_lines": r["lines"], "spill_exists": f.is_file()}
        if f.is_file():
            data = f.read_bytes()
            item.update(spill_sha256=hashlib.sha256(data).hexdigest()[:16], spill_bytes=len(data), spill_lines=data.count(b"\n"),
                        recovered_identical=hashlib.sha256(data).hexdigest() == r["sha256"] and len(data) == r["bytes"] and data.count(b"\n") == r["lines"])
            def _view(t):  # the reference path in the notice is the harness-visible spelling of the spill path
                ref = t.rsplit("Full output: ", 1)[-1].split("]", 1)[0]
                return (lambda d: reduce.stamp(reduce.reduce(d, ref, 0), d))(data.decode("utf-8", "surrogateescape")) if ref.endswith(f.name) else None
            seen = next((t for t in stream if _view(t) and _view(t) in t), None)
            expected = _view(seen) if seen else ""
            item["model_facing_contains_expected_view"] = seen is not None
            if seen is not None:
                full = data.decode("utf-8", "surrogateescape")
                item.update(view_sha256=hashlib.sha256(expected.encode()).hexdigest()[:16], view_bytes=len(expected.encode()),
                            stream_result_bytes=len(seen.encode()),
                            warn_original=full.count("WARN "), warn_model_facing=seen.count("WARN "),
                            summary_model_facing=full.rstrip().split("\n")[-1] in seen or "audit complete:" in seen)
        out["results"].append(item)
    out["unmatched_stream_results"] = max(0, len(stream) - sum(bool(i.get("model_facing_contains_expected_view")) for i in out["results"]))
    return out


def delivered_sizes(events):
    """Privacy-safe: per tool call the tool name, a short command (Bash only) and the size in bytes of what the model received."""
    uses, out = {}, []
    for e in events:
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        for b in msg.get("content") if isinstance(msg.get("content"), list) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                uses[b.get("id")] = (b.get("name"), str(inp.get("command", ""))[:60] if b.get("name") == "Bash" else "")
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in uses:
                c = b.get("content")
                text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
                out.append({"tool": uses[b["tool_use_id"]][0], "cmd": uses[b["tool_use_id"]][1], "bytes": len(text.encode()), "error": b.get("is_error") is True})
    return out


def grade_answer(events, expected_ids):
    """Independent grading of the model's final message against an operator-held id list; stores only counts and the verdict."""
    import re
    if not expected_ids:
        return None
    final = next((e.get("result") for e in reversed(events) if e.get("type") == "result" and isinstance(e.get("result"), str)), "")
    given, want = set(re.findall(r"t-\d{4}", final)), set(expected_ids)
    return {"correct": given == want, "expected": len(want), "given": len(given), "missing": len(want - given), "extra": len(given - want)}


def gate_evidence(events):
    """Counts of harness-gate rejections seen by the model (tool results starting with the HARNESS-REJECT reason)."""
    n = 0
    for e in events:
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        for b in msg.get("content") if isinstance(msg.get("content"), list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                c = b.get("content")
                t = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
                n += "HARNESS-REJECT" in t
    return {"harness_rejections": n}


def trace(events):
    """Mission 14.1.2b: what the model saw of each `git diff` result (matched to its tool call by id) and what it did next; counts and sizes only.
    Optimizer-specific activation markers: LAST7 gateway/reducer notice, RTK's own trailer, or a host-persisted preview (neither optimizer)."""
    blocks = [b for e in events for b in ((e.get("message") or {}).get("content") if isinstance((e.get("message") or {}).get("content"), list) else [])
              if isinstance(b, dict)]
    uses = [b for b in blocks if b.get("type") == "tool_use"]
    cmd = {b.get("id"): str((b.get("input") or {}).get("command", "")) for b in uses if b.get("name") == "Bash"}
    diffs, other, errors = [], 0, []
    for b in blocks:
        if b.get("type") != "tool_result":
            continue
        c = b.get("content")
        t = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
        if b.get("is_error") and len(errors) < 6:   # sanitized: home paths masked, first 240 chars
            errors.append(t.replace(os.path.expanduser("~"), "~")[:240])
        if "git diff" in cmd.get(b.get("tool_use_id"), "") and not b.get("is_error"):
            diffs.append(t)
        other += "HARNESS-REJECT" in t
    first = next((i for i, b in enumerate(uses) if b.get("name") == "Bash"), len(uses))
    gw = [m for t in diffs for m in re.findall(r"\[LAST7 gateway: [^\]]*\]", t)]
    return {"diff_result_bytes": [len(t) for t in diffs], "last7_marker": any("[LAST7 reduced" in t for t in diffs),
            "gateway_lines": gw[:4], "gateway_marker": any("[LAST7 gateway: original" in g for g in gw), "gateway_fail_open": [g for g in gw if "delivered unmodified" in g][:2],
            "rtk_marker": any("no-compact" in t or "more changes truncated" in t or "rtk git diff" in t for t in diffs),
            "host_persisted_marker": any("persisted-output" in t.lower() or "output too large" in t.lower() or "saved to" in t.lower() for t in diffs),
            "tool_calls": len(uses), "bash_calls": sum(b.get("name") == "Bash" for b in uses), "reads_after_diff": sum(b.get("name") == "Read" for b in uses[first + 1:]),
            "reads_total": sum(b.get("name") == "Read" for b in uses), "harness_rejects": other, "errors": errors,
            "calls": [[b.get("name"), (str((b.get("input") or {}).get("command") or (b.get("input") or {}).get("pattern") or os.path.basename(str((b.get("input") or {}).get("file_path") or (b.get("input") or {}).get("path") or "")))[:120])]
                      for b in uses][:30]}   # harness-owned synthetic workloads only: names and clipped patterns, never file content
