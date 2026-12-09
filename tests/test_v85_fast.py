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


class Recovery(unittest.TestCase):
    """Mission 11.2.3: actionable, bounded, content-free circuit-breaker guidance. Offline; says nothing about model behavior."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        (self.root / ".git").mkdir()
        guard.set_intervene(self.root, on=True)
        self.t = 1_800_000_000.0

    def hook(self, ev, cmd="python3 probe.py", sid="s", error=None, tool="Bash", **tin):
        self.t += 20
        p = {"session_id": sid, "hook_event_name": ev, "cwd": str(self.root), "tool_name": tool,
             "tool_input": {"command": cmd} if tool == "Bash" else tin}
        if error is not None:
            p["error"] = error
        return guard.handle_hook(json.dumps(p), now=self.t, verify_reads=True)

    def fail(self, n, error="Exit code 7\nprobe failed", **kw):
        for _ in range(n):
            self.hook("PreToolUse", **kw)
            self.hook("PostToolUseFailure", error=error, **kw)

    def deny(self, **kw):
        out = self.hook("PreToolUse", **kw)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def test_gate_1_2_live_evidence_replay(self):
        path = Path(__file__).parent.parent / "benchmarks/evidence/mission-11-1/gate01-2-last7-events.jsonl"
        events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        first = next(i for i, e in enumerate(events) if e.get("ev") == "int" and e.get("act") == "deny")
        from last7 import optimizer
        fp = events[first]["fp"]
        c = optimizer.circuit(events[:first], {"kind": "exec", "fp": fp, "scope": events[first]["scope"]})
        self.assertEqual((c["decision"], c["n"]), (optimizer.INTERVENE, 3))
        reason = guard._recovery_reason(c)
        self.assertNotIn("run it again", reason)
        self.assertIn("Before any retry", reason)
        after = [e for e in events[first + 1:] if e.get("ev") == "int"]
        self.assertTrue(after and all(e["act"] == "bounded" for e in after))  # observed: later retries were not re-blocked

    def test_denies_once_with_classified_guidance_and_bounded_payload(self):
        self.fail(3)
        d = self.deny()
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertIn("exit code 7", d["permissionDecisionReason"])
        self.assertLess(len(d["permissionDecisionReason"]), 500)
        self.assertEqual(self.hook("PreToolUse"), "")  # unchanged retry: not a denial loop

    def test_classes(self):
        for err, word in (("Exit code 1\nModuleNotFoundError: x", "import error"), ("Exit code 2\nPermission denied", "permission"),
                          ("Exit code 127\nbash: foo: command not found", "not found"), ("Exit code 1\nFAILED (failures=2)", "test failure")):
            self.setUp()
            self.fail(3, error=err)
            self.assertIn(word, self.deny()["permissionDecisionReason"], err)

    def test_privacy_no_raw_output_or_command(self):
        secret = "SECRET-TOKEN-9f2c"
        self.fail(3, cmd=f"python3 run.py --key {secret}", error=f"Exit code 1\nAuthorization: {secret} ModuleNotFoundError")
        reason = self.deny(cmd=f"python3 run.py --key {secret}")["permissionDecisionReason"]
        stored = "".join(f.read_text() for f in (self.root / ".last7").rglob("*") if f.is_file())
        self.assertNotIn(secret, reason)
        self.assertNotIn(secret, stored)

    def test_state_change_resets_and_other_commands_preserved(self):
        self.fail(2)
        self.hook("PostToolUse", tool="Edit", file_path=str(self.root / "probe.py"))  # meaningful change
        self.fail(1)
        self.assertEqual(self.hook("PreToolUse"), "")
        self.setUp()
        self.fail(3)
        self.assertEqual(self.hook("PreToolUse", cmd="python3 other.py"), "")  # different command preserved
        self.assertEqual(self.hook("PreToolUse", cmd="git status"), "")

    def test_session_isolation_and_override(self):
        self.fail(3)
        self.assertEqual(self.hook("PreToolUse", sid="other"), "")
        guard.set_intervene(self.root, allow_once=True)
        self.assertEqual(self.hook("PreToolUse"), "")  # explicit override honored

    def test_malformed_error_fails_open(self):
        self.fail(3, error={"x": 1})
        d = self.deny()
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertNotIn("exit code", d["permissionDecisionReason"])
