"""Terminal presentation: optional color (NO_COLOR / TTY aware) and status lines."""
import os
import sys
import shutil
import textwrap

from . import TAGLINE, __version__
from .privacy import sanitize

_CODES = {"ok": "32", "warn": "33", "fail": "31", "dim": "2", "bold": "1", "brand": "1"}

_TRUECOLOR = {"brand": "251;146;60", "ok": "74;222;128", "warn": "234;179;8",
              "fail": "248;113;113", "dim": "163;163;163"}


def terminal_enabled(stream=None) -> bool:
    stream = sys.stdout if stream is None else stream
    return bool(getattr(stream, "isatty", lambda: False)() and
                os.environ.get("TERM", "") not in ("", "dumb"))


def color_enabled(stream=None) -> bool:
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR") is not None or os.environ.get("TERM") == "dumb":
        return False
    return terminal_enabled(stream)


def paint(text: str, style: str, stream=None) -> str:
    if not color_enabled(stream):
        return text
    code = _CODES[style]
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit") and style in _TRUECOLOR:
        code = f"38;2;{_TRUECOLOR[style]}"
    return f"\x1b[{code}m{text}\x1b[0m"


def status(kind: str, message: str, stream=None) -> str:
    """kind: ok | warn | fail | skip. The text tag keeps it readable without color."""
    tag = {"ok": "[OK]", "warn": "[!!]", "fail": "[XX]", "skip": "[--]"}[kind]
    style = {"ok": "ok", "warn": "warn", "fail": "fail", "skip": "dim"}[kind]
    return f"{paint(tag, style, stream)} {sanitize(message)}"


def banner(stream=None) -> str:
    return f"{paint(f'[ LAST7 ]  v{__version__}', 'brand', stream)}\n{TAGLINE}\n"


def meter(percent: float) -> str:
    filled = round(max(0, min(percent, 100)) / 10)
    return "[" + "#" * filled + "-" * (10 - filled) + "]"


def wrap(lines: list, width: int | None = None) -> str:
    width = max(1, width if width is not None else shutil.get_terminal_size((80, 24)).columns - 1)
    return "\n".join(piece for line in lines
                     for piece in (textwrap.wrap(line, width=width) or [""]))


def engines_summary(kit_agents: int, kit_skills: int) -> list:
    return [
        "Engines (local, deterministic): scanner, git reader, detector, privacy filters",
        f"AI agent definitions available: {kit_agents} agents, {kit_skills} skills "
        "(opt-in; see `last7 kit list`)",
        "AI agents executed by LAST7: 0 (LAST7 never calls an AI service)",
    ]
