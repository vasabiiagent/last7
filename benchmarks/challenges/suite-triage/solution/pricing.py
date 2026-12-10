"""Order pricing in integer cents."""


def quote(unit_cents, qty, discount_pct, tax_bp):
    """Total in cents: line subtotal, percent discount, then tax in basis points on the discounted amount.

    Fractions of a cent round half up. qty must be positive and discount_pct within 0..100.
    """
    if qty <= 0:
        raise ValueError("qty must be positive")
    if not 0 <= discount_pct <= 100:
        raise ValueError("discount out of range")
    subtotal = unit_cents * qty
    net = subtotal - (subtotal * discount_pct + 50) // 100
    return net + (net * tax_bp + 5000) // 10000
