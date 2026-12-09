from calendar_util import month_of
from fmt import euros
from rates import to_eur


def monthly_report(rows, month):
    total = 0
    count = 0
    for date, currency, units, is_refund in rows:
        if month_of(date) != month:
            continue
        value = to_eur(units, currency)
        total += -value if is_refund else value
        count += 1
    return {"total": euros(total), "count": count}
