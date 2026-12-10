"""Mission 14.1: format-aware git diff / git log and pytest -v folding. Synthetic data only."""
import unittest

from last7 import reduce

REF = "/p/.last7/runtime/spill/0123456789abcdef01234567.txt"


def diff(nfiles=8, lines=60):
    out = []
    for f in range(nfiles):
        out += [f"diff --git a/src/m{f}.py b/src/m{f}.py", "index 1111111..2222222 100644", f"--- a/src/m{f}.py", f"+++ b/src/m{f}.py", "@@ -1,5 +1,%d @@ def f()" % lines]
        out += [" context line %d" % i for i in range(3)] + ["-removed_%d_marker" % f] + ["+added line %d of file %d" % (i, f) for i in range(lines)]
    return "\n".join(out) + "\n"


def log(n=12):
    out = []
    for i in range(n):
        out += [f"commit {i:040x}", "Author: A <a@x>", "Date:   Mon Jan 1 00:00:00 2026", "", f"    subject number {i}", ""]
        out += ["    body line %d %s" % (j, "x" * 80) for j in range(6)] + [""]
        out += [f" f{k}.py | {k + 1} ++" for k in range(9)] + [" 9 files changed, 45 insertions(+)", ""]
    return "\n".join(out)


class Git(unittest.TestCase):
    def test_diff_keeps_every_file_hunk_and_deletion(self):
        t = diff()
        v = reduce.reduce(t, REF, 0)
        self.assertLess(len(v), len(t) / 2)
        for f in range(8):
            self.assertIn(f"diff --git a/src/m{f}.py b/src/m{f}.py", v)
            self.assertIn(f"-removed_{f}_marker", v)
        self.assertEqual(v.count("@@ -1,5 +1,60 @@"), 8)
        self.assertIn(REF, v)

    def test_diff_fails_open_on_malformed_input(self):
        self.assertIsNone(reduce._git_diff(["junk", "diff --git a/x b/x", "diff --git a/y b/y"]))

    def test_log_keeps_every_commit_and_subject(self):
        t = log()
        v = reduce.reduce(t, REF, 0)
        self.assertLess(len(v), len(t))
        for i in range(12):
            self.assertIn(f"commit {i:040x}", v)
            self.assertIn(f"subject number {i}", v)
            self.assertIn("9 files changed", v)

    def test_pytest_verbose_pass_folds_but_failures_survive(self):
        ls = ["tests/t.py::test_%d PASSED [%3d%%]" % (i, i) for i in range(200)]
        ls[50] = "tests/t.py::test_50 FAILED [ 25%]"
        ls[60] = "tests/t.py::test_60 SKIPPED [ 30%]"
        t = "\n".join(ls + ["== 1 failed, 197 passed in 1s =="])
        v = reduce.reduce(t, REF, 0)
        self.assertIn("test_50 FAILED", v)
        self.assertIn("test_60 SKIPPED", v)
        self.assertIn("197 passed", v)
        self.assertLess(len(v), len(t) / 3)


if __name__ == "__main__":
    unittest.main()
