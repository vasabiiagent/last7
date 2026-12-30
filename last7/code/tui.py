"""Standard-library terminal front end. Provider and engine policy live in Terminal."""
from __future__ import annotations

import curses
import os
import signal
import threading
import unicodedata
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from queue import Empty, SimpleQueue

from .. import checkpoint, store
from . import COMMANDS, visible
from .providers import ProviderError

ESC = "\x1b"
ENTER = ("\r", curses.KEY_ENTER)
MAX_INPUT = 32_768
MIN_SIZE = (10, 34)
AUTH_LABELS = {
    "account signed in": "Signed in",
    "signed out": "Signed out",
    "missing from PATH": "Missing CLI",
    "checking": "Checking sign-in",
    "other or unrecognized authentication": "Other auth",
    "Claude account signed in; subscription unverified": "Plan unverified",
    "account sign-in expired": "Sign-in expired",
    "authentication status unavailable": "Auth unavailable",
    "authentication expiry unavailable": "Expiry unknown",
    "unsupported CLI version for account status": "Unsupported CLI",
}


def width(char):
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def cell_count(text):
    return sum(map(width, text))


def clip(text, limit):
    total = 0
    for index, char in enumerate(text):
        total += width(char)
        if total > limit:
            return text[:index]
    return text


def wrapped(text, limit, *, words=False):
    """Wrap terminal cells while keeping indentation and newlines."""
    rows = []
    for line in text.expandtabs(4).split("\n"):
        start = used = 0
        space = -1
        for index, char in enumerate(line):
            size = width(char)
            if used + size > limit:
                if words and space > start and line[start:space].strip() and not char.isspace():
                    rows.append(line[start:space])
                    start = space + 1
                    used = cell_count(line[start:index])
                else:
                    rows.append(line[start:index])
                    start, used = index, 0
                space = -1
            if char == " ":
                space = index
            used += size
        rows.append(line[start:])
    return rows


@dataclass
class Composer:
    text: str = ""
    pos: int = 0

    def replace(self, text):
        self.text, self.pos = text, len(text)

    def insert(self, text):
        if len(self.text.encode()) + len(text.encode()) <= MAX_INPUT:
            self.text = self.text[:self.pos] + text + self.text[self.pos:]
            self.pos += len(text)

    def vertical(self, step):
        start = self.text.rfind("\n", 0, self.pos) + 1
        end = self.text.find("\n", self.pos)
        column = self.pos - start
        if step < 0 and start:
            prior = self.text.rfind("\n", 0, start - 1) + 1
            self.pos = min(prior + column, start - 1)
        elif step > 0 and end >= 0:
            end_next = self.text.find("\n", end + 1)
            self.pos = min(end + 1 + column, len(self.text) if end_next == -1 else end_next)
        else:
            return False
        return True

    def edit(self, key):
        if key == curses.KEY_LEFT:
            self.pos = max(0, self.pos - 1)
        elif key == curses.KEY_RIGHT:
            self.pos = min(len(self.text), self.pos + 1)
        elif key in ("\x01", curses.KEY_HOME):
            self.pos = self.text.rfind("\n", 0, self.pos) + 1
        elif key in ("\x05", curses.KEY_END):
            end = self.text.find("\n", self.pos)
            self.pos = end if end >= 0 else len(self.text)
        elif key in ("\x08", "\x7f", curses.KEY_BACKSPACE) and self.pos:
            self.text = self.text[:self.pos - 1] + self.text[self.pos:]
            self.pos -= 1
        elif key == curses.KEY_DC:
            self.text = self.text[:self.pos] + self.text[self.pos + 1:]
        elif key in ("\n", curses.KEY_F4):
            self.insert("\n")
        elif isinstance(key, str) and key.isprintable():
            self.insert(key)

    def display(self, columns):
        rows = wrapped(self.text, columns)
        # Reuse the same wrapping rule for the cursor; reserve a cell after the last column.
        prefix = wrapped(self.text[:self.pos], columns)
        row, col = len(prefix) - 1, cell_count(prefix[-1])
        if col >= columns and self.pos == len(self.text):
            rows.append("")
            row, col = row + 1, 0
        elif col >= columns and row + 1 < len(rows) and self.text[self.pos:self.pos + 1] != "\n":
            row, col = row + 1, 0
        return rows, row, min(col, columns - 1)


@dataclass
class Menu:
    title: str
    options: list[tuple[str, str]]
    index: int = 0


class Screen:
    def __init__(self, screen, terminal):
        self.screen, self.terminal = screen, terminal
        self.events = SimpleQueue()
        self.composer = Composer()
        self.transcript = deque()
        self.transcript_chars = 0
        self.revision = 0
        self.render_key = None
        self.wrapped_history = []
        self.history = deque(maxlen=60)
        self.history_index = None
        self.history_draft = ""
        self.scroll = 0
        self.menu = None
        self.form = None
        self.busy = False
        self.cancel = None
        self.worker = None
        self.exiting = False
        self.phase = "Ready"
        self.measurement = ""
        self.measurement_short = ""
        self.states = {name: "checking" if adapter.detect() else "missing from PATH"
                       for name, adapter in terminal.adapters.items()}
        self.context_on = terminal.state.context_enabled()
        self.styles = self.palette()
        self.dirty = True

    def palette(self):
        styles = {"brand": curses.A_BOLD, "muted": curses.A_DIM, "user": curses.A_BOLD,
                  "reply": curses.A_NORMAL, "notice": curses.A_DIM,
                  "error": curses.A_BOLD, "selection": curses.A_REVERSE}
        if os.environ.get("NO_COLOR") is not None or not curses.has_colors():
            return styles
        try:
            curses.start_color()
            curses.use_default_colors()
            orange = 208 if curses.COLORS >= 256 else curses.COLOR_YELLOW
            neutral = 250 if curses.COLORS >= 256 else curses.COLOR_WHITE
            curses.init_pair(1, orange, -1)
            curses.init_pair(2, neutral, -1)
        except curses.error:
            return styles
        styles["brand"] = styles["user"] = curses.color_pair(1) | curses.A_BOLD
        styles["muted"] = styles["notice"] = curses.color_pair(2) | curses.A_DIM
        return styles

    def write(self, text, role="notice"):
        self.events.put(("text", (visible(text), role)))

    def auth_result(self, provider, status):
        self.events.put(("auth", (provider, status)))

    def activity(self, text):
        self.events.put(("activity", text))

    def prepared(self, prepared):
        self.events.put(("prepared", prepared.metrics()))

    def drain(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except Empty:
                break
            self.dirty = True
            if kind == "text":
                text, role = value
                prefix = "You > " if role == "user" else ("Codex > " if role == "reply" else "")
                entry = prefix + text[:128_000]
                if len(text) > 128_000:
                    entry += "\n[Long response shortened in terminal scrollback]"
                self.transcript.append((entry, role))
                self.transcript_chars += len(entry)
                while len(self.transcript) > 400 or self.transcript_chars > 256_000:
                    old, _ = self.transcript.popleft()
                    self.transcript_chars -= len(old)
                self.revision += 1
            elif kind == "auth":
                name, status = value
                self.states[name] = status
            elif kind == "activity" and self.phase != "Cancelling":
                self.phase = value
            elif kind == "prepared":
                elapsed = value["prepare_ns"] / 1e6
                before, after = value["context_before"], value["context_after"]
                before = "?" if before is None else before
                tokens = value["estimated_context_tokens"]
                self.measurement_short = f"{elapsed:.2f} ms | {before}->{after} B prepared | ~{tokens} tok"
                recovered = " | checkpoint loaded" if value["checkpoint_recovered"] else ""
                self.measurement = (f"{elapsed:.2f} ms  {before} -> {after} B  "
                                    f"~{tokens} local metadata tokens{recovered}")
                if self.phase != "Cancelling":
                    self.phase = "Provider running"
            elif kind == "done":
                if self.worker:
                    self.worker.join()
                self.worker = self.cancel = None
                self.busy = False
                self.phase = value
                self.context_on = self.terminal.state.context_enabled()
                if value == "Turn complete":
                    data = self.terminal.state.read(f"{self.terminal.session.provider}-progress")
                    usage = data.get("provider_tokens")
                    if isinstance(usage, dict):
                        counts = [f"{usage[key]} {label}" for key, label in
                                  (("input_tokens", "input"), ("output_tokens", "output"))
                                  if type(usage.get(key)) is int]
                        if counts:
                            self.measurement += " | provider " + ", ".join(counts)

    def add(self, row, column, text, role="reply"):
        height, columns = self.screen.getmaxyx()
        if 0 <= row < height and 0 <= column < columns - 1:
            try:
                self.screen.addstr(row, column, clip(text, columns - column - 1),
                                   self.styles.get(role, curses.A_NORMAL))
            except curses.error:
                pass  # The terminal may be resizing during this frame.

    def draw(self):
        self.drain()
        if not self.dirty:
            return
        self.dirty = False
        scr = self.screen
        height, columns = scr.getmaxyx()
        usable = columns - 1
        scr.erase()
        if height < MIN_SIZE[0] or columns < MIN_SIZE[1]:
            self.add(0, 0, "LAST7 | resize or press F10", "brand")
            scr.refresh()
            return

        session = self.terminal.session
        active = "Codex" if session.provider == "codex" else "Claude"
        selection = f"{active} / {'invalid model' if session.invalid_model else session.model or 'default'}"
        project = visible(str(self.terminal.root))
        project = project if cell_count(project) <= usable - 2 else ".../" + visible(self.terminal.root.name)
        self.add(0, 1, "[ LAST7 ]  CODE", "brand")
        if columns >= 64:
            self.add(0, max(19, usable - len(selection) - 1), selection, "brand")
        self.add(1, 1, project, "muted")
        names = {"codex": "Codex", "claude": "Claude"}
        states = [f"{names[name]}: {AUTH_LABELS.get(state, 'Check /status')}"
                  for name, state in self.states.items()]
        for row, text in enumerate(wrapped(" | ".join(states), usable - 2), 2):
            self.add(row, 1, text, "muted")
        header = 3 + int(cell_count(" | ".join(states)) > usable - 2)
        mode = "Metadata on" if self.context_on else "Metadata off"
        continuity = " | thread" if session.thread else ""
        summary = f"{self.phase} | {mode}{continuity}"
        self.add(header, 1, summary, "brand" if self.busy else "muted")
        if self.measurement and height >= 14:
            header += 1
            self.add(header, 1, self.measurement if columns >= 64 else self.measurement_short, "muted")

        composer = self.form[1] if self.form else self.composer
        rows, cursor_row, cursor_col = composer.display(usable - 4)
        shown = max(1, min(len(rows), min(5, height // 4), height - header - 5))
        input_top = height - shown - 3
        self.add(input_top, 1, "-" * (usable - 2), "muted")
        if self.form:
            caption = self.form[0]
        elif columns < 64:
            caption = f"{selection} | " + ("Ctrl+C cancel" if self.cancel else "Enter send")
        else:
            caption = ("Ctrl+C cancel" if self.cancel else
                       "Enter send   Ctrl+J new line   Tab complete   PgUp/PgDn scroll")
        self.add(input_top + 1, 1, caption, "muted")
        first = max(0, cursor_row - shown + 1)
        for offset, line in enumerate(rows[first:first + shown]):
            self.add(input_top + 2 + offset, 1, ">" if offset == 0 else "|", "brand")
            self.add(input_top + 2 + offset, 3, line)
        footer = "F2 Provider  F3 Model  F10 Exit" if columns < 66 else (
            "F2 Provider   F3 Model   /help Commands   F10 Exit")
        self.add(height - 1, 1, footer, "muted")

        key = (self.revision, usable)
        if self.render_key != key:
            previous = len(self.wrapped_history)
            self.wrapped_history = [(line, role) for text, role in self.transcript
                                    for line in wrapped(text, usable - 2, words=True)]
            if self.scroll and self.render_key and self.render_key[1] == usable:
                self.scroll += max(0, len(self.wrapped_history) - previous)
            self.render_key = key
        view_height = max(0, input_top - header - 1)
        self.scroll = min(self.scroll, max(0, len(self.wrapped_history) - view_height))
        end = len(self.wrapped_history) - self.scroll
        start = max(0, end - view_height)
        for index, (text, role) in enumerate(self.wrapped_history[start:end], header + 1):
            self.add(index, 1, text, role)
        if self.scroll:
            self.add(input_top, 2, f" History {self.scroll} lines up ", "brand")

        if self.menu:
            length = min(len(self.menu.options), max(1, input_top - 2))
            offset = min(max(0, self.menu.index - length + 1), len(self.menu.options) - length)
            top = max(1, input_top - length - 1)
            self.add(top, 2, self.menu.title.ljust(usable - 3), "brand")
            for number, (label, _) in enumerate(self.menu.options[offset:offset + length], offset):
                chosen = number == self.menu.index
                text = ("> " if chosen else "  ") + label
                self.add(top + 1 + number - offset, 2, text.ljust(usable - 3),
                         "selection" if chosen else "reply")
        else:
            try:
                scr.move(input_top + 2 + cursor_row - first, min(usable - 1, cursor_col + 3))
            except curses.error:
                pass
        try:
            curses.curs_set(0 if self.menu else 1)
        except curses.error:
            pass
        scr.refresh()

    def get_key(self):
        try:
            return self.screen.get_wch()
        except curses.error:
            return None

    @contextmanager
    def external(self):
        self.draw()
        curses.def_prog_mode()
        curses.endwin()
        try:
            yield
        finally:
            curses.reset_prog_mode()
            curses.nonl()
            self.screen.keypad(True)
            self.screen.timeout(50)
            self.screen.clearok(True)
            self.dirty = True

    def read_line(self, prompt):
        previous = self.form
        self.form = (prompt, Composer())
        self.dirty = True
        try:
            while True:
                self.draw()
                key = self.get_key()
                if key is None:
                    continue
                if key in ENTER:
                    return self.form[1].text
                if key in (ESC, "\x04", curses.KEY_F10):
                    return None
                if key not in ("\n", curses.KEY_F4):
                    self.form[1].edit(key)
                self.dirty = True
        finally:
            self.form = previous
            self.dirty = True

    def provider_menu(self, connect=False):
        command = "/connect" if connect else "/switch"
        self.menu = Menu("Sign in with provider" if connect else "Select provider", [
            (f"{adapter.label} | {AUTH_LABELS.get(self.states[name], 'Check /status')}",
             f"{command} {name}") for name, adapter in self.terminal.adapters.items()
        ], list(self.terminal.adapters).index(self.terminal.session.provider))

    def model_menu(self):
        session = self.terminal.session
        options = [("Provider default", "/model default")]
        if session.model:
            options.append((f"Current: {session.model}", f"/model {session.model}"))
        if session.provider == "claude":
            options.extend((f"{alias.title()} (request)", f"/model {alias}")
                           for alias in ("sonnet", "opus", "haiku") if alias != session.model)
        options.append(("Enter model ID", "model-id"))
        active = "Codex" if session.provider == "codex" else "Claude"
        self.menu = Menu(f"Select model · {active}", options)

    def complete(self):
        choices = COMMANDS + ("/connect codex", "/connect claude", "/switch codex", "/switch claude",
                             "/resume native", "/resume workspace", "/context on", "/context off", "/memory on", "/memory off", "/observe on", "/observe off",
                             "/handoff share", "/handoff cancel", "/checkpoint list", "/model default")
        text = self.composer.text
        if not text.startswith("/"):
            self.composer.insert("    ")
            return
        options = [(item, item) for item in choices if item.startswith(text) and item != text]
        if len(options) == 1:
            self.composer.replace(options[0][1])
        elif options:
            self.menu = Menu("Complete command", options)

    def menu_key(self, key):
        menu = self.menu
        if key in (ESC, curses.KEY_F10):
            self.menu = None
        elif key in (curses.KEY_UP, curses.KEY_DOWN, "\t"):
            menu.index = (menu.index + (-1 if key == curses.KEY_UP else 1)) % len(menu.options)
        elif key in ENTER:
            value = menu.options[menu.index][1]
            self.menu = None
            if menu.title == "Complete command":
                self.composer.replace(value)
            elif value == "model-id":
                model = self.read_line("Model ID (Esc cancels)")
                if model and model.strip():
                    self.execute(f"/model {model.strip()}")
            else:
                self.execute(value)

    def recall(self, step):
        if not self.history:
            return
        if self.history_index is None:
            if step > 0:
                return
            self.history_index = len(self.history)
            self.history_draft = self.composer.text
        self.history_index = max(0, min(len(self.history), self.history_index + step))
        if self.history_index == len(self.history):
            self.composer.replace(self.history_draft)
            self.history_index = None
        else:
            self.composer.replace(self.history[self.history_index])

    def execute(self, line, *, background=False):
        state = "Ready"
        previous_provider = self.terminal.session.provider
        try:
            if line.startswith("/"):
                if not self.terminal.command(line):
                    self.exiting = True
            else:
                self.terminal.run_prompt(line, cancel=self.cancel)
                state = "Turn complete"
        except KeyboardInterrupt:
            self.write("Cancelled.")
            state = "Cancelled"
        except ProviderError as exc:
            self.write(str(exc), "error")
            state = "Action failed"
        except (checkpoint.CheckpointError, store.StoreError, OSError):
            self.write("Local operation failed. Check workspace access and provider installation.", "error")
            state = "Action failed"
        finally:
            if background:
                self.events.put(("done", state))
            else:
                self.phase = state
                if previous_provider != self.terminal.session.provider:
                    self.measurement = self.measurement_short = ""
                self.context_on = self.terminal.state.context_enabled()

    def submit(self):
        line = self.composer.text.strip()
        if not line:
            return
        self.composer.replace("")
        self.history_index = None
        self.scroll = 0
        name = line.split(maxsplit=1)[0]
        if name in COMMANDS:
            self.history.append(line if line in ("/switch codex", "/switch claude", "/resume workspace",
                                                  "/resume native", "/context on", "/context off",
                                                  "/memory on", "/memory off", "/observe on", "/observe off") else name)
        if line == "/switch":
            self.provider_menu()
        elif line == "/connect":
            self.provider_menu(connect=True)
        elif line == "/model":
            self.model_menu()
        elif not line.startswith("/") or line in ("/status", "/doctor"):
            prompt = not line.startswith("/")
            self.write(line, "user")
            self.busy = True
            self.phase = "Preparing context" if prompt else "Checking providers"
            self.measurement = self.measurement_short = ""
            self.cancel = threading.Event() if prompt else None
            self.worker = threading.Thread(target=self.execute, args=(line,),
                                           kwargs={"background": True}, daemon=True)
            self.worker.start()
        else:
            if line in ("/update", "/rollback"):
                self.phase = "Checking release" if line == "/update" else "Checking rollback"
                self.draw()
            self.execute(line)

    def interrupt(self, *, exit_after=False):
        if self.cancel:
            self.cancel.set()
            self.phase = "Cancelling"
        elif not self.busy:
            if self.menu:
                self.menu = None
            else:
                self.composer.replace("")
        if exit_after:
            self.exiting = True
        self.dirty = True

    def handle_key(self, key):
        self.dirty = True
        if key == curses.KEY_RESIZE:
            return
        if key == curses.KEY_F10 or (key == "\x04" and not self.composer.text and not self.menu):
            self.interrupt(exit_after=True)
        elif key == "\x03":
            self.interrupt()
        elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE):
            amount = max(1, self.screen.getmaxyx()[0] // 2)
            self.scroll = max(0, self.scroll + (amount if key == curses.KEY_PPAGE else -amount))
        elif self.busy:
            if key not in ENTER and key != "\t":
                self.composer.edit(key)
        elif self.menu:
            self.menu_key(key)
        elif key == curses.KEY_F2:
            self.provider_menu()
        elif key == curses.KEY_F3:
            self.model_menu()
        elif key in ENTER:
            self.submit()
        elif key == "\t":
            self.complete()
        elif key in (curses.KEY_UP, curses.KEY_DOWN):
            step = -1 if key == curses.KEY_UP else 1
            if not self.composer.vertical(step):
                self.recall(step)
        else:
            self.composer.edit(key)

    def probe(self):
        for provider in self.terminal.adapters.values():
            if self.terminal.first_run and provider.detect():
                self.write(self.terminal.provider_details(provider))
            else:
                self.terminal.auth(provider)

    def run(self):
        curses.nonl()
        self.screen.timeout(50)
        self.terminal.view = self
        try:
            self.terminal.onboarding(keys=True)
            self.terminal.recovery_hint()
            self.draw()
            threading.Thread(target=self.probe, daemon=True).start()
            while True:
                self.draw()
                if self.exiting and not self.busy:
                    break
                try:
                    key = self.get_key()
                    if key is not None:
                        self.handle_key(key)
                except KeyboardInterrupt:
                    self.interrupt()
        finally:
            if self.cancel:
                self.cancel.set()
            if self.worker:
                self.worker.join()
            self.terminal.view = None
        return 0


def run(terminal):
    """Use curses when terminal initialization succeeds, otherwise keep line mode."""
    entered = False

    def main(screen):
        nonlocal entered
        entered = True
        return Screen(screen, terminal).run()

    def terminate(signum, _frame):
        raise SystemExit(128 + signum)

    old_handler = signal.signal(signal.SIGTERM, terminate)
    try:
        try:
            return curses.wrapper(main)
        except curses.error:
            if entered:
                raise
            return terminal.run()
    finally:
        signal.signal(signal.SIGTERM, old_handler)
