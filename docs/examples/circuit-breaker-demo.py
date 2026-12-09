"""Controlled offline demonstration of the opt-in circuit breaker (about 1 second, no network).

Run from a checkout:  python3 docs/examples/circuit-breaker-demo.py

This drives LAST7's real hook code with synthetic hook payloads in a temporary directory. It is NOT a
live agent session and measures no savings: it only shows what the hook decides for a fixed scenario.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from last7 import guard  # noqa: E402

T0 = 1_800_000_000
CMD = {"command": "python3 -m unittest test_ledger"}


def hook(root, event, now, *, fail=False, tool="Bash", tin=CMD):
    name = event if not fail else "PostToolUseFailure"
    payload = {"session_id": "demo", "hook_event_name": name, "cwd": str(root),
               "tool_name": tool, "tool_input": tin}
    return guard.handle_hook(json.dumps(payload), observe_only=event == "PostToolUse", now=now)


def verdict(out):
    if not out:
        return "PROCEED (no output)"
    data = json.loads(out)["hookSpecificOutput"]
    if "permissionDecision" in data:
        return data["permissionDecision"].upper() + ": " + data.get("permissionDecisionReason", "")[:110]
    return "ADVISE (does not block): " + data.get("additionalContext", "")[:90]


def main():
    print("CONTROLLED DEMONSTRATION: synthetic fixture, real hook code, no model, no savings measured\n")
    with tempfile.TemporaryDirectory(prefix="last7-demo-") as temp:
        root = Path(temp)
        for i in range(3):
            hook(root, "PostToolUse", T0 + i, fail=True)
        print("3 identical failed commands, nothing changed since")
        print("  advisory mode (default):", verdict(hook(root, "PreToolUse", T0 + 10)))
        guard.set_intervene(root, on=True)
        print("  active mode (opt-in)   :", verdict(hook(root, "PreToolUse", T0 + 20)))
        print("  retry after one denial :", verdict(hook(root, "PreToolUse", T0 + 40)))
        hook(root, "PostToolUse", T0 + 50, tool="Write", tin={"file_path": "ledger.py"})
        print("  after an edit          :", verdict(hook(root, "PreToolUse", T0 + 60)))
    print("\nActive intervention is opt-in and experimental. Only fixture behaviour is shown here.")


if __name__ == "__main__":
    main()
