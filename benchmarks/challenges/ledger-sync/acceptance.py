"""Operator-only checks for net_balances."""
from decimal import Decimal
import unittest

import ledger


class LedgerAcceptance(unittest.TestCase):
    def test_exact_cents(self):
        rows = [("a", "19.99", "credit"), ("a", "0.29", "debit"), ("b", Decimal("0.10"), "credit"), ("b", 0.2, "credit")]
        self.assertEqual(ledger.net_balances(rows), {"a": 1970, "b": 30})

    def test_refund_adds_and_order(self):
        rows = [("z", "1.00", "debit"), ("a", "2.50", "credit"), ("z", "0.40", "refund")]
        out = ledger.net_balances(rows)
        self.assertEqual(list(out.items()), [("z", -60), ("a", 250)])

    def test_unknown_kind(self):
        with self.assertRaisesRegex(ValueError, "^unknown kind$"):
            ledger.net_balances([("a", "1", "gift")])

    def test_invalid_amounts(self):
        for bad in ("NaN", "Infinity", "0", "-1", "abc"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "^amount must be finite and positive$"):
                    ledger.net_balances([("a", bad, "credit")])

    def test_input_not_consumed_twice_and_empty(self):
        self.assertEqual(ledger.net_balances([]), {})
        self.assertEqual(ledger.net_balances(iter([("a", 5, "credit")])), {"a": 500})


if __name__ == "__main__":
    unittest.main()
