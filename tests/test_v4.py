"""Developer experience tests using local, simulated Claude payloads."""

import json
import os
import unittest
from unittest import mock

from last7 import dashboard, guard, mission, receipt, setup, ui, usage
from tests.helpers import TempDirCase, needs_git
from tests.test_cli import run


class ExperienceTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.project = self.root / "project"
        self.project.mkdir()
        home = self.root / "home"
        home.mkdir()
        environment = mock.patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home),
                                                   "LAST7_HOME": str(home / ".last7"),
                                                   "CLAUDE_PROJECT_DIR": str(self.project),
                                                   "LAST7_GUARD_ACTIVE": ""})
        environment.start()
        self.addCleanup(environment.stop)
        self.settings_path = self.project / ".claude" / "settings.local.json"

    def cli(self, *args):
        return run(*args, "--path", str(self.project))

    def init(self, *args):
        with mock.patch.object(setup, "launcher_ready", return_value=True), \
                mock.patch.object(guard, "claude_version", return_value=(None, None)):
            return self.cli("init", *args)

    def test_setup_preview_and_profiles(self):
        self.assertEqual(self.init("--dry-run")[0], 0)
        self.assertFalse(self.settings_path.exists())
        self.assertEqual(self.init("--yes", "--checkpoint-at", "90")[0], 0)
        data = json.loads(self.settings_path.read_text())
        self.assertIn("--checkpoint-at 90", data["statusLine"]["command"])
        self.assertIn("-I -m last7", data["statusLine"]["command"])
        self.assertEqual(self.init("--profile", "monitor-only", "--yes")[0], 0)
        data = json.loads(self.settings_path.read_text())
        self.assertNotIn("--checkpoint-at", data["statusLine"]["command"])
        self.assertTrue(all("--observe-only" in command for _, command in guard.owned_hooks(data)))
        payload = json.dumps({"session_id": "simulated", "cwd": str(self.project),
                              "hook_event_name": "PostToolUse", "tool_name": "Bash",
                              "tool_input": {"command": "echo simulation"}})
        for i in range(7):
            self.assertEqual(guard.handle_hook(payload, now=1_800_000_000 + i, observe_only=True), "")
        self.assertEqual(dashboard.collect(self.project)["advisories"], 0)
        self.assertEqual(dashboard.collect(self.project)["operations"]["tool_calls"], 7)
        self.assertEqual(self.init("--profile", "continuity-only", "--yes")[0], 0)
        self.assertFalse(self.settings_path.exists())

    @needs_git
    def test_init_detects_git_root_from_subdirectory(self):
        self.git("init")
        code, out, _ = self.init("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Project  " + str(self.root), out)

    def test_existing_statusline_and_hooks_are_preserved(self):
        existing = {"statusLine": {"type": "command", "command": "echo mine"},
                    "hooks": {"Stop": [], "PostToolUse": [{"hooks": [
                        {"type": "command", "command": "echo last7 guard hook"},
                        {"type": "command", "command": "last7 guard hook; echo mine"}]}]},
                    "env": {"KEEP": "1"}}
        self.settings_path.parent.mkdir()
        self.settings_path.write_text(json.dumps(existing), encoding="utf-8")
        self.assertNotEqual(self.init("--yes", "--checkpoint-at", "85")[0], 0)
        self.assertEqual(json.loads(self.settings_path.read_text()), existing)
        code, out, _ = self.init("--yes")
        self.assertEqual(code, 0)
        self.assertIn("existing statusLine", out)
        self.assertIn("Statusline  external", self.cli("settings")[1])
        self.assertEqual(self.cli("uninstall", "--dry-run")[0], 0)
        self.assertNotEqual(json.loads(self.settings_path.read_text()), existing)
        retained = self.project / "report.html"
        retained.write_text("keep", encoding="utf-8")
        self.assertEqual(self.cli("checkpoint")[0], 0)
        self.assertEqual(self.cli("uninstall", "--yes")[0], 0)
        self.assertEqual(json.loads(self.settings_path.read_text()), existing)
        self.assertEqual(retained.read_text(), "keep")
        self.assertTrue(list((self.project / ".last7" / "checkpoints").glob("*.json")))

    def test_uninstall_refuses_a_symlinked_claude_directory(self):
        actual = self.root / "external"
        actual.mkdir()
        try:
            self.settings_path.parent.symlink_to(actual, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        self.assertNotEqual(self.cli("uninstall", "--yes")[0], 0)

    def test_shared_duplicate_hooks_refused(self):
        guard.apply_install(self.project, guard.plan_install(self.project, shared=True))
        code, _, err = self.init("--yes")
        self.assertNotEqual(code, 0)
        self.assertIn("shared project settings", err)
        self.assertFalse(self.settings_path.exists())

    def test_declined_setup_and_uninstall(self):
        self.assertEqual(self.init()[0], 5)
        self.assertFalse(self.settings_path.exists())
        self.assertEqual(self.init("--yes")[0], 0)
        before = self.settings_path.read_bytes()
        self.assertEqual(self.cli("uninstall")[0], 5)
        self.assertEqual(self.settings_path.read_bytes(), before)

    def test_html_escaping_and_overwrite_protection(self):
        mission.start(self.project, '<script>alert("private")</script> & text', [])
        target = self.root / "report.html"
        self.assertNotEqual(self.cli("report", "--html")[0], 0)
        with mock.patch("webbrowser.open") as browser:
            args = ("report", "--html", "--output", str(target))
            self.assertEqual(self.cli(*args)[0], 0)
            browser.assert_not_called()
            self.assertEqual(self.cli(*args)[0], 1)
            self.assertEqual(self.cli(*args, "--force", "--open")[0], 0)
            browser.assert_called_once_with(target.as_uri())
        html = target.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&amp; text", html)
        self.assertNotIn("<script>", html)

    def test_receipt_identity_fields_require_opt_in(self):
        mission.start(self.project, "private-project /tmp/sensitive-path git push", [])
        data = json.loads(self.cli("receipt", "--format", "json")[1])
        self.assertIsNone(data["title"])
        self.assertEqual(data["scope"], "mission")
        svg = receipt.to_svg(receipt.collect(self.project, mission.active(self.project)))
        self.assertNotIn("sensitive-path", svg)
        explicit = self.cli("receipt", "--include-details")[1]
        self.assertIn("private-project", explicit)

    def test_demo_runs_without_touching_project_state(self):
        target = self.root / "demo.svg"
        for name in ("LIVE DASHBOARD", "ADVISORY", "MISSION REPORT", "INTELLIGENCE RECEIPT"):
            self.assertIn("DEMO DATA / " + name, self.cli("demo")[1])
        self.assertEqual(self.cli("demo", "--svg", str(target))[0], 0)
        self.assertIn("DEMO DATA", target.read_text(encoding="utf-8"))
        self.assertEqual(list(self.project.iterdir()), [])

    def test_non_tty_watch_returns_one_plain_snapshot(self):
        code, out, _ = self.cli("live", "--watch")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("Guard (on disk):"), 1)
        self.assertNotIn("\x1b", out)
        self.assertIn("Weekly quota (account): unknown", out)
        self.assertIn("Verified mission objectives: not measured", out)

    def test_stale_quota_and_context_without_substitution(self):
        sample = usage.parse_statusline(
            {"session_id": "sample", "rate_limits": {
                "seven_day": {"used_percentage": 6, "resets_at": 2000},
                "five_hour": {"resets_at": 3000}},
             "context_window": {"used_percentage": 4}}, now=1000)
        data = {**dashboard.collect(self.project), "sample": sample}
        frame = "\n".join(dashboard.lines(data, now=1700, plain=True))
        self.assertIn("6% used / 94% remaining [stale]", frame)
        self.assertIn("5-hour quota (account): unknown", frame)
        self.assertIn("4% [measured / stale]", frame)
        self.assertIn("Session cost: unknown", frame)


class TerminalTests(unittest.TestCase):
    def test_narrow_output_and_meter(self):
        self.assertEqual(ui.meter(40), "[####------]")
        lines = ui.wrap(["An especially long status", "Verified objectives 1/2"], width=11).splitlines()
        self.assertTrue(all(len(line) <= 11 for line in lines))

    def test_color_capabilities(self):
        stream = mock.Mock()
        stream.isatty.return_value = True
        with mock.patch.dict(os.environ, {"TERM": "xterm", "COLORTERM": "truecolor"}, clear=True):
            self.assertIn("\x1b[38;2;251;146;60m", ui.banner(stream))
            with mock.patch.dict(os.environ, {"NO_COLOR": ""}):
                self.assertNotIn("\x1b", ui.banner(stream))
            stream.isatty.return_value = False
            self.assertNotIn("\x1b", ui.banner(stream))
