from calendar_util import month_of
from fmt import euros
from rates import to_eur


def monthly_report(rows, month):
    """Return {"total": "<euros>", "count": n} for rows in `month` (YYYY-MM)."""
    total = 0
    count = 0
    for date, currency, units, is_refund in rows:
        if month_of(date) != month:
            continue
        total += units if not is_refund else -units
        count += 1
    return {"total": euros(total), "count": count}
