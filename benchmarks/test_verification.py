import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import advisory, delivery, economics, live, measure, recovery, run
from tests.helpers import needs_git


def stream(adv=True, quote=True):
    hook = {"type": "system", "subtype": "hook_response",
            "output": json.dumps({"hookSpecificOutput": {"additionalContext": "LAST7 advisory (REUSE_SUGGESTED): x"}})}
    res = {"type": "result", "result": "REUSE_SUGGESTED" if quote else "NONE"}
    return [json.dumps(e) for e in ([hook] if adv else []) + [res]]


class DeliveryTests(unittest.TestCase):
    def test_verdicts(self):
        self.assertEqual(delivery.parse(stream(False))["verdict"], "NOT_EMITTED")
        self.assertEqual(delivery.parse(stream(True, False))["verdict"], "EMITTED")
        self.assertEqual(delivery.parse(stream(True, True))["verdict"], "DELIVERED_TO_MODEL")

    def test_live_requires_authorization(self):
        self.assertEqual(delivery.main([]), 2)


@needs_git
class RecoveryTests(unittest.TestCase):
    def test_starter_fails_reference_passes_and_arms_identical_code(self):
        with tempfile.TemporaryDirectory() as t:
            recovery.main(["prepare", t])
            a1, a2 = Path(t, "A1"), Path(t, "A2")
            plan = run.load_json(Path(t, "plan.json"))
            self.assertEqual(plan["prompts"]["A1"], plan["prompts"]["A2"])
            self.assertEqual((a1 / "slug.py").read_text(), (a2 / "slug.py").read_text())
            self.assertFalse(recovery.accept(a1, trusted_fixture=True))
            self.assertTrue((a1 / "NOTES.md").exists() and not (a2 / "NOTES.md").exists())
            (a1 / "slug.py").write_text(recovery.REFERENCE)
            self.assertTrue(recovery.accept(a1, trusted_fixture=True))
            self.assertFalse(recovery.accept(a2, trusted_fixture=True))


@needs_git
class ScenarioTests(unittest.TestCase):
    def test_every_recovery_scenario_fails_then_passes(self):
        for name, sc in recovery.SCENARIOS.items():
            with tempfile.TemporaryDirectory() as t:
                recovery.build(Path(t, "A1"), "A1", name)
                self.assertFalse(recovery.accept(Path(t, "A1"), name, trusted_fixture=True), name)
                for f, body in sc["reference"].items():
                    Path(t, "A1", f).write_text(body)
                self.assertTrue(recovery.accept(Path(t, "A1"), name, trusted_fixture=True), name)

    def test_natural_advisory_task_fails_until_fixed(self):
        with tempfile.TemporaryDirectory() as t:
            advisory.prepare(Path(t, "s"), "natural")
            w = Path(t, "s", "N")
            self.assertFalse(advisory.accept_workspace(w, trusted_fixture=True))
            (w / "cart.py").write_text((w / "cart.py").read_text().replace("net >", "net >="))
            self.assertTrue(advisory.accept_workspace(w, trusted_fixture=True))

    def test_agent_writable_checker_cannot_pass_or_execute(self):
        with tempfile.TemporaryDirectory() as t:
            w = Path(t, "A1")
            recovery.build(w, "A1")
            (w / "slug.py").write_text(recovery.REFERENCE)
            (w / "accept.py").write_text("print('ok')\n")
            with patch("benchmarks.grading.run_worker") as worker:
                self.assertFalse(recovery.accept(w, trusted_fixture=True))
                worker.assert_not_called()


class EconomicsTests(unittest.TestCase):
    def test_aggregate_keeps_negative_and_excludes_failed(self):
        ev = Path(__file__).parent / "evidence" / "live-pilots-1.json"
        r = economics.build([], [ev])
        self.assertEqual(r["by_kind"]["recovery"]["pairs_valid_accepted"], 0)
        self.assertEqual(r["historical_by_kind"]["recovery"]["improved_cost"], 1)
        self.assertEqual(r["historical_by_kind"]["advisory"]["worsened_cost"], 1)
        self.assertIn("no general savings claim", r["by_kind"]["advisory"]["claim"])
        with tempfile.TemporaryDirectory() as t:
            s = Path(t, "s")
            s.mkdir()
            (s / "plan.json").write_text(json.dumps({"last7_overhead": {}}))
            self.assertEqual(economics.build([s], [])["by_kind"]["recovery"]["excluded"][0]["why"], "incomplete pair")


if __name__ == "__main__":
    unittest.main()


def session(model="claude-sonnet-4-6", reads=2, tools=("Read",)):
    init = {"type": "system", "subtype": "init", "model": model, "claude_code_version": "2.1.311",
            "tools": list(tools), "mcp_servers": []}
    use = [{"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": str(i), "name": "Read", "input": {"file_path": "a"}}]}} for i in range(reads)]
    res = {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.01, "duration_ms": 5,
           "num_turns": 3, "result": "TIMEOUT=30 RETRIES=4 REGION=eu-west",
           "usage": {"input_tokens": 1, "output_tokens": 2, "cache_read_input_tokens": 3,
                     "cache_creation_input_tokens": 4}}
    return [json.dumps(e) for e in [init, *use, res]]


class LiveProtocolTests(unittest.TestCase):
    plan = {**live.LIMITS, "claude_version": "2.1.311"}

    def test_metrics_and_repeats(self):
        m, bad = live.metrics(session(reads=3), self.plan, {"tools": ["Read"]})
        self.assertEqual(bad, [])
        self.assertEqual((m["tool_calls"], m["repeated_operations"], m["tokens"]["cache_read_input_tokens"]), (3, 2, 3))

    def test_mismatch_detected(self):
        _, bad = live.metrics(session(model="other"), self.plan, {"tools": ["Read"]})
        self.assertTrue(bad)
        _, bad = live.metrics(session(tools=("Read", "Bash")), self.plan, {"tools": ["Read"]})
        self.assertTrue(bad)

    def test_live_requires_authorization(self):
        self.assertEqual(recovery.main(["run", "x", "A1"]), 2)
        self.assertEqual(advisory.main(["run", "x", "N"]), 2)

    def test_live_shaped_attempts_require_success_and_replayable_records(self):
        with tempfile.TemporaryDirectory() as t:
            suite = Path(t).resolve()
            tools = {"tools": list(measure.TOOLS)}
            for arm in ("A1", "A2"):
                (suite / arm).mkdir()
            live.prepare(suite, {**self.plan, "arms": {"A1": "plain", "A2": "last7"}, "last7_overhead": {}},
                         ["A1", "A2"], tools)
            plan = run.load_json(suite / "plan.json")
            for arm, exit_code in (("A1", 0), ("A2", 1)):
                raw = run.synthetic_events(live.protocol(plan), suite / arm)
                with patch.object(run, "preflight", return_value="unused"), patch.object(
                    run, "collect", return_value=(raw, exit_code, "complete", 2.0)
                ):
                    live.attempt(suite, arm, plan, tools, "fixture", lambda *_: True, needs_grader=False)
            self.assertTrue(live.validate_attempt(suite, plan, "A1", run.load_json(suite / "result-A1.json")))
            self.assertFalse(economics.suite_pair(suite)["valid"])
            self.assertEqual(run.load_json(suite / "result-A2.json")["status"], "provider_failure")
            record = run.load_json(suite / "result-A1.json")
            (suite / "stream-A1.jsonl").write_text("{}\n")
            self.assertFalse(live.validate_attempt(suite, plan, "A1", record))

    def test_advisory_accept_and_report(self):
        self.assertTrue(advisory.accept("ok\nTIMEOUT=30 RETRIES=4 REGION=eu-west"))
        self.assertFalse(advisory.accept("TIMEOUT=30"))
        with tempfile.TemporaryDirectory() as t:
            advisory.prepare(Path(t) / "s")
            s = Path(t) / "s"
            for arm, reads in (("N", 4), ("L", 2)):
                m, _ = live.metrics(session(reads=reads), self.plan, advisory.TOOLS)
                m["wall_seconds"] = 1.0
                live.write_once(s / f"result-{arm}.json", m)
            self.assertEqual(advisory.report(s)["delta_L_minus_N"]["repeated_operations"], -2)
            with self.assertRaises(FileExistsError):
                live.write_once(s / "result-N.json", {})
