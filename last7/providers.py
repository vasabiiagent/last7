"""Provider capability matrix and event normalization.

Statuses are honest labels, not aspirations:
VERIFIED LIVE (observed on the installed agent), TESTED WITH FIXTURES, EXPERIMENTAL,
UNSUPPORTED, NOT AVAILABLE (agent not installed here).
"""
import re
import shutil
import subprocess
from typing import Optional

VL, TF, EX, UN = "VERIFIED LIVE", "TESTED WITH FIXTURES", "EXPERIMENTAL", "UNSUPPORTED"

# feature -> status, per provider. Only claims backed by evidence in docs/COMPATIBILITY.md.
MATRIX = {
    "claude": {"post_tool_observe": TF, "pre_tool_advisory": TF, "context_reset_events": TF,
               "statusline_usage": TF, "checkpoint_handoff": TF, "project_local_install": TF,
               "tool_blocking": UN, "result_substitution": UN},
    "codex": {"post_tool_observe": EX, "pre_tool_advisory": EX, "context_reset_events": EX,
              "statusline_usage": UN, "checkpoint_handoff": TF, "project_local_install": UN,
              "tool_blocking": UN, "result_substitution": UN},
    "cursor": {"post_tool_observe": UN, "pre_tool_advisory": UN, "context_reset_events": UN,
               "statusline_usage": UN, "checkpoint_handoff": TF, "project_local_install": UN,
               "tool_blocking": UN, "result_substitution": UN},
}
EXECUTABLES = {"claude": ("claude",), "codex": ("codex",), "cursor": ("cursor-agent", "cursor")}
# Provider tool names -> LAST7 kinds. Codex names are NOT verified live; unknown names map to "other".
TOOL_KINDS = {
    "codex": {"shell": "exec", "local_shell": "exec", "exec_command": "exec", "Bash": "exec",
              "apply_patch": "write", "Read": "read", "read_file": "read"},
}


def detect(timeout: float = 3.0) -> dict:
    """Which agents are installed, and their reported version (None when unknown). CLI-only; hooks never call this."""
    out = {}
    for name, exes in EXECUTABLES.items():
        path = next((p for p in (shutil.which(e) for e in exes) if p), None)
        version = None
        if path:
            try:
                r = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=timeout)
                m = re.search(r"\d+\.\d+(?:\.\d+)?", r.stdout or "")
                version = m.group(0) if m else None
            except (OSError, subprocess.SubprocessError):
                pass
        out[name] = {"installed": bool(path), "version": version,
                     "status": "NOT AVAILABLE" if not path else None}
    return out


def normalize(provider: str, payload: dict) -> Optional[dict]:
    """Map a provider hook payload to the Claude-shaped payload LAST7 consumes, or None if unusable."""
    if not isinstance(payload, dict):
        return None
    if provider == "claude":
        return payload
    if provider == "codex":
        sid, name = payload.get("session_id"), payload.get("hook_event_name")
        if not isinstance(sid, str) or not isinstance(name, str):
            return None
        out = dict(payload)
        tool = payload.get("tool_name")
        if isinstance(tool, str):
            kind = TOOL_KINDS["codex"].get(tool)
            out["tool_name"] = {"exec": "Bash", "write": "Write", "read": "Read"}.get(kind, tool)
        return out
    return None  # cursor: no verified contract
