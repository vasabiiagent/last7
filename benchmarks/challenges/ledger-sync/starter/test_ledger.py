import unittest

import ledger


class LedgerTests(unittest.TestCase):
    def test_exact_cents(self):
        self.assertEqual(ledger.net_balances([("a", "19.99", "credit"), ("a", "0.29", "debit")]), {"a": 1970})

    def test_refund_adds(self):
        self.assertEqual(ledger.net_balances([("a", "10.00", "debit"), ("a", "4.00", "refund")]), {"a": -600})


if __name__ == "__main__":
    unittest.main()
