"""Operator-only checks for slugify."""
import unittest
from slug import slugify

class Acceptance(unittest.TestCase):
    def test_runs(self):
        self.assertEqual(slugify("Hello,  World!"), "hello-world")
        self.assertEqual(slugify("--A_b--"), "a-b")

    def test_edges(self):
        self.assertEqual(slugify(""), "")
        self.assertEqual(slugify("!!!"), "")
        self.assertEqual(slugify("x"), "x")

if __name__ == "__main__":
    unittest.main()
