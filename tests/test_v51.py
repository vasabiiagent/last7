import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from last7 import cli, funding


class Tty(io.StringIO):
    def isatty(self):
        return True


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        env = {"LAST7_CONFIG_DIR": self.tmp.name}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("CI", None)
        os.environ.pop("LAST7_NO_SUPPORT_HINT", None)
        self.addCleanup(self.tmp.cleanup)

    def test_support_prints_page_and_addresses(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["support"]), 0)
        text = out.getvalue()
        self.assertIn(funding.PAGE_URL, text)
        self.assertIn("15 USDT", text)
        self.assertIn("0xDCb31ba2AE43CFc365E05619067b684482cf00Fd", text)
        self.assertIn("TKQSYggt9xt3aR7qZogEbavr9vsQ9hCVsb", text)

    def test_support_open_uses_browser(self):
        with mock.patch("webbrowser.open", return_value=True) as o, redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["support", "--open"]), 0)
        o.assert_called_once_with(funding.PAGE_URL)

    def test_hint_once_and_never_when_piped(self):
        self.assertEqual(funding.hint_lines(io.StringIO()), [])
        self.assertEqual(len(funding.hint_lines(Tty())), 1)
        self.assertEqual(funding.hint_lines(Tty()), [])

    def test_dismiss_is_permanent(self):
        with redirect_stdout(io.StringIO()):
            cli.main(["support", "--dismiss"])
        self.assertEqual(funding.hint_lines(Tty()), [])

    def test_hint_suppressed_by_env(self):
        with mock.patch.dict(os.environ, {"LAST7_NO_SUPPORT_HINT": "1"}):
            self.assertEqual(funding.hint_lines(Tty()), [])


if __name__ == "__main__":
    unittest.main()


class PackagingPrivacyTests(unittest.TestCase):
    def test_packaged_config_matches_site_and_validates(self):
        from pathlib import Path
        root = Path(__file__).parent.parent
        pkg = funding.load(root / "last7" / "support_config.json")
        self.assertEqual(pkg, funding.load(root / "site" / "support" / "config.json"))
        self.assertTrue(funding.status(pkg)["enabled"])

    def test_shareable_svg_hides_mission_details(self):
        from last7 import demo, receipt
        d = dict(demo.fixture()[0])
        d["title"] = "SECRET-PROJECT-TITLE"
        d["objectives"] = {**d["objectives"], "items": [
            {**i, "detail": "/Users/me/SECRET-PATH"} for i in d["objectives"]["items"]]}
        svg = receipt.to_svg(receipt.shareable(d), include_details=False)
        self.assertNotIn("SECRET", svg)
        self.assertIn("github.com/vasabiiagent/last7", svg)
