import json
import tempfile
import unittest
from pathlib import Path

from benchmarks import screen


class Screen(unittest.TestCase):
    def test_design_balance(self):
        b = screen.balance()
        self.assertTrue(b["each_arm_in_4_distinct_positions"] and b["each_row_all_arms_once"])
        self.assertEqual(b["repeated_predecessor_pairs"], 1)

    def test_budget_cap_counts_failed_attempts_and_reserves_worst_case(self):
        root = Path(tempfile.mkdtemp())
        for i, (cost, status) in enumerate([(0.9, "failed"), (0.7, "passed")]):
            d = root / f"suite-triage-0{i}-A"
            d.mkdir()
            (d / "result.json").write_text(json.dumps({"status": "complete", "metrics": {"estimated_cost_usd": cost}, "acceptance": {"status": status}}))
        ok, spent = screen.may_start(root)
        self.assertAlmostEqual(spent, 1.6)
        self.assertTrue(ok)                       # 1.6 + 0.40 <= 2.00
        (root / "suite-triage-02-A").mkdir()
        (root / "suite-triage-02-A" / "result.json").write_text(json.dumps({"metrics": {"estimated_cost_usd": 0.01}}))
        self.assertFalse(screen.may_start(root)[0])
        rep = screen.report.__doc__
        self.assertIn("ALL attempts", rep)


if __name__ == "__main__":
    unittest.main()
