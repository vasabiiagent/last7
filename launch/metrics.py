"""Snapshot GitHub traffic via the authenticated `gh` CLI (needs push access). Appends to launch/traffic.jsonl.
GitHub keeps only 14 days, so run it regularly. Views are not people; clones are not installs; stars are not revenue."""
import json
import subprocess
import sys
import time

REPO = "vasabiiagent/last7"


def get(path):
    r = subprocess.run(["gh", "api", f"repos/{REPO}/{path}"], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else "unknown"


snap = {"t": int(time.time()), "views": get("traffic/views"), "clones": get("traffic/clones"),
        "referrers": get("traffic/popular/referrers"), "repo": get("")}
if isinstance(snap["repo"], dict):
    snap["repo"] = {k: snap["repo"].get(k) for k in ("stargazers_count", "forks_count", "open_issues_count")}
with open("launch/traffic.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps(snap) + "\n")
print("saved", file=sys.stderr)
