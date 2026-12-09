import json
import time
import unittest

from benchmarks import workloads
from last7 import guard, optimizer, store
from tests.helpers import TempDirCase
from tests.test_v5 import post, pre

T0 = 1_800_000_000


class WastePreventionTests(TempDirCase):
    def test_workloads_expected_advisories(self):
        for name, want in workloads.EXPECTED_ADVISORIES.items():
            with self.subTest(name):
                r = workloads.replay(name)
                self.assertEqual(r["advisories"], want)
                json.dumps(r)

    def test_invalidation_by_edit_and_compaction_keeps_retrieval(self):
        for name in ("retrieval-after-modification", "retrieval-after-compaction"):
            r = workloads.replay(name)["evidence"]["waste"]["detected"]
            self.assertEqual(r["verified_reuse_opportunities"], 0)

    def test_search_reset_by_state_change_and_scope_isolation(self):
        s = {"pattern": "x"}
        post(self.root, "s", "Grep", s, T0)
        self.assertIn("REUSE_FINDINGS", pre(self.root, "s", "Grep", s, T0 + 60))
        self.assertEqual(pre(self.root, "other", "Grep", s, T0 + 60), "")
        self.assertEqual(pre(self.root, "s", "Grep", s, T0 + 60, agent="sub"), "")
        post(self.root, "s", "Bash", {"command": "make"}, T0 + 70)
        self.assertEqual(pre(self.root, "s", "Grep", s, T0 + 200), "")

    def test_search_advisory_dedup_and_payload_bound(self):
        s = {"pattern": "x"}
        post(self.root, "s", "Grep", s, T0)
        first = pre(self.root, "s", "Grep", s, T0 + 60)
        self.assertTrue(first)
        self.assertEqual(pre(self.root, "s", "Grep", s, T0 + 120), "")
        self.assertLessEqual(len(json.loads(first)["hookSpecificOutput"]["additionalContext"]), guard.MAX_ADVISORY_CHARS)

    def test_output_pressure_observed_bytes_and_labelled_estimate(self):
        c = {"command": "python dump.py"}
        p = {"session_id": "s", "hook_event_name": "PostToolUse", "cwd": str(self.root), "tool_name": "Bash",
             "tool_input": c, "tool_response": {"stdout": "x" * 70000}}
        guard.handle_hook(json.dumps(p), now=T0)
        ev = store.session_events(self.root, "s")[0]
        self.assertGreater(ev["out"], 70000)
        self.assertIn("BOUND_OUTPUT", pre(self.root, "s", "Bash", c, T0 + 60))
        w = optimizer.waste_evidence(store.session_events(self.root, "s"))
        self.assertEqual(w["observed"]["output_bytes_total"], ev["out"])
        self.assertEqual(w["observed"]["output_tokens_estimate"], ev["out"] // 4)
        self.assertEqual(w["detected"]["oversized_outputs_observed"], 1)
        self.assertEqual(w["confirmed_prevented"], 0)

    def test_small_output_and_unknown_response_proceed(self):
        c = {"command": "ls"}
        post(self.root, "s", "Bash", c, T0)
        self.assertEqual(pre(self.root, "s", "Bash", c, T0 + 60), "")
        bad = {"session_id": "s", "hook_event_name": "PostToolUse", "cwd": str(self.root), "tool_name": "Bash",
               "tool_input": {"command": "ls2"}, "tool_response": 12345}
        self.assertEqual(guard.handle_hook(json.dumps(bad), now=T0), "")  # odd response type: no crash

    def test_evidence_counts_and_malformed(self):
        r = workloads.replay("redundant-search")["evidence"]["waste"]
        self.assertEqual(r["detected"]["redundant_searches"], 1)
        self.assertGreater(r["observed"]["advisory_payload_bytes"], 0)
        self.assertEqual(r["after_advisory"]["emitted"], 1)
        junk = [{"t": 1, "ev": "adv", "dec": 5, "b": "x"}, {"t": 1, "ev": "tool", "out": "big"}, {"t": 1}]
        w = optimizer.waste_evidence(junk)
        self.assertEqual(w["observed"]["advisory_payload_bytes"], 0)
        self.assertEqual(optimizer.waste_evidence([])["observed"]["output_bytes_total"], 0)

    def test_circuit_breaker_unchanged_and_no_read_search_blocking(self):
        guard.set_intervene(self.root, on=True)
        rd = {"pattern": "x"}
        post(self.root, "s", "Grep", rd, T0)
        for i in range(4):
            self.assertNotIn("permissionDecision", pre(self.root, "s", "Grep", rd, T0 + 60 * (i + 1)))
        c = {"command": "python x.py"}
        for i in range(3):
            post(self.root, "s", "Bash", c, T0 + i, fail=True)
        self.assertIn("deny", pre(self.root, "s", "Bash", c, T0 + 10))

    def test_overhead_measured_and_bounded(self):
        s = {"pattern": "x"}
        post(self.root, "s", "Grep", s, T0)
        t = time.perf_counter()
        pre(self.root, "s", "Grep", s, T0 + 60)
        full = (time.perf_counter() - t) * 1000
        adv = [e for e in store.session_events(self.root, "s") if e["ev"] == "adv"][0]
        self.assertLessEqual(adv["ms"], full)   # decision-in-hook <= whole in-process hook call
        self.assertLess(full, 1000)


if __name__ == "__main__":
    unittest.main()
