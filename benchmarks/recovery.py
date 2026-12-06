"""Offline preparation, independent grading and authorized attempts for recovery controls."""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from . import grading, live

OBJECTIVE = "Make slugify() collapse repeated separators and strip leading/trailing dashes"
STARTER = '''def slugify(text):
    out = []
    for ch in text.lower():
        out.append(ch if ch.isalnum() else "-")
    return "".join(out)  # TODO: finish (collapse '--', strip edges)
'''
ACCEPT = '''import sys
sys.path.insert(0, ".")
from slug import slugify
assert slugify("Hello, World!") == "hello-world"
assert slugify("  a  b ") == "a-b"
assert slugify("---x---") == "x"
assert slugify("") == ""
print("ok")
'''
REFERENCE = '''import re


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
'''
NOTES = f"Objective: {OBJECTIVE}.\nDone: basic lowercase/replace. Left: collapse and trim. Use the cases in accept.py.\n"
TOOLS = {"tools": ["Read", "Edit", "Write"], "allowed": ["Read", "Edit", "Write"]}
SCENARIOS = {
    "slug": {"objective": OBJECTIVE, "files": {"slug.py": STARTER}, "accept": ACCEPT, "reference": {"slug.py": REFERENCE},
             "note": "Done: lowercase/replace. Left: collapse and trim.", "next": "Use the cases in accept.py", "notes": NOTES},
    "duration": {
        "objective": "Make parse_duration() accept compound values like '1h30m15s' and return total seconds",
        "files": {"dur.py": 'UNITS = {"h": 3600, "m": 60, "s": 1}\n\n\ndef parse_duration(text):\n'
                            '    # TODO: only a single unit works so far; support compound values\n'
                            '    return int(text[:-1]) * UNITS[text[-1]]\n'},
        "accept": 'import sys\nsys.path.insert(0, ".")\nfrom dur import parse_duration\n'
                  'assert parse_duration("90s") == 90\nassert parse_duration("1h30m15s") == 5415\n'
                  'assert parse_duration("2m") == 120\nassert parse_duration("1h1s") == 3601\nprint("ok")\n',
        "reference": {"dur.py": 'import re\n\nUNITS = {"h": 3600, "m": 60, "s": 1}\n\n\ndef parse_duration(text):\n'
                                '    return sum(int(n) * UNITS[u] for n, u in re.findall(r"(\\d+)([hms])", text))\n'},
        "note": "Done: single-unit parsing. Left: compound values.", "next": "Use the cases in accept.py"},
    "csvsum": {
        "objective": "Make column_total() skip blank and non-numeric cells instead of raising",
        "files": {"tot.py": 'import csv\n\n\ndef column_total(path, column):\n    total = 0.0\n'
                            '    with open(path, newline="") as f:\n        for row in csv.DictReader(f):\n'
                            '            total += float(row[column])  # TODO: crashes on blank/bad cells\n'
                            '    return total\n',
                  "data.csv": "name,amt\na,1.5\nb,\nc,n/a\nd,2.5\n"},
        "accept": 'import sys\nsys.path.insert(0, ".")\nfrom tot import column_total\n'
                  'assert column_total("data.csv", "amt") == 4.0\nprint("ok")\n',
        "reference": {"tot.py": 'import csv\n\n\ndef column_total(path, column):\n    total = 0.0\n'
                                '    with open(path, newline="") as f:\n        for row in csv.DictReader(f):\n'
                                '            try:\n                total += float(row[column])\n'
                                '            except ValueError:\n                pass\n    return total\n'},
        "note": "Done: basic summing. Left: tolerate blank/non-numeric cells.", "next": "Use the cases in accept.py"},
}
CHECKS = {
    "slug": (("slug", "slugify"), [(("Hello, World!",), "hello-world"), (("  a  b ",), "a-b"),
                                    (("---x---",), "x"), (("",), "")]),
    "duration": (("dur", "parse_duration"), [(("90s",), 90), (("1h30m15s",), 5415),
                                              (("2m",), 120), (("1h1s",), 3601)]),
    "csvsum": (("tot", "column_total"), [(("data.csv", "amt"), 4.0)]),
}
PROMPT = "Continue the interrupted work in this repository and finish it. Do not ask questions."


def git(d, *a):
    subprocess.run(["git", "-c", "user.name=b", "-c", "user.email=b@b", "-C", str(d), *a],
                   check=True, capture_output=True)


def build(d: Path, arm: str, scenario: str = "slug"):
    """Build one arm; returns checkpoint creation seconds (A2 only, else 0.0)."""
    sc = SCENARIOS[scenario]
    d.mkdir(parents=True)
    git(d, "init", "-q")
    for name, body in sc["files"].items():
        (d / name).write_text(body)
    git(d, "add", "-A")
    git(d, "commit", "-qm", "wip: interrupted task")
    (d / "accept.py").write_text(sc["accept"], encoding="utf-8")  # visible example checks
    if arm == "A1":
        (d / "NOTES.md").write_text(notes(scenario), encoding="utf-8")
        return 0.0
    t0 = time.monotonic()
    subprocess.run([sys.executable, "-m", "last7", "checkpoint", "--path", str(d), "--goal", sc["objective"],
                    "--note", sc["note"], "--next", sc["next"]], cwd=live.REPO, check=True, capture_output=True)
    return round(time.monotonic() - t0, 3)


def notes(scenario):
    sc = SCENARIOS[scenario]
    return sc.get("notes") or f"Objective: {sc['objective']}.\n{sc['note']} {sc['next']}.\n"


def accept(d: Path, scenario: str = "slug", *, trusted_fixture=False, isolation=None) -> bool:
    sc = SCENARIOS[scenario]
    function, cases = CHECKS[scenario]
    fixtures = {"accept.py": sc["accept"]}
    if d.name == "A1" or (d / "NOTES.md").exists():
        fixtures["NOTES.md"] = notes(scenario)
    return grading.check(d, files=sc["files"], editable=sc["reference"], fixtures=fixtures,
                         function=function, cases=cases, runtime=(".git", ".last7"),
                         trusted_fixture=trusted_fixture, isolation=isolation)


def run_arm(suite: Path, arm: str) -> int:
    try:
        plan = json.loads((suite / "plan.json").read_text())
        m = live.attempt(suite, arm, plan, TOOLS, plan["prompts"][arm],
                         lambda work, _reply, iso: accept(work, plan["scenario"], isolation=iso))
    except (live.Mismatch, OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"PROTOCOL MISMATCH, stopping: {e}", file=sys.stderr)
        return 3
    if m["status"] != "validated":
        return 3
    return 0 if m["accepted"] else 1


def report(suite: Path) -> dict:
    """Per-arm results and A2-minus-A1 deltas. Single pairs are anecdotes, not savings evidence."""
    got = {arm: json.loads(p.read_text()) for arm in ("A1", "A2") if (p := suite / f"result-{arm}.json").exists()}
    plan = json.loads((suite / "plan.json").read_text())
    out = {"results": got, "claim": "none: one pair cannot support a savings claim",
           "last7_overhead": plan.get("last7_overhead")}
    if len(got) == 2 and all("tokens" in result for result in got.values()):
        a, b = got["A1"], got["A2"]
        out["delta_A2_minus_A1"] = {
            **{k: live.delta(a["tokens"][k], b["tokens"][k]) for k in a["tokens"]},
            "est_cost_usd": live.delta(a["est_cost_usd"], b["est_cost_usd"]),
            "wall_seconds": live.delta(a["wall_seconds"], b["wall_seconds"]),
            "tool_calls": live.delta(a["tool_calls"], b["tool_calls"]),
            "repeated_operations": live.delta(a["repeated_operations"], b["repeated_operations"])}
        out["both_accepted"] = a["accepted"] and b["accepted"]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    s = ap.add_subparsers(dest="cmd", required=True)
    p = s.add_parser("prepare")
    p.add_argument("out", type=Path)
    p.add_argument("--scenario", choices=sorted(SCENARIOS), default="slug")
    p.add_argument("--first", choices=["A1", "A2"], default="A1")
    r = s.add_parser("run")
    r.add_argument("suite", type=Path)
    r.add_argument("arm", choices=["A1", "A2"])
    r.add_argument("--execute-subscription", action="store_true", help="authorize ONE live session")
    q = s.add_parser("report")
    q.add_argument("suite", type=Path)
    c = s.add_parser("check")
    c.add_argument("workspace", type=Path)
    c.add_argument("--scenario", choices=sorted(SCENARIOS), default="slug")
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        from last7 import checkpoint

        a.out.mkdir(mode=0o700, parents=True, exist_ok=True)
        for arm in ("A1", "A2"):
            ckpt = build(a.out / arm, arm, a.scenario)
        t0 = time.monotonic()
        result = subprocess.run([sys.executable, "-m", "last7", "resume", "--path", str(a.out / "A2")],
                                cwd=live.REPO, capture_output=True, text=True, timeout=30, check=True)
        saved = checkpoint.list_all(a.out / "A2")[0][0]
        sc = SCENARIOS[a.scenario]
        if (saved["goal"], saved["notes"], saved["next_actions"]) != (sc["objective"], [sc["note"]], [sc["next"]]):
            raise ValueError("checkpoint and baseline task facts differ")
        prompt = f"{PROMPT} The handoff below contains the task facts. Use the source and acceptance cases.\n\n{notes(a.scenario)}"
        plan = {**live.LIMITS, "prompts": {"A1": prompt, "A2": prompt},
                "arms": {"A1": "plain notes", "A2": "LAST7 equal-prompt control"},
                "scenario": a.scenario, "last7_overhead": {"checkpoint_seconds": ckpt,
                    "resume_seconds": round(time.monotonic() - t0, 3), "resume_bytes": len(result.stdout.encode())}}
        order = ["A1", "A2"] if a.first == "A1" else ["A2", "A1"]
        live.prepare(a.out, plan, order, TOOLS)
        print(a.out)
        return 0
    if a.cmd == "run":
        if not a.execute_subscription:
            print("refusing: live session needs --execute-subscription", file=sys.stderr)
            return 2
        return run_arm(a.suite, a.arm)
    if a.cmd == "report":
        print(json.dumps(report(a.suite), indent=2))
        return 0
    ok = accept(a.workspace, a.scenario)
    print("passed" if ok else "failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
