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
        if os.name != "nt":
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
        self.assertEqual(s3["new_bytes"], len((self.root / "a.py").read_bytes()))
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
        if os.name != "nt":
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


class HardeningTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.write("a.py", "one\n")
        self.out = Path(tempfile.mkdtemp())

    def test_demo_rejects_existing(self):
        import contextlib, io
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tm.demo(str(self.out)), 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_storage_gitignored(self):
        tm.snapshot(self.root)
        self.assertEqual((self.root / ".last7/.gitignore").read_text(), "*\n")

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_symlinked_storage_rejected(self):
        (self.root / ".last7").mkdir()
        (self.root / ".last7/timeline").symlink_to(self.out)
        with self.assertRaises(tm.TimeError):
            tm.snapshot(self.root)
        self.assertEqual(list(self.out.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_symlinked_object_rejected(self):
        s = tm.snapshot(self.root)
        o = self.root / ".last7/timeline/objects" / s["files"]["a.py"]["sha"]
        o.unlink()
        outside = self.out / "x"
        outside.write_bytes(b"one\n")
        o.symlink_to(outside)
        self.assertTrue(tm.verify(self.root, s))

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_symlinked_dir_not_followed(self):
        (self.root / "sub").symlink_to(self.out)
        (self.out / "leak.txt").write_text("leak")
        self.assertNotIn("sub/leak.txt", tm.scan(self.root))

    def test_oversize_and_bad_manifest(self):
        self.write("big.txt", "x" * (tm.MAX_FILE_BYTES + 1))
        self.assertNotIn("big.txt", tm.scan(self.root))
        s = tm.snapshot(self.root)
        f = self.root / ".last7/timeline/snaps" / f"{s['id']}.json"
        f.write_text('{"id":"../../x","t":1,"files":{}}')
        self.assertEqual(tm.list_snapshots(self.root), [])

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_restore_symlink_destination(self):
        s = tm.snapshot(self.root)
        link = self.out / "link"
        link.symlink_to(self.out / "real")
        (self.out / "real").mkdir()
        with self.assertRaises(tm.TimeError):
            tm.restore(self.root, s, link)


class ReplayTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.write("secret_plan.py", "print(1)\n")
        tm.snapshot(self.root, "label</script><script>alert(1)</script>")
        self.write("b.py", "x\n")
        tm.snapshot(self.root)

    def test_share_mode_hides_private_data(self):
        h = tm.replay_html(self.root, share=True)
        for needle in ("secret_plan", "b.py", "alert(1)", self.root.name, "print(1)"):
            self.assertNotIn(needle, h)
        s = tm.list_snapshots(self.root)
        self.assertNotIn(s[0]["id"], h)
        self.assertIn("SHARE MODE", h)

    def test_untrusted_data_cannot_break_out(self):
        h = tm.replay_html(self.root)
        self.assertEqual(h.count("<script"), 2)
        self.assertNotIn("</script><script>alert", h)
        self.assertIn("\\u003c/script", h)

    def test_no_external_requests_and_support_link(self):
        h = tm.replay_html(self.root)
        self.assertIn("default-src 'none'", h)
        for bad in ("src=http", "href='http://", "<link", "fetch(", "XMLHttpRequest", "innerHTML"):
            self.assertNotIn(bad, h)
        self.assertIn("free, local-first, MIT licensed", h)
        self.assertNotIn("USDT", h)
        self.assertIn("last7 rewind", h)

    def test_cli_share_and_no_overwrite(self):
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            self.assertEqual(tm.run("replay", ["--path", str(self.root), "--share"]), 0)
            self.assertEqual(tm.run("replay", ["--path", str(self.root), "--share"]), 1)
        out = (self.root / ".last7/replay-share.html").read_text()
        self.assertNotIn("secret_plan", out)
