import os
import unittest

if os.name != "posix":
    raise unittest.SkipTest("LAST7 Code tests require POSIX terminal and subprocess support")

import curses
import fcntl
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import time
from pathlib import Path
from unittest import skipUnless

from last7.code.providers import Claude, Codex
from last7.code.tui import Composer
from tests.helpers import TempDirCase

ROOT = Path(__file__).resolve().parents[1]
F2, F3, F10 = b"\x1bOQ", b"\x1bOR", b"\x1b[21~"
DOWN, PGUP = b"\x1bOB", b"\x1b[5~"

PROVIDER_FIXTURE = """
import json
import sys
import termios
import time

commands = sys.argv[1:]
if commands[:2] == ["login", "status"]:
    print("Logged in using ChatGPT")
elif commands[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai",
                      "apiProvider": "firstParty", "subscriptionType": "pro"}))
elif "exec" in commands:
    prompt = sys.stdin.read()
    def event(data):
        print(json.dumps(data), flush=True)
    event({"type":"thread.started", "thread_id":"00000000-0000-0000-0000-000000000123"})
    if "cancel fixture" in prompt:
        event({"type":"item.completed","item":{"type":"agent_message","text":"Cancellation fixture started"}})
        time.sleep(20)
    else:
        text = "Multiline accepted" if "line one\\nline two" in prompt else "Wrong fixture input"
        event({"type":"item.completed","item":{"type":"agent_message","text":text}})
        time.sleep(.35)
        event({"type":"item.completed","item":{"type":"agent_message","text":"Second streamed fixture"}})
        event({"type":"turn.completed","usage":{"input_tokens":18,"output_tokens":2}})
elif "--version" in commands:
    print("1.2.3")
else:
    canonical = bool(termios.tcgetattr(0)[3] & termios.ICANON)
    print("Native provider canonical=" + str(canonical), flush=True)
    sys.stdin.readline()
"""


class ComposerTests(TempDirCase):
    def test_multiline_editing_and_unicode_cells(self):
        composer = Composer()
        for key in ("a", "界", "\n", "b", "c"):
            composer.edit(key)
        self.assertEqual(composer.text, "a界\nbc")
        self.assertTrue(composer.vertical(-1))
        composer.edit(curses.KEY_BACKSPACE)
        self.assertEqual(composer.text, "a\nbc")
        composer.edit(curses.KEY_HOME)
        composer.insert("界")
        self.assertEqual(composer.display(4), (["界a", "bc"], 0, 2))


@skipUnless(os.name == "posix" and hasattr(termios, "TIOCSCTTY"), "requires a POSIX controlling PTY")
class TuiPtyTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.process = None
        self.master = None
        self.buffer = b""
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        for name in ("codex", "claude"):
            executable = bin_dir / name
            executable.write_text(f"#!{sys.executable}\n" + PROVIDER_FIXTURE, encoding="utf-8")
            executable.chmod(0o700)
        remove = Codex.auth_env | Claude.auth_env
        self.env = {key: value for key, value in os.environ.items() if key not in remove}
        self.env["PATH"] = str(bin_dir) + os.pathsep + os.defpath
        self.env["TERM"] = "xterm-256color"
        self.env.pop("NO_COLOR", None)

    def launch(self, rows=24, columns=90, extra=()):
        master, slave = pty.openpty()
        self.master = master
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
        self.attrs = termios.tcgetattr(slave)

        def controlling_tty():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        try:
            self.process = subprocess.Popen(
                [sys.executable, "-m", "last7", "code", "--path", str(self.workspace), *extra],
                cwd=ROOT, stdin=slave, stdout=slave, stderr=slave, env=self.env,
                preexec_fn=controlling_tty,
            )
        finally:
            os.close(slave)

    def read(self, marker, timeout=5):
        if isinstance(marker, str):
            marker = marker.encode()
        deadline = time.monotonic() + timeout
        while marker not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.master], [], [], remaining)[0]:
                self.fail(f"PTY output never included {marker!r}: {self.buffer[-1300:]!r}")
            try:
                chunk = os.read(self.master, 16_384)
            except OSError:
                chunk = b""
            if not chunk:
                self.fail(f"PTY closed waiting for {marker!r}: {self.buffer[-1300:]!r}")
            self.buffer += chunk
        end = self.buffer.index(marker) + len(marker)
        seen, self.buffer = self.buffer[:end], self.buffer[end:]
        return seen

    def send(self, value):
        os.write(self.master, value.encode() if isinstance(value, str) else value)

    def close_ok(self, *, plain=False):
        self.send(b"/exit\r" if plain else F10)
        if not plain:
            self.read(b"\x1b[?1049l")
        deadline = time.monotonic() + 4
        while self.process.poll() is None and time.monotonic() < deadline:
            if select.select([self.master], [], [], .08)[0]:
                try:
                    if not os.read(self.master, 4096):
                        break
                except OSError:
                    break
        self.assertEqual(self.process.wait(timeout=2), 0)
        tty_modes = termios.ICANON | termios.ECHO
        self.assertEqual(termios.tcgetattr(self.master)[3] & tty_modes, self.attrs[3] & tty_modes)

    def tearDown(self):
        if self.process and self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGTERM)
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()
        if self.master is not None:
            os.close(self.master)
        super().tearDown()

    def test_wide_streaming_multiline_usage_scroll_and_cancellation(self):
        self.launch()
        self.read("F10 Exit")
        self.read("Signed in")
        self.send(b"line one\nline two\r")
        self.read("Multiline accepted")
        self.assertNotIn(b"Second streamed fixture", self.buffer)
        self.read("Second streamed fixture")
        self.read("Turn complete")
        self.send(b"/usage\r")
        self.read("Provider-reported turn tokens")
        self.send(b"/hel\t\r")
        self.read("Type a prompt to run a read-only Codex turn")
        self.send(PGUP)
        self.read("History")
        self.send(b"cancel fixture\r")
        self.read("Cancellation fixture started")
        self.send(b"\x03")
        self.read("Cancelled")
        self.close_ok()

    def test_narrow_provider_menu_and_native_cli_restoration(self):
        self.launch(rows=14, columns=40)
        self.read("F10 Exit")
        self.send(F2)
        self.read("Select provider")
        self.send(DOWN + b"\r")
        self.read("Selected Anthropic Claude Code")
        self.send(F3)
        self.read("Select model")
        self.send(DOWN + b"\r")
        self.read("Model: sonnet")
        self.send(b"/start\r")
        self.read("Native provider canonical=True")
        self.send(b"\r")
        self.read("Returned from Anthropic Claude Code")
        self.close_ok()
        state = self.workspace / ".last7/runtime/code/selection.json"
        self.assertIn('"claude"', state.read_text())
        self.assertIn('"sonnet"', state.with_name("claude-model.json").read_text())

    def test_plain_is_usable_in_a_real_pty(self):
        self.launch(extra=("--plain",))
        seen = self.read("last7/codex> ")
        self.assertNotIn(b"\x1b", seen)
        self.send(b"/help\r")
        self.read("Type a prompt to run a read-only Codex turn")
        self.close_ok(plain=True)
