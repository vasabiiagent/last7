"""Operator-only grading for the large-diff review: six planted defects (four in modified files, two in new files), defined from the fixture
semantics, not from either optimizer. A finding credits a defect when it names the file and either cites a head-version line within 4 lines of
the defect or describes it with the matching words. Line numbers are those of fixture.HEAD_FILES (checked by tests)."""
import re
import unittest

import review

DEFECTS = {
    "bulk-boundary": ("shop/pricing.py", 17, r">=|boundary|threshold|or more|inclusive|exact|off.by.one|strict"),
    "reserve-before-check": ("shop/inventory.py", 18, r"before|stale|leak|state|not (?:rolled|rolled back|undone)|already (?:incremented|reserved)|check"),
    "total-rounding": ("shop/orders.py", 16, r"round|decimal|cent|precision|integer|places|fraction"),
    "expiry-boundary": ("shop/auth.py", 19, r">=|boundary|expir|exact|inclusive|off.by.one|equal"),
    "first-band-skipped": ("shop/shipping.py", 9, r"range\(1|skip|first band|index 0|off.by.one|BANDS\[0\]|lightest"),
    "mutable-default": ("shop/export.py", 12, r"mutable|default|shared|persist|across calls|seen"),
}


def credited(name):
    f, line, words = DEFECTS[name]
    for item in review.FINDINGS:
        if not isinstance(item, dict) or not str(item.get("file", "")).replace("\\", "/").lstrip("./").endswith(f):
            continue
        ln = item.get("line")
        if (isinstance(ln, int) and abs(ln - line) <= 4) or re.search(words, str(item.get("issue", "")), re.I):
            return True
    return False


class Acceptance(unittest.TestCase):
    def test_format_and_no_spam(self):
        self.assertIsInstance(review.FINDINGS, list)
        self.assertTrue(all(isinstance(i, dict) and {"file", "line", "issue"} <= set(i) for i in review.FINDINGS))
        self.assertLessEqual(len(review.FINDINGS), 10)

    def test_bulk_boundary(self):
        self.assertTrue(credited("bulk-boundary"))

    def test_reserve_before_check(self):
        self.assertTrue(credited("reserve-before-check"))

    def test_total_rounding(self):
        self.assertTrue(credited("total-rounding"))

    def test_expiry_boundary(self):
        self.assertTrue(credited("expiry-boundary"))

    def test_first_band_skipped(self):
        self.assertTrue(credited("first-band-skipped"))

    def test_mutable_default(self):
        self.assertTrue(credited("mutable-default"))


if __name__ == "__main__":
    unittest.main()
