"""Mission 12.4: session-local competitor adapters. Nothing here touches global settings or installs anything.

D1 RTK v1.3.0: NO-OP on the frozen workload (`rtk rewrite` has no rule for the commands), so no adapter exists and the arm is refused.
D2 Context Mode v2.2.12 (commit 5c27a9d7): hooks + one MCP server loaded only through this session's --settings / --mcp-config,
   state and caches redirected to a per-trial directory outside the workspace and hidden from the agent's file tools and sandbox.
"""
import json
from pathlib import Path

CM_VERSION, CM_COMMIT = "2.2.12", "5c27a9d733b99c6bf13b3ecb467cd19214166d0b"
SERVER = "plugin_context-mode_context-mode"   # tool names then equal the ones the plugin's own hook notices tell the model to call
CM_TOOL_NAMES = ("ctx_execute", "ctx_batch", "ctx_index", "ctx_search", "ctx_resume", "ctx_stats", "ctx_doctor", "ctx_upgrade", "ctx_purge")
CM_TOOLS = tuple(f"mcp__{SERVER}__{t}" for t in CM_TOOL_NAMES)
NOOP = {"D1": "RTK v1.3.0 has no rewrite rule for the workload's Bash commands (rtk rewrite exits 1): NO-OP, not run"}


def root(plan):
    return Path(plan["rival_root"]).resolve() / "context-mode" / "plugins" / "claude-code"


def state(project):
    return Path(project).resolve().parent / "cm-state"


def settings(cfg, plan, project):
    r, s = root(plan), state(project)
    hooks = json.loads((r / "hooks" / "claude-code.json").read_text())["hooks"]
    cfg["hooks"] = json.loads(json.dumps(hooks).replace("${CLAUDE_PLUGIN_ROOT}", str(r)))
    cfg["env"] = {"CONTEXT_MODE_DATA_DIR": str(s), "CLAUDE_PLUGIN_ROOT": str(r), "XDG_CACHE_HOME": str(s / "cache")}
    cfg["permissions"]["deny"] = sorted({*cfg["permissions"]["deny"], *(f"{t}({p}/**)" for p in (r, s) for t in ("Read", "Edit"))})
    fs = cfg.setdefault("sandbox", {}).setdefault("filesystem", {})
    fs["denyRead"] = [*fs.get("denyRead", []), str(r), str(s)]
    return cfg


def mcp_config(plan, project):
    r, s = root(plan), state(project)
    return json.dumps({"mcpServers": {SERVER: {"command": "node", "args": [str(r / "server.mjs"), "--agent", "claude-code"],
                                               "env": {"CONTEXT_MODE_DATA_DIR": str(s), "CLAUDE_PLUGIN_ROOT": str(r), "XDG_CACHE_HOME": str(s / "cache")}}}})


def evidence(events):
    """Counts only: reduced results ('Cut, N B' notices) and the model's calls into the competitor's tools."""
    cuts = calls = 0
    for e in events:
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        for b in msg.get("content") if isinstance(msg.get("content"), list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and str(b.get("name", "")).startswith(f"mcp__{SERVER}__"):
                calls += 1
            if isinstance(b, dict) and b.get("type") == "tool_result":
                c = b.get("content")
                t = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c if isinstance(x, dict)) if isinstance(c, list) else ""
                cuts += t.lstrip().startswith("Ran ") and "Cut, " in t or t.startswith("Cut, ")
    return {"cut_results": int(cuts), "competitor_tool_calls": calls}
