"""Operator-only checks for local billing boundaries."""

import unittest
from datetime import datetime, timedelta, timezone

from billing import events_for_month


def events(*timestamps):
    return [{"id": number, "occurred_at": value} for number, value in enumerate(timestamps)]


class BillingWindowTests(unittest.TestCase):
    def test_spring_dst_changes_the_offset_at_utc_boundaries(self):
        rows = events("2025-04-01T04:00:00Z", "2025-04-01T03:59:59Z",
                      "2025-03-01T04:59:59Z", "2025-03-01T05:00:00Z")
        found = events_for_month(iter(rows), 2025, 3, "America/New_York")
        self.assertEqual(found, [rows[1], rows[3]])
        self.assertIs(found[0], rows[1])

    def test_east_of_utc_and_year_rollover(self):
        rows = events("2024-11-30T15:00:00Z", "2024-12-31T15:00:00Z",
                      "2024-11-30T14:59:59Z", "2024-12-31T14:59:59Z")
        self.assertEqual(events_for_month(rows, 2024, 12, "Asia/Tokyo"), rows[::3])

    def test_aware_datetime_and_explicit_offset(self):
        zone = timezone(timedelta(hours=2))
        rows = events(datetime(2024, 2, 1, 2, tzinfo=zone), "2024-03-01T01:59:59+02:00")
        self.assertEqual(events_for_month(rows, 2024, 2, "UTC"), rows)

    def test_naive_datetime_and_string_still_raise(self):
        for timestamp in (datetime(2025, 3, 10), "2025-03-10T12:00:00"):
            with self.subTest(timestamp=timestamp), self.assertRaises(ValueError):
                events_for_month(events(timestamp), 2025, 3, "UTC")
