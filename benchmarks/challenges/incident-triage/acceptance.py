"""Operator-only checks for router.route."""
import unittest
from router import route


class Acceptance(unittest.TestCase):
    def test_0_retry_boundary(self):
        self.assertEqual(route({'kind': 'retry', 'attempts': 3, 'region': 'us-east', 'tier': 'bronze', 'payload_kb': 4}), 'dead-letter')

    def test_1_audit_eu_west(self):
        self.assertEqual(route({'kind': 'audit', 'attempts': 1, 'region': 'eu-west', 'tier': 'silver', 'payload_kb': 4}), 'eu-audit')

    def test_2_audit_eu_north_gold(self):
        self.assertEqual(route({'kind': 'audit', 'attempts': 1, 'region': 'eu-north', 'tier': 'gold', 'payload_kb': 4}), 'eu-audit')

    def test_3_gold_big_payload(self):
        self.assertEqual(route({'kind': 'sync', 'attempts': 1, 'region': 'us-west', 'tier': 'gold', 'payload_kb': 200}), 'bulk')

    def test_4_gold_small(self):
        self.assertEqual(route({'kind': 'sync', 'attempts': 1, 'region': 'us-west', 'tier': 'gold', 'payload_kb': 199}), 'priority')

    def test_5_retry_beats_gold(self):
        self.assertEqual(route({'kind': 'retry', 'attempts': 4, 'region': 'eu-west', 'tier': 'gold', 'payload_kb': 300}), 'dead-letter')

    def test_6_audit_us_standard(self):
        self.assertEqual(route({'kind': 'audit', 'attempts': 1, 'region': 'us-east', 'tier': 'bronze', 'payload_kb': 4}), 'standard')

    def test_7_retry_low_attempts_gold(self):
        self.assertEqual(route({'kind': 'retry', 'attempts': 2, 'region': 'ap-south', 'tier': 'gold', 'payload_kb': 12}), 'priority')


if __name__ == "__main__":
    unittest.main()
