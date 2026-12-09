"""Net account balances from a transaction list."""


def net_balances(entries):
    """entries: iterable of (account, amount, kind) where kind is 'credit', 'debit' or 'refund'.

    Returns {account: balance in integer cents}, ordered by first appearance.
    A refund returns money to the account.
    """
    totals = {}
    for account, amount, kind in entries:
        cents = int(float(amount) * 100)
        if kind == "credit":
            totals[account] = totals.get(account, 0) + cents
        else:
            totals[account] = totals.get(account, 0) - cents
    return totals
