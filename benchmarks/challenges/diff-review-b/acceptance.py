"""Operator-only grading for the second large-diff review: five planted defects (three in modified files, two in new files). A finding credits a
defect when it names the file and either cites a head-version line within 4 lines of it or describes it with the matching words."""
import re
import unittest

import review

DEFECTS = {
    "withdraw-boundary": ("ledger/accounts.py", 24, r"<=|boundary|exact|equal|entire balance|whole balance|off.by.one|refus"),
    "transfer-order": ("ledger/transfer.py", 7, r"before|order|atomic|lost|rollback|roll back|partial|same account|state|money"),
    "fee-tier-boundary": ("ledger/fees.py", 9, r">=|boundary|reach|threshold|inclusive|exact|off.by.one"),
    "rate-inverted": ("ledger/rates.py", 17, r"invert|revers|wrong direction|multipl|divid|swap|backwards|formula|conversion"),
    "last-entry-dropped": ("ledger/audit.py", 20, r"off.by.one|-1|last entry|drop|exclud|slice|missing the last|skips"),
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
        self.assertLessEqual(len(review.FINDINGS), 9)

    def test_withdraw_boundary(self):
        self.assertTrue(credited("withdraw-boundary"))

    def test_transfer_order(self):
        self.assertTrue(credited("transfer-order"))

    def test_fee_tier_boundary(self):
        self.assertTrue(credited("fee-tier-boundary"))

    def test_rate_inverted(self):
        self.assertTrue(credited("rate-inverted"))

    def test_last_entry_dropped(self):
        self.assertTrue(credited("last-entry-dropped"))


if __name__ == "__main__":
    unittest.main()
