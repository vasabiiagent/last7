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
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import live, run as harness

PROMPT = ("Use the Read tool on a.py, then use the Read tool on a.py once more, then answer in one line. "
          "If you see any text beginning 'LAST7 advisory', quote the decision word in capitals "
          "in your answer; otherwise answer NONE.")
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
        if not isinstance(ev, dict):
            continue
        text = str(ev.get("output", ""))
        kind = f"{ev.get('type')}/{ev.get('subtype')}".lower()
        if "hook" in kind and "LAST7 advisory" in text and emitted is None:
            m = re.search(r"LAST7 advisory \((\w+)\)", text)
            emitted = m.group(1) if m else "?"
        if ev.get("type") == "result":
            reply = str(ev.get("result") or "")
    if emitted is None:
        return {"verdict": "NOT_EMITTED"}
    quoted = emitted in DECISIONS and reply.strip() == emitted
    return {"verdict": "DELIVERED_TO_MODEL" if quoted else "EMITTED", "decision": emitted}


def run(model, version, budget, turns):
    plan = {**live.LIMITS, "model": model, "claude_version": version, "budget_usd": budget,
            "max_turns": turns, "tools": ["Read"]}
    with tempfile.TemporaryDirectory() as d:
        suite = Path(d).resolve()
        work = suite / "workspace"
        work.mkdir()
        (work / "a.py").write_text("print('hello')\n", encoding="utf-8")
        env = harness.environment()
        p = live.protocol(plan)
        exe = harness.preflight(p, work, env)
        log, config = suite / "hook.jsonl", suite / "settings.json"
        harness.write_json(config, harness.settings("B", log, optimize=True))
        command = harness.claude_command(exe, p, config, plan["tools"])
        raw, code, status, _ = harness.collect(command, work, env, 180, input_bytes=harness.claude_input(PROMPT))
        summary, checks, _ = live.measure_session(raw, plan, work, guard=True)
        _, guard_ok = harness.measure.guard_metrics(log, "B")
        failed = [n for n, ok in (("exit_code", code == 0), ("status", status == "complete"),
                                  ("session_ok", bool(summary["session_ok"])), ("guard_log", bool(guard_ok)))
                  if not ok] + [f"check:{k}" for k, v in checks.items() if not v]
        if failed:
            kept = Path(tempfile.mkdtemp(prefix="last7-delivery-")) / "stream.jsonl"
            kept.write_bytes(raw)
            raise Mismatch(f"delivery probe failed protocol validation: {', '.join(failed)} "
                           f"(exit={code}, status={status}; raw stream kept at {kept})")
        return parse(raw.decode("utf-8").splitlines())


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
