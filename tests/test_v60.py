import os
import tempfile
import unittest
from pathlib import Path

from last7 import timemachine as tm
from tests.helpers import TempDirCase


class TimeMachineTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.write("a.py", "one\n")
        self.write(".env", "SECRET=1\n")
        self.write("key.pem", "k\n")
        self.write("img.png", "x")
        self.write("node_modules/x.js", "x")
        (self.root / "link").symlink_to(self.root / "a.py")
        self.dest = Path(tempfile.mkdtemp()) / "out"

    def test_exclusions(self):
        s = tm.snapshot(self.root)
        self.assertEqual(list(s["files"]), ["a.py"])

    def test_integrity_and_dedup(self):
        s1 = tm.snapshot(self.root)
        self.assertEqual(tm.verify(self.root, s1), [])
        s2 = tm.snapshot(self.root)
        self.assertEqual(s2["new_bytes"], 0)
        self.assertEqual(s2["changed"], 0)
        self.write("a.py", "two\n")
        s3 = tm.snapshot(self.root)
        self.assertEqual(s3["modified"], ["a.py"])
        self.assertEqual(s3["new_bytes"], 4)
        self.assertIsNone(tm.snapshot(self.root, auto=True))

    def test_tamper_detected(self):
        s = tm.snapshot(self.root)
        obj = self.root / ".last7/timeline/objects" / s["files"]["a.py"]["sha"]
        obj.write_bytes(b"evil")
        self.assertTrue(tm.verify(self.root, s))
        with self.assertRaises(tm.TimeError):
            tm.restore(self.root, s, self.dest)
        self.assertFalse(self.dest.exists())

    def test_safe_restore_preserves_original(self):
        s = tm.snapshot(self.root)
        self.write("a.py", "changed\n")
        self.assertEqual(tm.restore(self.root, s, self.dest), 1)
        self.assertEqual((self.dest / "a.py").read_text(), "one\n")
        self.assertEqual((self.root / "a.py").read_text(), "changed\n")
        self.assertFalse(os.access(self.dest / "a.py", os.X_OK))

    def test_bad_destinations(self):
        s = tm.snapshot(self.root)
        for bad in (self.root, self.root / "sub", self.root.parent):
            with self.assertRaises(tm.TimeError):
                tm.restore(self.root, s, bad)
        full = Path(tempfile.mkdtemp())
        (full / "f").write_text("x")
        with self.assertRaises(tm.TimeError):
            tm.restore(self.root, s, full)

    def test_path_traversal_rejected(self):
        s = tm.snapshot(self.root)
        s["files"]["../evil"] = s["files"]["a.py"]
        self.assertTrue(any("unsafe" in p for p in tm.verify(self.root, s)))
        with self.assertRaises(tm.TimeError):
            tm.restore(self.root, s, self.dest)
        self.assertFalse((self.dest.parent / "evil").exists())

    def test_storage_limits(self):
        old = tm.MAX_STORE_BYTES, tm.MAX_SNAPSHOTS
        self.addCleanup(lambda: (setattr(tm, "MAX_STORE_BYTES", old[0]), setattr(tm, "MAX_SNAPSHOTS", old[1])))
        tm.MAX_STORE_BYTES = 2
        with self.assertRaises(tm.TimeError):
            tm.snapshot(self.root)
        tm.MAX_STORE_BYTES = old[0]
        tm.MAX_SNAPSHOTS = 1
        tm.snapshot(self.root)
        with self.assertRaises(tm.TimeError):
            tm.snapshot(self.root)

    def test_timeline_and_replay(self):
        tm.snapshot(self.root, "first")
        self.assertIn("first", "\n".join(tm.timeline_lines(self.root)))
        self.assertIn("a.py", tm.replay_html(self.root))


if __name__ == "__main__":
    unittest.main()
