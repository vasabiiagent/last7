"""Public claims must match the committed evidence (no live data needed)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Claims(unittest.TestCase):
    def test_economics_numbers_recompute_from_evidence_and_docs_state_the_limits(self):
        from benchmarks import economics144 as e
        t1 = e.tier1()
        n, l = t1["Native Claude"], t1["LAST7 Pre-APEX (reduce+gateway)"]
        self.assertEqual((n["n"], l["n"], n["accepted"], l["accepted"]), (26, 25, 26, 25))
        self.assertEqual(round(e.rel(n, l, "cost_per_accepted_usd"), 1), -25.6)
        self.assertEqual(round(e.rel(n, l, "mean_total_tokens"), 1), -34.6)
        readme = (ROOT / "README.md").read_text()
        eco = (ROOT / "docs" / "ECONOMICS.md").read_text()
        for needle in ("28.6%", "1.40x", "unmeasured", "APEX", "Not a universal claim"):
            self.assertIn(needle, readme)
        for needle in ("UNMEASURED", "NOT ESTABLISHED", "pre-APEX", "INCONCLUSIVE"):
            self.assertIn(needle, eco)
        self.assertAlmostEqual(1 / (1 - 0.286), 1.40, places=2)
        pin = json.loads((ROOT / "benchmarks/evidence/mission-14-3-5-4/live.json").read_text())
        self.assertEqual(sum(1 for s in pin["sessions"] if "label" in s), 2)

    def test_versions_agree_and_no_runtime_dependencies(self):
        import re
        from last7 import __version__
        py = (ROOT / "pyproject.toml").read_text()
        self.assertIn(f'version = "{__version__}"', py)
        self.assertIn("dependencies = []", py)
        self.assertIn(f"## {__version__} - Adaptive execution efficiency", (ROOT / "CHANGELOG.md").read_text())
        self.assertIsNotNone(re.search(rf"v{re.escape(__version__)}", (ROOT / "README.md").read_text()))

    def test_release_artifacts_hold_no_user_paths_or_credentials(self):
        import re
        pat = re.compile(r"/Users/[a-z]|sk-ant-|ghp_[A-Za-z0-9]|BEGIN [A-Z ]*PRIVATE KEY|mehradarb")
        for rel in ("docs/ECONOMICS.md", "docs/ARCHITECTURE.md", "docs/examples/economics-demo.html", "README.md", "CHANGELOG.md", "benchmarks/evidence/mission-14-4/economics.json",
                    "benchmarks/evidence/mission-14-3-5-4/live.json", "benchmarks/evidence/mission-14-3-5-2/live.json"):
            self.assertIsNone(pat.search((ROOT / rel).read_text()), rel)


if __name__ == "__main__":
    unittest.main()
