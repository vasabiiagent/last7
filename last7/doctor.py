"""Local prerequisite checks. Makes no network requests and runs no project code."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

from . import __version__, git
from .checkpoint import checkpoint_dir, CheckpointError


def install_checks() -> list:
    """Install state, command availability and platform. Local only; each problem carries a one-line fix."""
    import platform
    out = []
    try:
        from importlib import metadata
        installed = metadata.version("last7")
        out.append(("ok" if installed == __version__ else "warn", f"package installed: last7 {installed}" + ("" if installed == __version__ else f" (running code is {__version__}: stale install. Fix: `sh scripts/install.sh`, or `python3 -m pip uninstall last7`)")))
    except Exception:  # noqa: BLE001 - running from source is fine
        out.append(("ok", "running from source (not pip-installed)"))
    cmd = shutil.which("last7")
    if cmd:
        out.append(("ok", f"`last7` command found: {cmd}"))
    else:
        out.append(("warn", "`last7` is not on your PATH. Fix: add ~/.local/bin to it (`export PATH=\"$HOME/.local/bin:$PATH\"` in your shell profile, then open a new terminal), or use `python3 -m last7`."))
    sysname, mac = platform.system(), platform.mac_ver()[0]
    if sysname == "Darwin" and not mac:
        out.append(("warn", "this Python reports no macOS version (seen in Homebrew Python 3.13.18 / 3.15.2 on macOS 26; it breaks pip's certificate store). Fix: use another Python, e.g. python.org 3.14: `sh scripts/install.sh`."))
    elif sysname == "Darwin":
        out.append(("ok", f"macOS {mac or '?'} ({platform.machine()}): verified platform"))
    elif sysname in ("Linux", "Windows"):
        out.append(("warn", f"{sysname}: unit tests run in CI, live Claude Code behavior is not verified. Please report what you see."))
    else:
        out.append(("warn", f"{sysname}: untested"))
    return out


def quick_start() -> str:
    return "Quick start:  last7 demo   ·   last7 guard install --claude --profile adaptive   ·   last7 value   ·   last7 buy (optional)"


def run_checks(root: Path) -> list:
    """Return [(level, message)] with level in ok | warn | fail."""
    out = []
    v = sys.version_info
    out.append(("ok" if v >= (3, 10) else "fail", f"Python {v.major}.{v.minor}.{v.micro} (3.10+ required)"))
    if v < (3, 10):
        out[-1] = ("fail", out[-1][1] + ". Fix: install Python 3.10+ (macOS: `brew install python`), then reinstall LAST7 with it.")
    out.append(("ok", f"LAST7 v{__version__} (zero runtime dependencies)"))
    out.extend(install_checks())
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
