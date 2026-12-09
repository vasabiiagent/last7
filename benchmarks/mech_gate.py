"""Harness-owned PreToolUse gate for the controlled circuit-breaker test (not part of LAST7).

Allows only the exact standalone command and denies anything else with a HARNESS-REJECT reason, so a harness
rejection is distinguishable from a LAST7 intervention (reason prefix "LAST7 circuit breaker").
"""
import json
import sys

EXACT = "python3 probe.py"


def decide(payload):
    cmd = (payload.get("tool_input") or {}).get("command")
    if payload.get("hook_event_name") != "PreToolUse" or cmd == EXACT:
        return ""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": f"HARNESS-REJECT: only the exact command `{EXACT}` is allowed"}})


if __name__ == "__main__":
    try:
        sys.stdout.write(decide(json.loads(sys.stdin.read() or "{}")))
    except ValueError:
        pass
