"""Mission 14.1.2: the diff-review fixture is deterministic and the grader's ground truth matches it."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "benchmarks" / "challenges" / "diff-review"


def load(name):
    sys.path.insert(0, str(D))
    spec = importlib.util.spec_from_file_location(name, D / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


class Fixture(unittest.TestCase):
    def test_ground_truth_lines_and_determinism(self):
        fx = load("fixture")
        starter = D / "starter" / "review.py"
        sys.path.insert(0, str(D / "starter"))
        spec = importlib.util.spec_from_file_location("review", starter)
        sys.dont_write_bytecode = True
        sys.modules["review"] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules["review"])
        acc = load("acceptance")
        marks = {"bulk-boundary": "qty > BULK", "reserve-before-check": "self._reserved[sku] = self._reserved.get(sku, 0) + qty",
                 "total-rounding": "total = round(subtotal + tax)", "expiry-boundary": "now > token", "first-band-skipped": "range(1, len", "mutable-default": "seen=[]"}
        for name, (f, line, _) in acc.DEFECTS.items():
            self.assertIn(marks[name], fx.HEAD_FILES[f].split("\n")[line - 1], name)
        hashes = []
        for _ in range(2):
            d = tempfile.mkdtemp()
            fx.build(d)
            hashes.append(subprocess.run(["git", "rev-parse", "review-head", "review-base"], cwd=d, capture_output=True, text=True).stdout)
        self.assertEqual(hashes[0], hashes[1])
        diff = subprocess.run(["git", "diff", "review-base", "review-head"], cwd=d, capture_output=True, text=True).stdout
        self.assertGreater(len(diff), 30000)
        self.assertEqual(diff.count("new file mode"), 4)
        empty = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromModule(acc).run(empty)
        self.assertEqual(len(empty.failures), 6)   # the untouched starter scores 0/6


if __name__ == "__main__":
    unittest.main()
