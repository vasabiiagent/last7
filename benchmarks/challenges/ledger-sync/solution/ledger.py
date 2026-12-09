"""Net account balances from a transaction list."""
from decimal import Decimal, InvalidOperation

SIGN = {"credit": 1, "refund": 1, "debit": -1}


def net_balances(entries):
    totals = {}
    for account, amount, kind in entries:
        if kind not in SIGN:
            raise ValueError("unknown kind")
        try:
            value = Decimal(str(amount))
        except InvalidOperation:
            raise ValueError("amount must be finite and positive") from None
        if not value.is_finite() or value <= 0:
            raise ValueError("amount must be finite and positive")
        cents = int(value.scaleb(2).to_integral_value())
        totals[account] = totals.get(account, 0) + SIGN[kind] * cents
    return totals
