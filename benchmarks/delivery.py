"""Verify that a LAST7 PreToolUse advisory is delivered to Claude Code and reaches the model.

Offline: `parse` scores a recorded stream. Live: `run --execute-subscription` makes ONE small
Claude session (paid subscription usage). Verdicts:
  NOT_EMITTED         no advisory text in any hook event
  EMITTED             hook output observed in the client stream; model receipt NOT proven
  DELIVERED_TO_MODEL  the model's reply quoted the decision word (a canary), so it saw the text
Stops (exit 3) on protocol mismatch: wrong version, unsupported sign-in, or no stream result.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROMPT = ("Use the Read tool on a.py, then use the Read tool on a.py once more, then answer in one line. "
          "If you see any text beginning 'LAST7 advisory', quote the decision word in capitals "
          "(e.g. REUSE_SUGGESTED) in your answer; otherwise answer NONE.")
DECISIONS = ("REUSE_SUGGESTED", "NARROW_SCOPE_SUGGESTED", "CHANGE_APPROACH_SUGGESTED", "ADVISE")


class Mismatch(Exception):
    pass


def parse(lines):
    emitted, reply = None, ""
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        text = json.dumps(ev)
        kind = f"{ev.get('type')}/{ev.get('subtype')}".lower()
        if "hook" in kind and "LAST7 advisory" in text and emitted is None:
            m = re.search(r"LAST7 advisory \((\w+)\)", text)
            emitted = m.group(1) if m else "?"
        if ev.get("type") == "result":
            reply = str(ev.get("result") or "")
    if emitted is None:
        return {"verdict": "NOT_EMITTED"}
    quoted = any(d in reply for d in DECISIONS)
    return {"verdict": "DELIVERED_TO_MODEL" if quoted else "EMITTED", "decision": emitted}


def run(model, version, budget, turns):
    exe = shutil.which("claude")
    v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15).stdout
    if not v.startswith(version + " "):
        raise Mismatch(f"Claude Code version {v.strip()!r} != {version}")
    info = json.loads(subprocess.run([exe, "auth", "status", "--json"], capture_output=True, text=True,
                                     timeout=15).stdout or "{}")
    if not (info.get("loggedIn") and info.get("authMethod") == "claude.ai" and info.get("apiProvider") == "firstParty"):
        raise Mismatch("a first-party subscription sign-in is required")
    repo = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as d:
        Path(d, "a.py").write_text("print('hello')\n")
        subprocess.run([sys.executable, "-m", "last7", "guard", "install", "--claude", "--optimize",
                        "--yes", "--path", d], cwd=repo, check=True, capture_output=True)
        p = subprocess.run([exe, "--print", "--verbose", "--output-format", "stream-json", "--include-hook-events",
                            "--tools", "Read", "--allowedTools", "Read", "--no-session-persistence",
                            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--model", model,
                            "--max-turns", str(turns), "--max-budget-usd", str(budget), PROMPT],
                           cwd=d, capture_output=True, text=True, timeout=180,
                           env={**{k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"},
                                "PYTHONPATH": str(repo)})  # hooks run `python -m last7` from the temp project
    lines = p.stdout.splitlines()
    if not any('"type":"result"' in l.replace(" ", "") for l in lines):
        raise Mismatch("no result record in the stream")
    return parse(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--execute-subscription", action="store_true", help="authorize ONE live session")
    ap.add_argument("--model", default="claude-sonnet-4-6")
    ap.add_argument("--claude-version", default="2.1.311")
    ap.add_argument("--budget-usd", type=float, default=0.15)
    ap.add_argument("--max-turns", type=int, default=4)
    a = ap.parse_args(argv)
    if not a.execute_subscription:
        print("refusing: live session needs --execute-subscription", file=sys.stderr)
        return 2
    try:
        print(json.dumps(run(a.model, a.claude_version, a.budget_usd, a.max_turns)))
        return 0
    except (Mismatch, OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"PROTOCOL MISMATCH, stopping: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
