"""Mission 14.1.3: the second review workload is deterministic, large enough to exceed host persistence, and its ground truth matches the fixture."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "benchmarks" / "challenges" / "diff-review-b"


def load(name):
    spec = importlib.util.spec_from_file_location("b_" + name, D / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Second(unittest.TestCase):
    def test_truth_lines_size_and_starter_scores_zero(self):
        sys.dont_write_bytecode = True
        fx = load("fixture")
        sys.path.insert(0, str(D / "starter"))
        sys.modules.pop("review", None)
        import review  # noqa: F401
        acc = load("acceptance")
        marks = {"withdraw-boundary": "amount < self.balance", "transfer-order": "src.withdraw(amount)", "fee-tier-boundary": "amount > threshold",
                 "rate-inverted": "amount * table[src] / table[dst]", "last-entry-dropped": "entries[-count:-1]"}
        for name, (f, line, _) in acc.DEFECTS.items():
            self.assertIn(marks[name], fx.HEAD_FILES[f].split("\n")[line - 1], name)
        d = tempfile.mkdtemp()
        fx.build(d)
        diff = subprocess.run(["git", "diff", "review-base", "review-head"], cwd=d, capture_output=True, text=True).stdout
        self.assertGreater(len(diff), 30000)
        r = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromModule(acc).run(r)
        self.assertEqual(len(r.failures), 5)


if __name__ == "__main__":
    unittest.main()
