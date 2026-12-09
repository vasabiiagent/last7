"""Month helpers. Correct; do not change."""


def month_of(iso_date):
    year, month, _ = iso_date.split("-")
    return f"{year}-{month}"


def previous_month(key):
    year, month = map(int, key.split("-"))
    return f"{year - 1}-12" if month == 1 else f"{year}-{month - 1:02d}"
