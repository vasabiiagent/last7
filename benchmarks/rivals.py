"""Mission 12.4: session-local competitor adapters. Nothing here touches global settings or installs anything.

D1 RTK v1.3.0: NO-OP on the frozen workload (`rtk rewrite` has no rule for the commands), so no adapter exists and the arm is refused.
D2 Context Mode v2.2.12 (commit 5c27a9d7): hooks + one MCP server loaded only through this session's --settings / --mcp-config,
   state and caches redirected to a per-trial directory outside the workspace and hidden from the agent's file tools and sandbox.
"""
import json
import shlex
from pathlib import Path

CM_VERSION, CM_COMMIT = "2.2.12", "5c27a9d733b99c6bf13b3ecb467cd19214166d0b"
SERVER = "plugin_context-mode_context-mode"   # tool names then equal the ones the plugin's own hook notices tell the model to call
CM_TOOL_NAMES = ("ctx_execute", "ctx_batch", "ctx_index", "ctx_search", "ctx_resume", "ctx_stats", "ctx_doctor", "ctx_upgrade", "ctx_purge")
CM_TOOLS = tuple(f"mcp__{SERVER}__{t}" for t in CM_TOOL_NAMES)
NOOP = {"D1": "RTK v1.3.0 has no rewrite rule for `python3 check.py`/`python3 -m unittest`/`python3 replay.py` (rtk rewrite exits 1): NO-OP on those; it rewrites `cat <file>` to `rtk read <file>`"}
RTK_VERSION, RTK_SHA256 = "1.3.0", "f815ede4d19294150fb4d5cd6be337a2007ac621b8d3f669f5c9dce7996ef134"
RTK_BIN_SHA256 = "86e575f14dfe86a5c45a8128c8bd956a7160e9fd55b4b41aa682ee7d79c9664a"   # extracted `rtk` binary of the aarch64-apple-darwin archive; RTK_SHA256 above is the ARCHIVE (matches the release checksums.txt)
RTK_HOOK_SHA256 = "8e8df0b4dda639c8ef33d3e01e0bea22fc261832e6c7bc6378ffef65c8d8d0ac"   # hooks/claude/rtk-rewrite.sh at v1.3.0


def root(plan):
    return Path(plan["rival_root"]).resolve() / "context-mode" / "plugins" / "claude-code"


def state(project):
    return Path(project).resolve().parent / "cm-state"


_HOME_SECRETS = (".ssh", ".aws", ".gnupg", ".config", ".claude", ".claude.json", ".netrc", "Library/Keychains", ".npmrc", ".docker")


def profile(plan, project):
    """macOS sandbox-exec profile for every competitor process (hooks and MCP server): no network, no credential reads, writes only to
    its own state dir and temp. Written next to (not inside) the workspace."""
    home, s = str(Path.home()), state(project)
    s.mkdir(parents=True, exist_ok=True)
    reads = " ".join(f'(subpath "{home}/{p}")' for p in _HOME_SECRETS)
    text = (f'(version 1)(allow default)(deny network*)(deny file-read* {reads})(deny file-write*)'
            f'(allow file-write* (subpath "{s}") (subpath "/private/tmp") (subpath "/private/var/folders") (subpath "/dev"))\n')
    f = s.parent / "cm.sb"
    f.write_text(text)
    return f


def wrap(argv, plan, project):
    return ["sandbox-exec", "-f", str(profile(plan, project)), *argv]


def settings(cfg, plan, project):
    r, s = root(plan), state(project)
    hooks = json.loads((r / "hooks" / "claude-code.json").read_text())["hooks"]
    cfg["hooks"] = json.loads(json.dumps(hooks).replace("${CLAUDE_PLUGIN_ROOT}", str(r)))
    pre = shlex.join(wrap([], plan, project))
    for groups in cfg["hooks"].values():
        for g in groups:
            for h in g["hooks"]:
                h["command"] = pre + " " + h["command"]
    cfg["env"] = {"CONTEXT_MODE_DATA_DIR": str(s), "CLAUDE_PLUGIN_ROOT": str(r), "XDG_CACHE_HOME": str(s / "cache")}
    cfg["permissions"]["deny"] = sorted({*cfg["permissions"]["deny"], *(f"{t}({p}/**)" for p in (r, s) for t in ("Read", "Edit"))})
    fs = cfg.setdefault("sandbox", {}).setdefault("filesystem", {})
    fs["denyRead"] = [*fs.get("denyRead", []), str(r), str(s)]
    return cfg


def rtk_settings(cfg, plan, project):
    """D1: RTK's own PreToolUse rewrite hook (v1.3.0 script) from a pinned directory; state, DB and tee output redirected; never `rtk init`."""
    import os
    base, s = Path(plan["rival_root"]).resolve() / "rtk", state(project)
    env = {"PATH": f"{base}:{os.environ.get('PATH', '/usr/bin:/bin')}", "RTK_DB_PATH": str(s / "rtk.db"), "RTK_TELEMETRY_DISABLED": "1",
           "RTK_TEE_DIR": str(s / "tee"), "RTK_AUDIT_DIR": str(s / "audit"), "XDG_CACHE_HOME": str(s / "cache"), "RTK_HOOK_AUDIT": "1"}
    cmd = shlex.join([*wrap([], plan, project), "env", *(f"{k}={v}" for k, v in env.items()), "bash", str(base / "rtk-rewrite.sh")])
    cfg["hooks"] = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": cmd, "timeout": 10}]}]}
    cfg["env"] = env
    cfg["permissions"]["deny"] = sorted({*cfg["permissions"]["deny"], *(f"{t}({p}/**)" for p in (base, s) for t in ("Read", "Edit"))})
    for d in ("tee", "audit", "cache"):
        (s / d).mkdir(parents=True, exist_ok=True)
    fs = cfg.setdefault("sandbox", {}).setdefault("filesystem", {})
    # the rewritten command runs inside the Bash sandbox and must execute the binary and write its own state: no OS-level read deny here
    # (Mission 14.1.2); the file tools stay denied by the permission rules above and only the pinned command is admitted by the gate
    fs["allowWrite"] = [*fs.get("allowWrite", []), str(s)]
    return cfg


def mcp_config(plan, project):
    r, s = root(plan), state(project)
    return json.dumps({"mcpServers": {SERVER: {"command": "sandbox-exec", "args": [*wrap([], plan, project)[1:], "node", str(r / "server.mjs"), "--agent", "claude-code"],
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


def verify_competitors(rival_root, archive_dir=None):
    """Integrity gate: pinned RTK archive (== release checksums.txt), extracted binary, hook script, and Context Mode commit. Raises on any mismatch."""
    import hashlib
    import subprocess
    h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
    r = Path(rival_root).resolve()
    a = Path(archive_dir).resolve() if archive_dir else r / "rtk"
    out = {"rtk_binary": h(r / "rtk" / "rtk") == RTK_BIN_SHA256, "rtk_hook": h(r / "rtk" / "rtk-rewrite.sh") == RTK_HOOK_SHA256,
           "context_mode_commit": subprocess.run(["git", "-C", str(r / "context-mode"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() == CM_COMMIT}
    if (a / "rtk-aarch64-apple-darwin.tar.gz").is_file() and (a / "checksums.txt").is_file():
        out["rtk_archive"] = h(a / "rtk-aarch64-apple-darwin.tar.gz") == RTK_SHA256 and f"{RTK_SHA256}  rtk-aarch64-apple-darwin.tar.gz" in (a / "checksums.txt").read_text()
    if not all(out.values()):
        raise ValueError(f"competitor integrity failure: {out}")
    return out
