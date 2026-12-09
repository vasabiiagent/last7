"""Currency conversion to EUR minor units. Correct; do not change."""
TO_EUR = {"eur": (1, 1), "usd": (92, 100), "gbp": (117, 100)}


def to_eur(minor_units, currency):
    num, den = TO_EUR[currency]
    return (minor_units * num + den // 2) // den
