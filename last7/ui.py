"""Terminal presentation: optional color (NO_COLOR / TTY aware) and status lines."""
import os
import sys

from . import TAGLINE, __version__
from .privacy import sanitize

_CODES = {"ok": "32", "warn": "33", "fail": "31", "dim": "2", "bold": "1"}


def color_enabled(stream=None) -> bool:
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR") is not None or os.environ.get("TERM") == "dumb":
        return False
    return bool(getattr(stream, "isatty", lambda: False)())


def paint(text: str, style: str, stream=None) -> str:
    if not color_enabled(stream):
        return text
    return f"\x1b[{_CODES[style]}m{text}\x1b[0m"


def status(kind: str, message: str, stream=None) -> str:
    """kind: ok | warn | fail | skip. The text tag keeps it readable without color."""
    tag = {"ok": "[OK]", "warn": "[!!]", "fail": "[XX]", "skip": "[--]"}[kind]
    style = {"ok": "ok", "warn": "warn", "fail": "fail", "skip": "dim"}[kind]
    return f"{paint(tag, style, stream)} {sanitize(message)}"


def banner(stream=None) -> str:
    return f"{paint(f'LAST7 v{__version__}', 'bold', stream)}\n{TAGLINE}\n"


def engines_summary(kit_agents: int, kit_skills: int) -> list:
    return [
        "Engines (local, deterministic): scanner, git reader, detector, privacy filters",
        f"AI agent definitions available: {kit_agents} agents, {kit_skills} skills "
        "(opt-in; see `last7 kit list`)",
        "AI agents executed by LAST7: 0 (LAST7 never calls an AI service)",
    ]
