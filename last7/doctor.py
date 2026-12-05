"""Local prerequisite checks. Makes no network requests and runs no project code."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

from . import __version__, git
from .checkpoint import checkpoint_dir, CheckpointError


def run_checks(root: Path) -> list:
    """Return [(level, message)] with level in ok | warn | fail."""
    out = []
    v = sys.version_info
    out.append(("ok" if v >= (3, 10) else "fail", f"Python {v.major}.{v.minor}.{v.micro} (3.10+ required)"))
    out.append(("ok", f"LAST7 v{__version__} (zero runtime dependencies)"))
    exe = shutil.which("git")
    if exe:
        ver = git.run(root, "--version") or git.run(Path("."), "--version")
        out.append(("ok", "git found" + (f": {ver.strip()}" if ver else "")))
    else:
        out.append(("warn", "git not found: change data will be skipped"))
    if not root.is_dir():
        out.append(("fail", f"not a directory: {root}"))
        return out
    inside = exe and (git.run(root, "rev-parse", "--is-inside-work-tree") or "").strip() == "true"
    out.append(("ok" if inside else "warn", "inside a Git repository" if inside else "not a Git repository"))
    try:
        with tempfile.NamedTemporaryFile(dir=root):
            pass
        out.append(("ok", "project directory is writable"))
    except OSError:
        out.append(("warn", "project directory is not writable: use --dry-run or --output elsewhere"))
    handoff = root / "LAST7.md"
    out.append(("warn" if os.path.lexists(handoff) else "ok",
                "LAST7.md exists: use --force to overwrite" if os.path.lexists(handoff)
                else "no existing LAST7.md to protect"))
    try:
        d = checkpoint_dir(root)
        n = len(list(d.glob("*.json"))) if d.is_dir() else 0
        out.append(("ok", f"checkpoint directory safe ({n} checkpoint(s))"))
        if d.is_dir() and inside:
            ignored = git.run(root, "check-ignore", "-q", ".last7/") is not None
            out.append(("ok" if ignored else "warn",
                        ".last7/ is ignored by Git" if ignored
                        else ".last7/ is NOT ignored: add it to .gitignore (LAST7 will not edit it)"))
    except CheckpointError as exc:
        out.append(("fail", str(exc)))
    out.append(("ok", "network: not used by LAST7 (no checks made)"))
    return out
