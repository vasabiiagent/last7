"""Read-only Git inspection. Never modifies the repository."""
import os
import subprocess
from pathlib import Path
from typing import Optional

from . import privacy

TIMEOUT = 10


def run(root: Path, *args: str) -> Optional[str]:
    """Run a git command; return stdout, or None on any failure."""
    cmd = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), *args]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, encoding="utf-8", errors="replace",
            timeout=TIMEOUT, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def list_files(root: Path) -> Optional[list]:
    """Tracked + untracked files that Git does not ignore, or None."""
    out = run(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if out is None:
        return None
    return sorted({p for p in out.split("\0") if p})


def collect(root: Path) -> Optional[dict]:
    """Summarize Git state, or None if Git is missing / not a repository."""
    if (run(root, "rev-parse", "--is-inside-work-tree") or "").strip() != "true":
        return None
    branch = (run(root, "symbolic-ref", "--short", "-q", "HEAD") or "").strip()
    commit = (run(root, "rev-parse", "--short", "HEAD") or "").strip() or None
    recent = (run(root, "log", "-n", "5", "--format=%h") or "").split()

    cats = {"staged": [], "modified": [], "added": [], "deleted": [], "untracked": []}
    hidden = 0
    status = run(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    entries = (status or "").split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        xy, path = entry[:2], entry[3:]
        if xy[0] in "RC":
            i += 1  # skip the original-path token
        if privacy.is_sensitive_path(path):
            hidden += 1
            continue
        if xy == "??":
            cats["untracked"].append(path)
            continue
        if xy[0] not in " ?!":
            cats["staged"].append(path)
        if "A" in xy:
            cats["added"].append(path)
        if "D" in xy:
            cats["deleted"].append(path)
        if "M" in xy or xy[0] in "RCT" or xy[1] == "T":
            cats["modified"].append(path)

    return {
        "branch": branch or "(detached HEAD)",
        "commit": commit,
        "recent_commits": recent,
        **cats,
        "hidden_sensitive": hidden,
        "change_counts_available": status is not None,
        "diffstat_unstaged": (run(root, "diff", "--shortstat") or "").strip(),
        "diffstat_staged": (run(root, "diff", "--cached", "--shortstat") or "").strip(),
    }
