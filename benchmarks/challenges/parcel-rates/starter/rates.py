"""Parcel quotes in integer cents."""

from decimal import Decimal, ROUND_CEILING


def quote_standard(weight_kg, zone, *, residential=False):
    """Calculate the standard service price."""
    weight = Decimal(str(weight_kg))
    if not weight.is_finite() or weight <= 0:
        raise ValueError("weight must be finite and positive")
    if zone not in ("local", "remote"):
        raise ValueError("unknown zone")
    units = int((weight * 2).to_integral_value(rounding=ROUND_CEILING))
    price = 440 + units * 85
    if zone == "remote":
        price = (price * 115 + 99) // 100
    return price + (125 if residential else 0)


def quote_express(weight_kg, zone, *, residential=False):
    """Calculate the express service price."""
    weight = Decimal(str(weight_kg))
    if not weight.is_finite() or weight <= 0:
        raise ValueError("weight must be finite and positive")
    if zone not in ("local", "remote"):
        raise ValueError("unknown zone")
    units = int((weight * 2).to_integral_value(rounding=ROUND_CEILING))
    price = 950 + units * 160
    if zone == "remote":
        price = (price * 115 + 99) // 100
    return price + (125 if residential else 0)
