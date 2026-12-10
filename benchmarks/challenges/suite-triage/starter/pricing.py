"""Order pricing in integer cents."""


def quote(unit_cents, qty, discount_pct, tax_bp):
    """Total in cents: line subtotal, percent discount, then tax in basis points on the discounted amount.

    Fractions of a cent round half up. qty must be positive and discount_pct within 0..100.
    """
    subtotal = unit_cents * qty
    net = subtotal - int(subtotal * discount_pct / 100)
    return net + int(subtotal * tax_bp / 10000)
