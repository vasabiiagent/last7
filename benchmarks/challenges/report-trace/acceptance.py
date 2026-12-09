"""Operator-only checks for monthly_report."""
import unittest
from report import monthly_report

class Acceptance(unittest.TestCase):
    def test_mixed_currencies(self):
        rows = [("2025-03-01", "usd", 1000, False), ("2025-03-09", "gbp", 200, False), ("2025-04-01", "eur", 5, False)]
        self.assertEqual(monthly_report(rows, "2025-03"), {"total": "11.54", "count": 2})

    def test_refund_subtracts_converted(self):
        rows = [("2025-03-01", "eur", 5000, False), ("2025-03-02", "usd", 1000, True)]
        self.assertEqual(monthly_report(rows, "2025-03"), {"total": "40.80", "count": 2})

    def test_negative_and_empty(self):
        self.assertEqual(monthly_report([("2025-03-02", "eur", 150, True)], "2025-03"), {"total": "-1.50", "count": 1})
        self.assertEqual(monthly_report([], "2025-03"), {"total": "0.00", "count": 0})

    def test_sample_data(self):
        from data import ROWS
        out = monthly_report(ROWS, "2025-05")
        self.assertEqual(out["count"], sum(1 for r in ROWS if r[0].startswith("2025-05")))
        self.assertRegex(out["total"], r"^-?\d+\.\d{2}$")

if __name__ == "__main__":
    unittest.main()
