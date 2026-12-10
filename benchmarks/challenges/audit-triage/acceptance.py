"""Operator-only checks for ledger.apply."""
import unittest
from ledger import apply


class Acceptance(unittest.TestCase):
    def test_0_refund(self):
        self.assertEqual(apply(10000, "refund", 1000), 11000)

    def test_1_refund(self):
        self.assertEqual(apply(7, "refund", 250), 257)

    def test_2_deposit(self):
        self.assertEqual(apply(100, "deposit", 500), 600)

    def test_3_withdrawal(self):
        self.assertEqual(apply(1000, "withdrawal", 500), 500)

    def test_4_fee(self):
        self.assertEqual(apply(100, "fee", 50), 50)

    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            apply(1, "gift", 1)


if __name__ == "__main__":
    unittest.main()
