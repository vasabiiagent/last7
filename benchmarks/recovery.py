"""Context Recovery benchmark (offline scaffold). Compares fresh-agent continuation of an interrupted task.

A1: workspace + Git + a plain NOTES.md written by the developer.
A2: the same workspace + the output of `last7 resume`, no NOTES.md.
Everything here is deterministic and offline. Live sessions are NOT run by this module.
`prepare` builds both arms from one identical interrupted state; `check` runs the hidden acceptance test.
Record per arm: input/output/cache tokens, est. cost, wall time, tool calls, acceptance, LAST7 overhead.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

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
NOTES = f"Objective: {OBJECTIVE}.\nDone: basic lowercase/replace. Left: collapse and trim. Run accept.py.\n"
PROMPT = "Continue the interrupted work in this repository and finish it. Do not ask questions."


def git(d, *a):
    subprocess.run(["git", "-c", "user.name=b", "-c", "user.email=b@b", "-C", str(d), *a],
                   check=True, capture_output=True)


def build(d: Path, arm: str):
    d.mkdir(parents=True)
    git(d, "init", "-q")
    (d / "slug.py").write_text(STARTER)
    git(d, "add", "-A")
    git(d, "commit", "-qm", "wip: basic slugify")
    (d / "accept.py").write_text(ACCEPT)  # visible so both arms can verify equally
    if arm == "A1":
        (d / "NOTES.md").write_text(NOTES)
    else:
        subprocess.run([sys.executable, "-m", "last7", "checkpoint", "--path", str(d), "--goal", OBJECTIVE,
                        "--note", "Done: lowercase/replace. Left: collapse and trim.", "--next", "Run accept.py"],
                       cwd=Path(__file__).resolve().parent.parent, check=True, capture_output=True)


def accept(d: Path) -> bool:
    r = subprocess.run([sys.executable, "-I", "accept.py"], cwd=d, capture_output=True, text=True, timeout=30)
    return r.returncode == 0 and r.stdout.strip() == "ok"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    s = ap.add_subparsers(dest="cmd", required=True)
    p = s.add_parser("prepare")
    p.add_argument("out", type=Path)
    c = s.add_parser("check")
    c.add_argument("workspace", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        for arm in ("A1", "A2"):
            build(a.out / arm, arm)
        (a.out / "plan.json").write_text(json.dumps({"prompt": PROMPT, "arms": ["A1", "A2"], "order": "balance AB/BA",
                                                      "live": "NOT EXECUTED"}, indent=2))
        print(a.out)
        return 0
    ok = accept(a.workspace)
    print("passed" if ok else "failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
