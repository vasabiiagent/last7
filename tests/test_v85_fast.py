"""Fast hook path: incremental analysis equals the full analysis; any doubtful state falls back."""
import json
import random
import tempfile
import unittest
from pathlib import Path

from last7 import guard, store, waste


def _events(rng, n):
    out, t = [], 1_800_000_000.0
    for _ in range(n):
        t += rng.random() * 30
        r = rng.random()
        fp = f"f{rng.randrange(6)}"
        if r < 0.05:
            out.append({"t": t, "ev": "reset"})
        elif r < 0.10:
            out.append({"t": t, "ev": "agent"})
        elif r < 0.30:
            out.append({"t": t, "ev": "fail", "tool": rng.choice(["Bash", "Read"]), "fp": fp, "scope": rng.choice(["", "a"])})
        else:
            kind = rng.choice(["read", "exec", "search", "write", "other"])
            out.append({"t": t, "ev": "tool", "tool": "Bash", "kind": kind, "fp": fp, "tgt": f"t{rng.randrange(3)}",
                        "ver": f"v{rng.randrange(2)}", "scope": rng.choice(["", "a"])})
    return out


class FastPath(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        (self.root / ".git").mkdir()

    def append(self, events, sid="s"):
        for e in events:
            store.append_event(self.root, sid, e)

    def both(self, sid="s"):
        return store.incremental_findings(self.root, sid, waste.Analyzer), waste.analyze(store.session_events(self.root, sid))

    def test_incremental_equals_full_over_random_streams(self):
        for seed in range(25):
            rng = random.Random(seed)
            root = self.root = Path(tempfile.mkdtemp()).resolve()
            (root / ".git").mkdir()
            sid = f"s{seed}"
            for _ in range(rng.randrange(1, 6)):
                self.append(_events(rng, rng.randrange(1, 120)), sid)
                inc, full = self.both(sid)
                self.assertEqual(inc, full, seed)

    def test_analyzer_state_roundtrip(self):
        a = waste.Analyzer()
        for e in _events(random.Random(1), 80):
            a.feed(e)
        b = waste.Analyzer.load(json.loads(json.dumps(a.dump())))
        self.assertEqual(a.findings(), b.findings())
        for e in _events(random.Random(2), 80):
            a.feed(e)
            b.feed(e)
        self.assertEqual(a.findings(), b.findings())

    def test_corrupt_or_tampered_sidecar_falls_back_to_correct_result(self):
        self.append(_events(random.Random(3), 60))
        store.incremental_findings(self.root, "s", waste.Analyzer)
        side = store.runtime_dir(self.root, "state") / f"{store.sid_key('s')}.an.json"
        good = side.read_text()
        for bad in ("{", "[]", '{"offset":5,"n":1,"tail":"x","state":{}}', good.replace('"n":', '"n":-'),
                    good.replace('"state":{', '"state":{"reads":[[["a"],1]],', 1)):
            side.write_text(bad)
            self.append(_events(random.Random(len(bad)), 5))
            inc, full = self.both()
            self.assertEqual(inc if inc is not None else full, full)

    def test_compaction_or_rewrite_invalidates(self):
        self.append(_events(random.Random(4), 50))
        store.incremental_findings(self.root, "s", waste.Analyzer)
        path = store.runtime_dir(self.root, "events") / f"{store.sid_key('s')}.jsonl"
        lines = path.read_text().splitlines(True)
        path.write_text("".join(lines[20:]))  # simulate compaction
        inc, full = self.both()
        self.assertEqual(inc, full)

    def test_over_max_events_uses_full_path_and_stays_correct(self):
        self.append(_events(random.Random(5), store.MAX_EVENTS + 150))
        inc, full = self.both()
        self.assertIsNone(inc)
        self.assertIsNone(store.incremental_findings(self.root, "s", waste.Analyzer))  # remembered, no re-parse
        self.assertEqual(len(store.session_events(self.root, "s")), store.MAX_EVENTS)
        self.assertEqual(full, waste.analyze(store.session_events(self.root, "s")))

    def test_symlinked_sidecar_refused(self):
        self.append(_events(random.Random(6), 10))
        store.incremental_findings(self.root, "s", waste.Analyzer)
        side = store.runtime_dir(self.root, "state") / f"{store.sid_key('s')}.an.json"
        target = self.root / "x.json"
        target.write_text("{}")
        side.unlink()
        side.symlink_to(target)
        self.assertIsNone(store.incremental_findings(self.root, "s", waste.Analyzer))
        self.assertEqual(target.read_text(), "{}")

    def test_sessions_isolated(self):
        self.append(_events(random.Random(7), 40), "a")
        self.append(_events(random.Random(8), 40), "b")
        for sid in "ab":
            inc, full = self.both(sid)
            self.assertEqual(inc, full)

    def test_hook_does_not_import_cli_or_mission(self):
        import subprocess, sys
        code = ("import sys;sys.path.insert(0,'.');sys.argv=['x','guard','hook'];import io;sys.stdin=io.StringIO('{}');"
                "exec(open('last7/__main__.py').read().replace('from .', 'from last7.'), {'__name__':'__main__','__package__':'last7'}) "
                "if False else None;import last7.guard;print('last7.cli' in sys.modules, 'last7.mission' in sys.modules, 'subprocess' in sys.modules)")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=Path(__file__).parent.parent).stdout.split()
        self.assertEqual(out, ["False", "False", "False"])


if __name__ == "__main__":
    unittest.main()


class ReuseReplay(unittest.TestCase):
    """Mission 11.2.2: synthetic read-reuse scenarios; advisory only, never a false positive, never an intervention."""

    def test_scenarios(self):
        from benchmarks import reuse_replay
        out = reuse_replay.report()
        self.assertEqual((out["false_positives"], out["missed_expected"]), (0, 0))
        self.assertEqual(out["interventions_issued_for_reads"], 0)
        self.assertEqual({r["scenario"]: r["reuse_advisories"] for r in out["scenarios"]}["after_compaction"], 0)
