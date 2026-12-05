"""Terminal presentation: optional color (NO_COLOR / TTY aware) and status lines."""
import os
import sys
import shutil
import textwrap

from . import TAGLINE, __version__
from .privacy import sanitize

_CODES = {"ok": "32", "warn": "33", "fail": "31", "dim": "2", "bold": "1", "brand": "33"}

_TRUECOLOR = {"brand": "251;146;60", "ok": "74;222;128", "warn": "234;179;8",
              "fail": "248;113;113", "dim": "163;163;163"}


def terminal_enabled(stream=None) -> bool:
    stream = sys.stdout if stream is None else stream
    term = os.environ.get("TERM", "")
    vt_console = os.name == "nt" and (os.environ.get("WT_SESSION") or os.environ.get("ANSICON"))
    return bool(getattr(stream, "isatty", lambda: False)() and term != "dumb" and (term or vt_console))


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
    elif style == "brand" and "256color" in os.environ.get("TERM", ""):
        code = "38;5;215"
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


def heading(title: str, width: int, stream=None) -> str:
    lines = wrap([f"[/7] LAST7  /  {title}", f"{TAGLINE}  v{__version__}"], width).splitlines()
    return "\n".join(paint(line, "brand" if i == 0 else "dim", stream)
                     for i, line in enumerate(lines))


def panel_grid(panels: list, width: int, stream=None, *, compact: bool = False) -> str:
    """Lay out ASCII cards before applying styles so ANSI codes take no space."""
    columns = 2 if width >= 76 else 1
    gap = "  "
    output = []
    for start in range(0, len(panels), columns):
        row = panels[start:start + columns]
        card_width = (width - len(gap) * (len(row) - 1)) // len(row)
        boxed = not compact and card_width >= 24
        cards = []
        for title, rows in row:
            content_width = card_width - 4 if boxed else card_width
            body = wrap(rows, content_width).split("\n")
            label = wrap([title.upper()], content_width).splitlines()
            cards.append((label, body))
        height = max(len(label) + len(body) for label, body in cards)
        grid = []
        for label, body in cards:
            lines = []
            if boxed:
                lines.append(paint("+" + "-" * (card_width - 2) + "+", "dim", stream))
            for index, line in enumerate(label + body + [""] * (height - len(label) - len(body))):
                content = line.ljust(card_width - 4 if boxed else card_width)
                if index < len(label):
                    content = paint(content, "brand", stream)
                if boxed:
                    content = paint("|", "dim", stream) + " " + content + " " + paint("|", "dim", stream)
                lines.append(content)
            if boxed:
                lines.append(lines[0])
            grid.append(lines)
        if output and not compact:
            output.append("")
        output.extend(gap.join(row).rstrip() for row in zip(*grid))
    return "\n".join(output)


def engines_summary(kit_agents: int, kit_skills: int) -> list:
    return [
        "Engines (local, deterministic): scanner, git reader, detector, privacy filters",
        f"AI agent definitions available: {kit_agents} agents, {kit_skills} skills "
        "(opt-in; see `last7 kit list`)",
        "AI agents executed by LAST7: 0 (LAST7 never calls an AI service)",
    ]
