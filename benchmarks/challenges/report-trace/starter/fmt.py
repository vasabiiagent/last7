"""Formatting. Correct; do not change."""


def euros(minor_units):
    sign = "-" if minor_units < 0 else ""
    whole, cents = divmod(abs(minor_units), 100)
    return f"{sign}{whole}.{cents:02d}"
