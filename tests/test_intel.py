import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from last7 import cli, intel, store

NOW = 1_800_000_000


def sample(five=40, week=40, ctx=20, t=NOW, reset=NOW + 3600):
    return {"t": t, "sid": "s", "model": "M", "context_pct": ctx, "cost_usd": 0.1,
            "five_hour": {"used_pct": five, "resets_at": reset},
            "seven_day": {"used_pct": week, "resets_at": reset}}


def data(s=None, findings=()):
    return {"sample": s, "malformed": 0, "findings": list(findings), "tool_calls": 0,
            "checkpoints": 0, "demo": False}


def run_cli(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv)
    return code, out.getvalue()


class IntelTests(unittest.TestCase):
    def test_valid_healthy(self):
        r = intel.evaluate(data(sample()), NOW + 10)
        self.assertEqual(r["state"], intel.HEALTHY)
        self.assertEqual(r["five"]["left"], 60)

    def test_missing_is_unknown(self):
        r = intel.evaluate(data(None), NOW)
        self.assertEqual(r["state"], intel.UNKNOWN)
        self.assertIn("last7 init", r["recommendations"][0][3])

    def test_stale_is_unknown(self):
        self.assertEqual(intel.evaluate(data(sample()), NOW + 5000)["state"], intel.UNKNOWN)
        self.assertEqual(intel.evaluate(data(sample(reset=NOW - 1, ctx=None)), NOW + 5)["state"],
                         intel.UNKNOWN)

    def test_malformed_ignored(self):
        bad = sample()
        bad["five_hour"] = {"used_pct": "lots", "resets_at": NOW + 1}
        self.assertIsNone(intel._valid(bad))
        self.assertEqual(intel.evaluate(data(bad), NOW)["state"], intel.UNKNOWN)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = store._make(root, "usage") / "s.jsonl"
            p.write_text("not json\n" + json.dumps(bad) + "\n" + json.dumps(sample()) + "\n")
            got = intel.collect(root)
            self.assertEqual(got["malformed"], 1)
            self.assertEqual(got["sample"]["t"], NOW)

    def test_classification_and_recommendations(self):
        r = intel.evaluate(data(sample(week=95)), NOW)
        self.assertEqual(r["state"], intel.CRITICAL)
        self.assertIn("last7 checkpoint", r["recommendations"][0][3])
        self.assertEqual(intel.evaluate(data(sample(ctx=70)), NOW)["state"], intel.CAUTION)
        self.assertEqual(intel.evaluate(data(sample(ctx=90)), NOW)["state"], intel.CRITICAL)
        r = intel.evaluate(data(sample(week=95)), NOW, {"quota_critical": 1, "quota_caution": 2})
        self.assertEqual(r["state"], intel.HEALTHY)

    def test_findings_recommend(self):
        f = {"kind": "repeated_failure", "level": "confirmed", "count": 3, "key": "k", "scope": ""}
        r = intel.evaluate(data(sample(), [f]), NOW)
        self.assertEqual(r["state"], intel.CAUTION)
        self.assertIn("3 times", r["recommendations"][0][1])

    def test_render_80_cols_and_labels(self):
        text = intel.render(data(sample(five=95)), NOW, plain=True)
        self.assertTrue(all(len(line) <= 80 for line in text.splitlines()))
        self.assertIn("[measured, account-wide]", text)
        self.assertIn("unavailable", intel.render(data(None), NOW, plain=True))


class CliTests(unittest.TestCase):
    def test_default_and_status_write_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            for argv in ([], ["status", "--path", d]):
                if argv:
                    code, out = run_cli(argv)
                else:  # bare `last7` inspects the current directory
                    old = os.getcwd()
                    os.chdir(d)
                    try:
                        code, out = run_cli(argv)
                    finally:
                        os.chdir(old)
                self.assertEqual(code, 0)
                self.assertIn("UNKNOWN", out)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_demo_labeled(self):
        code, out = run_cli(["status", "--demo"])
        self.assertEqual(code, 0)
        self.assertIn("DEMO DATA", out)

    def test_handoff_and_existing_commands_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            code, _ = run_cli(["handoff", "--path", d, "--dry-run"])
            self.assertEqual(code, 0)
            self.assertEqual(run_cli(["--path", d, "--dry-run"])[0], 0)  # legacy flag form
            self.assertEqual(run_cli(["checkpoints", "--path", d])[0], 0)
            self.assertEqual(run_cli(["support"])[0], 0)


if __name__ == "__main__":
    unittest.main()
