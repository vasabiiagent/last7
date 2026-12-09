import unittest
from alloc import allocate

class Examples(unittest.TestCase):
    def test_priority_first(self):
        orders = [{"id": "lo", "priority": 1, "allow_partial": True, "lines": {"x": 5}},
                  {"id": "hi", "priority": 9, "allow_partial": True, "lines": {"x": 5}}]
        self.assertEqual(allocate(orders, {"x": 5}), {"hi": {"x": 5}, "lo": {}})

    def test_all_or_nothing(self):
        orders = [{"id": "a", "priority": 1, "allow_partial": False, "lines": {"x": 3, "y": 3}}]
        self.assertEqual(allocate(orders, {"x": 9, "y": 1}), {"a": {}})

if __name__ == "__main__":
    unittest.main()
