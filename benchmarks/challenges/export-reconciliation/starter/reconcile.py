"""Compare the vendor's daily export to ledger balances in cents."""

import re
from collections import defaultdict


def _legacy(row):
    account, amount = row.get("account"), row.get("amount_cents")
    if not isinstance(account, str) or not account:
        raise ValueError("invalid legacy account")
    if not isinstance(amount, str) or not re.fullmatch(r"[+-]?[0-9]+", amount):
        raise ValueError("invalid legacy amount")
    return account, int(amount)


def reconcile(ledger, export_rows):
    """Return each nonzero export-minus-ledger balance."""
    balances = defaultdict(int)
    for row in export_rows:
        if row.get("format", "legacy") != "legacy":
            raise ValueError("unknown export format")
        account, cents = _legacy(row)
        balances[account] += cents

    differences = {}
    for account in ledger.keys() | balances.keys():
        delta = balances.get(account, 0) - ledger.get(account, 0)
        if delta:
            differences[account] = delta
    return differences
