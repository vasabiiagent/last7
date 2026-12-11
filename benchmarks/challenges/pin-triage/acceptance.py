"""Operator-only checks for resolver.resolve and resolver.canonical."""
import unittest
from resolver import canonical, resolve


class Acceptance(unittest.TestCase):
    def test_0_two_digit_minor(self):
        self.assertEqual(resolve("^2", ["2.9.0", "2.10.0", "2.1.0", "3.0.0"]), "2.10.0")

    def test_1_two_digit_patch(self):
        self.assertEqual(resolve("^1", ["1.4.9", "1.4.12", "1.4.2"]), "1.4.12")

    def test_2_plain(self):
        self.assertEqual(resolve("^1", ["1.4.2"]), "1.4.2")

    def test_3_alias_plain(self):
        self.assertEqual(canonical("web-client-17"), "pkg-0017")

    def test_4_alias_case_and_dot(self):
        self.assertEqual(canonical("Pkg-0117-Legacy."), "pkg-0117")

    def test_5_alias_case(self):
        self.assertEqual(canonical("Edge-Proxy-204"), "pkg-0204")

    def test_6_unknown_passthrough(self):
        self.assertEqual(canonical("nothing-here"), "nothing-here")


if __name__ == "__main__":
    unittest.main()
