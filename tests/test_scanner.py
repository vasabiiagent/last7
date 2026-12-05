import os
import unittest

from last7 import scanner
from tests.helpers import TempDirCase, needs_git


class ScannerTests(TempDirCase):
    def test_empty_project(self):
        r = scanner.scan(self.root)
        self.assertEqual(r["total_files"], 0)
        self.assertEqual(r["structure"], [])

    def test_standard_project(self):
        self.write("src/app.py", "# TODO: fix\nprint(1)\n")
        self.write("src/pkg/util.py", "# FIXME later\n")
        self.write("pyproject.toml")
        self.write("README.md")
        r = scanner.scan(self.root)
        self.assertEqual(r["languages"]["Python"], 2)
        self.assertIn("pyproject.toml", r["configs"])
        self.assertEqual(r["todo_total"], 2)
        self.assertIn(("src/app.py", 1, "TODO", "high"), r["todos"])
        self.assertTrue(any(s.startswith("src/ ") for s in r["structure"]))

    def test_todo_line_text_not_copied(self):
        self.write("a.py", "# TODO: use key hunter2secret\n")
        r = scanner.scan(self.root)
        self.assertNotIn("hunter2secret", str(r))

    def test_excluded_and_sensitive(self):
        self.write("node_modules/x.js")
        self.write(".venv/lib.py")
        self.write(".env", "A=1")
        self.write("secrets/k.txt")
        self.write("deploy.pem")
        self.write("ok.py")
        r = scanner.scan(self.root)
        self.assertEqual(r["files"], ["ok.py"])

    def test_binary_excluded(self):
        (self.root / "blob.dat").write_bytes(b"ab\0cd")
        (self.root / "img.png").write_bytes(b"\x89PNG")
        self.write("ok.py")
        r = scanner.scan(self.root)
        self.assertEqual(r["files"], ["ok.py"])
        self.assertEqual(r["skipped"]["binary"], 2)

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlinks")
    def test_symlinks_excluded(self):
        self.write("real.py")
        try:
            os.symlink(self.root / "real.py", self.root / "link.py")
            os.symlink(self.root, self.root / "linkdir")
        except OSError:
            self.skipTest("cannot create symlinks")
        r = scanner.scan(self.root)
        self.assertEqual(r["files"], ["real.py"])

    def test_large_file_not_scanned_for_todos(self):
        self.write("big.txt", "TODO\n" + "x" * (scanner.MAX_TEXT_BYTES + 10))
        r = scanner.scan(self.root)
        self.assertEqual(r["todo_total"], 0)
        self.assertEqual(r["total_files"], 1)

    def test_file_limit(self):
        for i in range(5):
            self.write(f"f{i}.py")
        r = scanner.scan(self.root, max_files=3)
        self.assertEqual(r["total_files"], 3)
        self.assertTrue(r["truncated"])

    @needs_git
    def test_gitignore_respected(self):
        self.git("init", "-q")
        self.write(".gitignore", "ignored.py\n")
        self.write("ignored.py")
        self.write("kept.py")
        r = scanner.scan(self.root)
        self.assertIn("kept.py", r["files"])
        self.assertNotIn("ignored.py", r["files"])
        self.assertTrue(r["used_gitignore"])


if __name__ == "__main__":
    unittest.main()
