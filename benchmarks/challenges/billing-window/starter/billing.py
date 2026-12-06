"""Select invoice events for a customer's billing period."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def _parse_timestamp(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.removesuffix("Z") + "+00:00"
                                        if value.endswith("Z") else value)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("billing events must include a UTC offset")
    return value


def events_for_month(events, year, month, customer_zone):
    """Return original event records in order for the requested month."""
    zone = ZoneInfo(customer_zone)
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    next_year = year + (month == 12)
    end = datetime(next_year, month % 12 + 1, 1, tzinfo=timezone.utc)
    return [
        event for event in events
        if start <= _parse_timestamp(event["occurred_at"]).astimezone(zone) < end
    ]
