import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from last7 import cli, funding, pay


class RetiredSponsorshipTests(unittest.TestCase):
    """The legacy sponsorship flow (15 USDT suggestion, TRON address, hints) is retired: one voluntary path, `last7 buy`."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": self.tmp.name}); p.start(); self.addCleanup(p.stop)

    def test_support_is_an_alias_of_the_single_payment_path(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["support"]), 0)
        t = out.getvalue()
        self.assertIn("Pay $5 only if LAST7 earns it", t)
        self.assertNotIn("15 USDT", t); self.assertNotIn("TRC20", t); self.assertNotIn("TKQSYggt", t)

    def test_no_unsolicited_hint_api_remains(self):
        for name in ("hint_lines", "support_text", "dismiss", "PAGE_URL", "SUGGESTED_USDT", "status"):
            self.assertFalse(hasattr(funding, name), name)

    def test_legacy_artifacts_are_gone(self):
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        for rel in ("site/support", ".github/FUNDING.yml", "docs/SPONSORSHIP.md"):
            self.assertFalse((root / rel).exists(), rel)
        self.assertNotIn("TRC20", (root / "last7" / "support_config.json").read_text())


if __name__ == "__main__":
    unittest.main()


class PackagingPrivacyTests(unittest.TestCase):
    def test_shareable_svg_hides_mission_details(self):
        from last7 import demo, receipt
        d = dict(demo.fixture()[0])
        d["title"] = "SECRET-PROJECT-TITLE"
        d["objectives"] = {**d["objectives"], "items": [
            {**i, "detail": "/Users/me/SECRET-PATH"} for i in d["objectives"]["items"]]}
        svg = receipt.to_svg(receipt.shareable(d), include_details=False)
        self.assertNotIn("SECRET", svg)
        self.assertIn("github.com/vasabiiagent/last7", svg)
