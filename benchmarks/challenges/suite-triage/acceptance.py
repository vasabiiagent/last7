"""Operator-only checks for pricing.quote."""
import unittest
from pricing import quote


class Acceptance(unittest.TestCase):
    def test_0_half_up_discount(self):
        self.assertEqual(quote(5, 1, 10, 0), 4)

    def test_1_tax_on_discounted(self):
        self.assertEqual(quote(1000, 3, 25, 825), 2436)

    def test_2_half_up_tax(self):
        self.assertEqual(quote(19, 7, 12, 725), 125)

    def test_3_full_discount(self):
        self.assertEqual(quote(4999, 9, 100, 2000), 0)

    def test_4_large(self):
        self.assertEqual(quote(10001, 40, 33, 1000), 294830)

    def test_5_bad_qty(self):
        for qty in (0, -3):
            with self.assertRaises(ValueError):
                quote(100, qty, 0, 0)

    def test_6_bad_discount(self):
        for pct in (-1, 101):
            with self.assertRaises(ValueError):
                quote(100, 1, pct, 0)

    def test_7_zero_everything_valid(self):
        self.assertEqual(quote(0, 1, 0, 0), 0)


if __name__ == "__main__":
    unittest.main()
