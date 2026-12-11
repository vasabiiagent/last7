"""Free-forever integrity, optional Early Believer receipt, personal value receipt, landing page and purchase transparency."""
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from last7 import believer, reduce, value

ROOT = Path(__file__).resolve().parent.parent
SK = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")   # RFC 8032 test key (never a production key)
needs_crypto = unittest.skipUnless(believer.available(), "optional `cryptography` not installed")


def receipt(order="ORD-123456", issued="2026-12-12"):
    r = {"v": 1, "product": "early-believer", "order": order, "issued": issued}
    r["sig"] = believer.sign(SK, believer.message(r)).hex()
    return r


class Tty(io.StringIO):
    def isatty(self):
        return True


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": self.tmp.name, "HOME": self.tmp.name}, clear=False)
        p.start(); self.addCleanup(p.stop)
        os.environ.pop("CI", None)


@needs_crypto
class Receipt(Env):
    def test_vetted_ed25519_matches_rfc8032_vector(self):
        self.assertEqual(believer.public_key(SK).hex(), "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        self.assertEqual(believer.sign(SK, b"").hex()[:32], "e5564300c360ac729086e2cc806e828a")

    def test_valid_tampered_and_wrong_key(self):
        pub = believer.public_key(SK)
        self.assertTrue(believer.check(receipt(), pub)["valid"])
        bad = receipt(); bad["order"] = "ORD-999999"
        self.assertFalse(believer.check(bad, pub)["valid"])
        self.assertFalse(believer.check(receipt(), believer.public_key(bytes(32)))["valid"])
        self.assertFalse(believer.check({**receipt(), "extra": 1}, pub)["valid"])
        self.assertFalse(believer.check({**receipt(), "sig": "zz"}, pub)["valid"])

    def test_no_issuing_key_means_nothing_verifies_and_nothing_is_simulated(self):
        self.assertIsNone(believer.configured_key())   # shipped build: payment infrastructure not connected
        c = believer.check(receipt())
        self.assertFalse(c["valid"]); self.assertIn("no issuing key", c["reason"])

    def test_badge_is_reverified_and_removable(self):
        with mock.patch.object(believer, "configured_key", return_value=believer.public_key(SK)):
            f = Path(self.tmp.name) / "r.json"; f.write_text(json.dumps(receipt()))
            self.assertEqual(believer.run(["add", str(f)]), 0)
            self.assertIn("EARLY BELIEVER", believer.badge_line())
            self.assertEqual(believer.run(["remove"]), 0)
            self.assertIsNone(believer.badge_line())
            believer._file().write_text(json.dumps({**receipt(), "order": "ORD-000000"}))   # forged file on disk
            self.assertIsNone(believer.load())


class FailClosedAndIsolated(Env):
    def test_without_the_optional_package_nothing_verifies_and_nothing_breaks(self):
        with mock.patch.object(believer, "_crypto", return_value=None):
            self.assertFalse(believer.available())
            self.assertFalse(believer.check({"v": 1})["valid"])
            self.assertEqual(believer.run(["status"]), 0)

    def test_payment_or_badge_failure_cannot_affect_the_engine(self):
        for mod in ("reduce", "gateway", "guard", "optimizer", "apex", "quota", "store", "intel", "usage"):
            src = (ROOT / "last7" / f"{mod}.py").read_text()
            self.assertNotRegex(src, r"believer|value\b.*import|import value|funding", mod)
        with mock.patch.dict(os.environ, {"LAST7_CONFIG_DIR": "/nonexistent/readonly"}):
            self.assertIsNone(believer.load())
            self.assertEqual(value.invitation({"measured": {"optimized_operations_with_retained_original": 99, "recovery_integrity": {"failed": 0}}}, Tty()) != [], True)   # unwritable state: still no exception

    def test_no_commercial_text_in_model_facing_output(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve(); (root / ".git").mkdir()
            text = "\n".join("compiling module_%d ok in %dms" % (i, i % 7) for i in range(900))
            os.environ["HOME"] = d
            out = reduce.post({"tool_name": "Bash", "tool_input": {"command": "make"}, "tool_response": {"stdout": text, "stderr": "", "interrupted": False}}, root)
            view = out["hookSpecificOutput"]["updatedToolOutput"]["stdout"]
        self.assertIsNone(re.search(r"believer|\$5|purchase|checkout|buy|donat", view, re.I))
        self.assertIn("sha256", view)   # recovered text is verifiable
        self.assertTrue(view.rstrip().rsplit("\n", 1)[1].startswith("[LAST7 reduced"))


class ValueReceipt(Env):
    def project(self, n, tamper=False):
        d = Path(tempfile.mkdtemp()); self.addCleanup(__import__("shutil").rmtree, d, True)
        sp = d / ".last7" / "runtime" / "spill"; sp.mkdir(parents=True, mode=0o700)
        import hashlib
        for i in range(n):
            data = ("x%d\n" % i * 50).encode()
            (sp / (hashlib.sha256(data).hexdigest()[:24] + ".txt")).write_bytes(data if not (tamper and i == 0) else data + b"!")
        return d

    def test_measured_only_no_savings_inferred(self):
        rep = value.collect(self.project(3))
        self.assertEqual(rep["measured"]["optimized_operations_with_retained_original"], 3)
        self.assertEqual(rep["ai_requests_made_by_the_optimizer"], 0)
        self.assertEqual((rep["estimates"], rep["projections"]), ("none", "none"))
        flat = json.dumps(rep).lower()
        self.assertNotIn("saved", flat)
        self.assertIn("not_computed", rep)

    def test_tamper_is_reported(self):
        self.assertEqual(value.collect(self.project(3, tamper=True))["measured"]["recovery_integrity"]["failed"], 1)

    def test_single_invitation_after_value_with_permanent_dismissal(self):
        rep = value.collect(self.project(value.INVITE_MIN_OPS))
        self.assertEqual(len(value.invitation(rep, Tty())), 1)
        self.assertEqual(value.invitation(rep, Tty()), [])                         # once only
        os.remove(value._state_file())
        self.assertEqual(value.run(["--dismiss-invite"]), 0)
        self.assertEqual(value.invitation(rep, Tty()), [])                         # dismissed for good
        os.remove(value._state_file())
        self.assertEqual(value.invitation(rep, io.StringIO()), [])                 # never on redirected output
        few = value.collect(self.project(2)); self.assertEqual(value.invitation(few, Tty()), [])
        bad = value.collect(self.project(value.INVITE_MIN_OPS, tamper=True)); self.assertEqual(value.invitation(bad, Tty()), [])

    def test_json_output_has_no_invitation(self):
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            value.run(["--json", "--path", str(self.project(20))])
        self.assertNotIn("Early Believer", buf.getvalue())


class FreeProduct(Env):
    def test_demo_and_core_commands_need_no_account_key_or_network(self):
        import subprocess, sys
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        r = subprocess.run([sys.executable, "-m", "last7", "status", "--demo"], capture_output=True, text=True, env=env, cwd=self.tmp.name)
        self.assertEqual(r.returncode, 0)
        r = subprocess.run([sys.executable, "-m", "last7", "believer"], capture_output=True, text=True, env=env, cwd=self.tmp.name)
        self.assertIn("fully functional without one", r.stdout)

    def test_license_dependencies_and_no_gating_code(self):
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text())
        py = (ROOT / "pyproject.toml").read_text()
        self.assertIn("dependencies = []", py)
        for f in (ROOT / "last7").glob("*.py"):
            self.assertNotRegex(f.read_text(), r"is_believer|require_license|activation[_ ]key|trial_expired|premium_only", f.name)


class Landing(unittest.TestCase):
    html = (ROOT / "site" / "index.html").read_text()

    def test_structure_pricing_and_transparency(self):
        for n in range(1, 9):
            self.assertIn(f'<div class="n"', self.html)
            self.assertIn(f">{n:02d}</div>", self.html)
        for s in ("Your AI is powerful. Make it", "Install LAST7", "Pay once. Keep it forever.", "Every feature is already free. Buy LAST7 if it earns its place in your workflow.", "$5.", "#FD5603",
                  "UNMEASURED", "not established", "PROJECTION", "Checkout is not open yet", "MIT"):
            self.assertIn(s, self.html)
        self.assertLess(self.html.index('id="install"'), self.html.index('id="early-believer"'))   # free install precedes pricing
        self.assertIn("hidden", re.search(r'<a id="buy"[^>]*>', self.html).group(0))             # no dead button while checkout is closed
        self.assertNotRegex(self.html, r"(?i)countdown|only \d+ left|limited time|hurry|guilt|donat")

    def test_lightweight_private_responsive_accessible(self):
        self.assertLess(len(self.html.encode()), 40_000)
        self.assertNotRegex(self.html, r'<script[^>]+src=|<link[^>]+href=|@import|url\(http')
        self.assertIn('name="viewport"', self.html)
        self.assertIn("prefers-reduced-motion", self.html)
        self.assertIn(":focus-visible", self.html)
        self.assertIn('lang="en"', self.html)
        urls = set(re.findall(r"https?://[^\s\"'<)]+", self.html))
        self.assertTrue(all(u.startswith(("https://github.com/vasabiiagent/last7", "http://localhost")) for u in urls), urls)

    def test_checkout_config_is_closed_and_https_only(self):
        self.assertIsNone(json.loads((ROOT / "site" / "checkout.json").read_text())["checkout_url"])
        self.assertIn("u.protocol!=='https:'", self.html)

    def test_numbers_match_the_evidence(self):
        from benchmarks import economics144 as e
        t = e.tier1()
        n, l = t["Native Claude"], t["LAST7 Pre-APEX (reduce+gateway)"]
        self.assertEqual((round(e.rel(n, l, "cost_per_accepted_usd"), 1), round(e.rel(n, l, "mean_total_tokens"), 1), round(e.rel(n, l, "mean_wall_s"), 1)), (-25.6, -34.6, -32.9))
        for s in ("25.6%", "34.6%", "32.9%", "$0.0726", "$0.0540", "105,689", "69,087", "14 &rarr; 10", "28.6%", "~1.40"):
            self.assertIn(s, self.html)


class Readme(unittest.TestCase):
    def test_product_first_free_install_and_honest_matrix(self):
        r = (ROOT / "README.md").read_text()
        self.assertLess(r.index("## Install (free"), r.index("Early Believer Edition (optional"))
        for s in ("Planned", "Unverified", "Verified", "pipx uninstall last7", "guard uninstall", "nothing in installation or execution asks for payment"):
            self.assertIn(s, r)
        self.assertNotRegex(r, r"(?i)requires? (a )?(purchase|payment|license key)")


if __name__ == "__main__":
    unittest.main()
