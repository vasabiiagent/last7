"""Presentation and export compatibility tests over offline fixture data."""

import json
import os
import re
import unittest
from unittest import mock
from xml.etree import ElementTree

from last7 import cli3, dashboard, demo, html_report, receipt, usage
from tests.helpers import TempDirCase
from tests.test_cli import run


class TerminalPresentationTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.data, self.live, _ = demo.fixture()
        terminal = mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((80, 24)))
        terminal.start()
        self.addCleanup(terminal.stop)

    def test_interactive_dashboard_fits_normal_viewport(self):
        stream = mock.Mock()
        stream.isatty.return_value = True
        with mock.patch.dict(os.environ, {"TERM": "xterm-256color", "COLORTERM": "truecolor"}, clear=True):
            colored = dashboard.render(self.live, demo.NOW, stream=stream)
            self.assertIn("\x1b[38;2;251;146;60m", colored)
            with mock.patch.dict(os.environ, {"NO_COLOR": ""}):
                frame = dashboard.render(self.live, demo.NOW, stream=stream)
        self.assertIn("[/7] LAST7", frame)
        self.assertIn("ACCOUNT CAPACITY", frame)
        self.assertIn("[####------] 42% used", frame)
        self.assertIn("ADVISORIES & RECOVERY", frame)
        self.assertIn("Read 2027-01-15T08:00:00Z", frame)
        self.assertNotIn("\x1b", frame)
        self.assertLess(len(frame.splitlines()), 24)
        self.assertTrue(all(len(line) < 80 for line in frame.splitlines()))

    def test_narrow_dashboard_stacks_and_wraps(self):
        with mock.patch("last7.ui.terminal_enabled", return_value=True), mock.patch.dict(os.environ, {"NO_COLOR": ""}):
            for width in (18, 30, 42):
                with self.subTest(width=width):
                    frame = dashboard.render(self.live, demo.NOW, size=(width, 24))
                    self.assertTrue(all(len(line) < width for line in frame.splitlines()))
                    self.assertIn("Checkpoints", frame)
                    self.assertNotIn("\x1b", frame)
            self.assertIn("ACCOUNT CAPACITY\n", dashboard.render(self.live, demo.NOW, size=(42, 24)))

    def test_demo_and_live_render_same_frame(self):
        with mock.patch("last7.ui.terminal_enabled", return_value=True), \
                mock.patch.dict(os.environ, {"NO_COLOR": ""}), \
                mock.patch.object(dashboard, "collect", return_value=self.live), \
                mock.patch.object(dashboard.time, "time", return_value=demo.NOW):
            live = run("live", "--path", str(self.root))[1]
            output = run("demo")[1]
        expected = live.replace("Live dashboard", "Demo live dashboard")
        self.assertTrue(output.startswith("DEMO DATA / LIVE DASHBOARD\n" + expected + "\n"))
        self.assertIn("DEMO DATA / ADVISORY", output)

    def test_watch_draws_changes_and_restores_terminal(self):
        changed = {**self.live, "advisories": 3}
        with mock.patch("last7.ui.terminal_enabled", return_value=True), \
                mock.patch.dict(os.environ, {"NO_COLOR": ""}), \
                mock.patch.object(dashboard, "collect", side_effect=[self.live, self.live, changed]), \
                mock.patch.object(dashboard.time, "time", return_value=demo.NOW), \
                mock.patch.object(cli3.time, "sleep", side_effect=[None, None, KeyboardInterrupt]):
            code, output, _ = run("live", "--watch", "--path", str(self.root))
        self.assertEqual(code, 0)
        self.assertTrue(output.startswith("\x1b[?1049h\x1b[H"))
        self.assertEqual(output.count("\x1b[H"), 2)
        self.assertIn("Advisories  3", output)
        self.assertTrue(output.endswith("\x1b[?1049l"))

    def test_plain_and_explicit_formats_match_under_tty(self):
        path = ("--path", str(self.root))
        plain = run("live", *path)[1]
        with mock.patch.object(receipt.time, "time", return_value=demo.NOW):
            markdown = run("report", *path)[1]
            expected = json.loads(run("report", "--format", "json", *path)[1])
            with mock.patch("last7.ui.terminal_enabled", return_value=True):
                self.assertEqual(run("live", "--plain", "--watch", *path)[1], plain)
                self.assertEqual(run("report", "--format", "markdown", *path)[1], markdown)
                data = json.loads(run("report", "--format", "json", *path)[1])
                self.assertIn("Mission report", run("report", *path)[1])
                file = self.root / "report.md"
                self.assertEqual(run("report", "--output", str(file), *path)[0], 0)
                self.assertEqual(file.read_text(encoding="utf-8"), markdown)
        self.assertEqual(data, expected)
        self.assertNotIn("usage_at_capture", data)


class ReportPresentationTests(TempDirCase):
    def test_responsive_html_sections_and_operation_counts(self):
        data, _, _ = demo.fixture()
        report = html_report.render(data, True, demo=True)
        for token in ('name="viewport"', '@media (max-width:', 'repeat(4,minmax(0,1fr))', 'DEMO DATA',
                      '<details class="card" id="details">', 'default-src \'none\'',
                      'Mission verification', 'Recovery status', 'Measurement limitations',
                      'href="#usage"', '2027-01-15T08:00:00Z'):
            self.assertIn(token, report)
        activity = report.split('id="operations"', 1)[1].split("</section>", 1)[0]
        self.assertIn("Operations by type", activity)
        self.assertIn("<strong>5</strong>", activity)
        self.assertNotIn("suspected", activity)
        self.assertNotRegex(report, r'(?:src|href)="(?:https?:|//)')
        self.assertNotIn("<script", report)

    def test_historical_readings_are_stale_by_age_or_reset(self):
        sample = usage.parse_statusline(
            {"session_id": "private-session", "rate_limits": {
                "five_hour": {"used_percentage": 42, "resets_at": 1100},
                "seven_day": {"used_percentage": 17, "resets_at": 5000}},
             "context_window": {"used_percentage": 25}, "cost": {"total_cost_usd": 0.21}}, now=1000)
        for now, stale_windows in ((1000, 0), (1100, 1), (1601, 2)):
            with self.subTest(now=now):
                data = receipt.summarize(self.root, None, [], [sample], now, for_html=True)
                report = html_report.render(data, False)
                self.assertEqual(report.count("Historical / stale"), stale_windows)
                self.assertIn("42% <span>used at capture</span>", report)
                self.assertIn('datetime="1970-01-01T00:16:40Z"', report)
                self.assertNotIn("private-session", report)
                self.assertNotIn("remaining", report)
                if now > 1600:
                    self.assertEqual(report.count("Stale reading"), 2)

    def test_svg_opt_in_escapes_text_and_default_omits_identity(self):
        data, _, _ = demo.fixture()
        marker = '</text><script>alert("x")</script>& /private/path'
        data["title"] = marker
        data["objectives"]["items"][0]["detail"] = marker
        data["checkpoints"] = ["private-checkpoint"]
        svg = receipt.to_svg(data, demo=True)
        self.assertNotIn("/private/path", svg)
        self.assertNotIn("private-checkpoint", svg)
        self.assertNotIn("private-checkpoint", receipt.to_json(receipt.shareable(data)))
        explicit = receipt.to_svg(data, include_details=True)
        self.assertIn("&lt;script&gt;", explicit)
        self.assertIn("&amp;", explicit)
        for document in (svg, explicit):
            root = ElementTree.fromstring(document)
            self.assertNotIn("<script", document)
            self.assertFalse(any("href" in key or re.match(r"on\w", key)
                                 for item in root.iter() for key in item.attrib))
