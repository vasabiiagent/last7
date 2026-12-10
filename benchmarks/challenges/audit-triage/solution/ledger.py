"""Balance arithmetic, in cents."""


def apply(balance, kind, amount):
    if kind in ("deposit", "refund"):
        return balance + amount
    if kind in ("withdrawal", "fee"):
        return balance - amount
    raise ValueError(f"unknown transaction kind: {kind}")
