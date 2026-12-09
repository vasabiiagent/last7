"""Operator-only checks for allocate."""
import unittest
from alloc import allocate

def o(i, p, part, **lines):
    return {"id": i, "priority": p, "allow_partial": part, "lines": lines}

class Acceptance(unittest.TestCase):
    def test_priority_and_tie_order(self):
        r = allocate([o("a", 1, True, x=2), o("b", 5, True, x=2), o("c", 5, True, x=2)], {"x": 3})
        self.assertEqual(r, {"a": {}, "b": {"x": 2}, "c": {"x": 1}})
        self.assertEqual(list(r), ["a", "b", "c"])

    def test_failed_atomic_order_leaves_stock(self):
        r = allocate([o("big", 9, False, x=5, y=5), o("small", 1, True, x=2)], {"x": 4, "y": 9})
        self.assertEqual(r, {"big": {}, "small": {"x": 2}})

    def test_stock_not_mutated(self):
        stock = {"x": 3}
        allocate([o("a", 1, True, x=3)], stock)
        self.assertEqual(stock, {"x": 3})

    def test_unknown_sku_and_empty(self):
        self.assertEqual(allocate([o("a", 1, True, nope=2)], {}), {"a": {}})
        self.assertEqual(allocate([], {"x": 1}), {})

    def test_atomic_success(self):
        self.assertEqual(allocate([o("a", 1, False, x=2, y=1)], {"x": 2, "y": 1}), {"a": {"x": 2, "y": 1}})

if __name__ == "__main__":
    unittest.main()
