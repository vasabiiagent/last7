import subprocess
import unittest
from unittest import mock

from last7 import git
from tests.helpers import TempDirCase, needs_git


class GitTests(TempDirCase):
    def test_not_a_repo(self):
        self.assertIsNone(git.collect(self.root))

    def test_git_unavailable(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(git.collect(self.root))
            self.assertIsNone(git.list_files(self.root))

    def test_timeout_handled(self):
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("git", 1)):
            self.assertIsNone(git.run(self.root, "status"))

    @needs_git
    def test_repo_without_commits(self):
        self.git("init", "-q")
        self.write("a.py")
        info = git.collect(self.root)
        self.assertIsNotNone(info)
        self.assertIsNone(info["commit"])
        self.assertEqual(info["recent_commits"], [])
        self.assertEqual(info["untracked"], ["a.py"])

    @needs_git
    def test_modified_staged_deleted(self):
        self.git("init", "-q")
        self.write("a.py", "1\n")
        self.write("b.py", "1\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "init")
        self.write("a.py", "2\n")
        (self.root / "b.py").unlink()
        self.write("c.py")
        self.git("add", "c.py")
        self.write(".env", "SECRET=1\n")
        info = git.collect(self.root)
        self.assertEqual(info["modified"], ["a.py"])
        self.assertEqual(info["deleted"], ["b.py"])
        self.assertEqual(info["added"], ["c.py"])
        self.assertEqual(info["staged"], ["c.py"])
        self.assertEqual(len(info["recent_commits"]), 1)
        self.assertNotIn(".env", info["untracked"])
        self.assertEqual(info["hidden_sensitive"], 1)
        self.assertIn("1 file changed", info["diffstat_unstaged"] + info["diffstat_staged"])


if __name__ == "__main__":
    unittest.main()
