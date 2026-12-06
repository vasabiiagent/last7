import copy
import unittest

from reconcile import reconcile


def vendor(tx_id, account="west", amount="12.00", status="posted"):
    return {"format": "v2", "transaction_id": tx_id, "account_id": account,
            "amount": amount, "status": status}


class Reconciliation(unittest.TestCase):
    def test_legacy_rows_preserve_identifiers_and_multiplicity(self):
        row = {"account": " west ", "amount_cents": "+12"}
        self.assertEqual(reconcile({"west": 8}, [row, {**row, "format": "legacy"}]),
                         {" west ": 24, "west": -8})

    def test_mixed_export_and_one_sided_accounts(self):
        ledger = {"west": 1965, "old": 100}
        rows = [{"account": "west", "amount_cents": "1200"}, vendor(" tx-31 "),
                vendor("tx-31", " west ", "12.0"), vendor("tx-32", amount="4.35", status="reversed"),
                vendor("tx-33", "east", amount="1000.00", status="pending"),
                vendor("tx-34", "north", amount="10.05")]
        ledger_before, rows_before = copy.deepcopy((ledger, rows))
        self.assertEqual(reconcile(ledger, iter(rows)), {"old": -100, "north": 1005})
        self.assertEqual((ledger, rows), (ledger_before, rows_before))

    def test_exact_cents_and_status(self):
        rows = [vendor("a", amount="90071992547409.93"), vendor("b", amount="0.02", status="reversed"),
                vendor("c", amount="1")]
        self.assertEqual(reconcile({}, rows), {"west": 9007199254741091})

    def test_replays_and_conflicts_use_normalized_values(self):
        row = vendor("x", status="pending")
        self.assertEqual(reconcile({}, [row, vendor(" x ", " west ", "12", "pending")]), {})
        for conflicting in (vendor("x"), vendor("x", "east", status="pending"),
                            vendor("x", amount="12.01", status="pending")):
            with self.subTest(row=conflicting), self.assertRaises(ValueError):
                reconcile({}, [row, conflicting])

    def test_invalid_decimal_and_unknown_status(self):
        for amount in ("-1", "1.001", "1.", ".99", "+1", " 2", "１２", "1e2", None):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                reconcile({}, [vendor("x", amount=amount, status="pending")])
        with self.assertRaises(ValueError):
            reconcile({}, [vendor("x", status="void")])

    def test_missing_fields_and_unknown_format(self):
        valid = vendor("x")
        for key in ("account_id", "transaction_id", "status", "amount"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                reconcile({}, [{k: v for k, v in valid.items() if k != key}])
        for row in ({**valid, "format": "v3"}, {**valid, "account_id": " "},
                    {**valid, "transaction_id": " "}, {"account": "x", "amount_cents": "1.0"}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                reconcile({}, [row])
