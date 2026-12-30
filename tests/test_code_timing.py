import io
import json
import os
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import Mock, patch

from last7.code import Terminal
from last7.code.providers import Event, ProviderError, decode_event, providers
from last7.code.timing import MAX_TOOLS, TurnTiming
from tests.helpers import TempDirCase


def prepared():
    return SimpleNamespace(retrieval={"latency_ns": 17, "fallback_reason": "private text"},
                           recovered=True, preparation="fresh_metadata_prepared")


def item(edge, key, kind="command_execution"):
    return {"type": f"item.{edge}", "item": {"id": key, "type": kind, "command": "private argument",
                                             "aggregated_output": "private output"}}


class TimingTests(TempDirCase):
    def test_overlap_duplicates_and_out_of_order_are_not_double_counted(self):
        ticks = iter(range(0, 100, 10))
        trace = TurnTiming(clock=lambda: next(ticks))
        trace.event(item("started", "private a"))    # 10
        trace.event(item("started", "private b"))    # 20
        trace.event(item("completed", "private a"))  # 30
        trace.event(item("completed", "private b"))  # 40
        trace.event(item("completed", "private b"))  # 50, duplicate
        trace.event(item("completed", "c"))          # 60, missing start
        trace.event(item("started", "c"))            # 70, out of order
        trace.event(item("completed", "alias", "tool_call"))  # 80, generic envelope
        report = trace.report(prepared(), True)     # 90
        self.assertEqual(report["derived"]["matched_tool_event_union_ns"], 30)
        self.assertEqual(report["observed"]["matched_tools"], 2)
        self.assertEqual(report["observed"]["unmatched_tools"], 1)
        self.assertEqual(report["observed"]["tool_completions"], 3)
        self.assertEqual(report["measured"]["offsets_ns"]["first_provider_event"], 10)
        self.assertEqual(report["measured"]["turn_wall_ns"], 90)
        self.assertEqual(report["measured"]["memory_retrieval_ns"], 17)
        self.assertIsNone(report["derived"]["spawn_call_ns"])
        self.assertNotIn("private", json.dumps(report))

    def test_transient_detail_and_storage_are_bounded(self):
        trace = TurnTiming()
        for i in range(MAX_TOOLS + 10):
            trace.event(item("started", f"fixture-{i}"))
        trace.event(item("completed", "fixture-0"))
        report = trace.report(prepared(), False)
        self.assertEqual(len(trace.tools), MAX_TOOLS)
        self.assertTrue(report["observed"]["tool_data_truncated"])
        self.assertEqual(report["observed"]["unmatched_tools"], MAX_TOOLS - 1)
        self.assertLess(len(json.dumps(report)), 2048)
        self.assertNotIn("fixture-", json.dumps(report))

    def test_exact_stage_order_and_missing_dispatch_value(self):
        ticks = iter(range(0, 100, 7))
        trace = TurnTiming(clock=lambda: next(ticks))
        trace.mark("process_launch")
        trace.mark("process_started")
        trace.event({"type": "thread.started"})  # Arrival before stdin close is valid.
        trace.mark("stdin_dispatched")
        trace.event({"type": "item.completed", "item": {"type": "agent_message", "text": "secret"}})
        trace.event({"type": "turn.completed", "usage": {"input_tokens": 1}})
        trace.mark("process_exit")
        report = trace.report(prepared(), False)
        self.assertEqual(report["derived"]["spawn_call_ns"], 7)
        self.assertEqual(report["derived"]["first_event_to_completion_ns"], 21)
        self.assertIsNone(report["derived"]["dispatch_to_first_event_ns"])
        self.assertNotIn("secret", json.dumps(report))

    def test_opt_in_and_aborted_turn_store_only_bounded_timings(self):
        adapters = providers()
        terminal = Terminal(self.root, adapters, "codex", stdin=io.StringIO(), stdout=io.StringIO())
        codex = adapters["codex"]

        def stream(*args, timing=None):
            if timing is not None:
                decode_event(json.dumps(item("started", "sensitive correlation ID")), timing)
                raise KeyboardInterrupt
            yield Event("completed")

        codex.stream = Mock(side_effect=stream)
        with patch.dict("os.environ", {"LAST7_CODE_TIMING": "0"}):
            terminal.run_prompt("private prompt")
        self.assertEqual(codex.stream.call_args.kwargs, {})
        self.assertNotIn("performance", terminal.state.read("codex-progress"))

        with patch.dict("os.environ", {"LAST7_CODE_TIMING": "1"}):
            with self.assertRaises(KeyboardInterrupt):
                terminal.run_prompt("private prompt")
        state = terminal.state.read("codex-progress")
        self.assertEqual(state["outcome"], "cancelled")
        self.assertEqual(state["performance"]["observed"]["unmatched_tools"], 1)
        self.assertNotIn("private", json.dumps(state["performance"]))
        self.assertNotIn("sensitive", json.dumps(state["performance"]))

    def test_failure_state_survives_and_observer_failure_is_ignored(self):
        adapters = providers()
        terminal = Terminal(self.root, adapters, "codex", stdin=io.StringIO(), stdout=io.StringIO())

        def failed(*args, timing=None):
            decode_event('{"type":"turn.failed"}', timing)
            raise ProviderError("fixture failure")
            yield  # generator fixture

        adapters["codex"].stream = failed
        with patch.dict("os.environ", {"LAST7_CODE_TIMING": "1"}):
            with self.assertRaises(ProviderError):
                terminal.run_prompt("verify state")
            state = terminal.state.read("codex-progress")
            self.assertEqual(state["outcome"], "failed")
            self.assertIsNotNone(state["performance"]["measured"]["offsets_ns"]["turn_failed"])
            with patch.object(TurnTiming, "report", side_effect=OSError):
                with self.assertRaises(ProviderError):
                    terminal.run_prompt("verify state")
                self.assertNotIn("performance", terminal.state.read("codex-progress"))

    @skipUnless(os.name == "posix", "POSIX Codex process fixture")
    def test_local_subprocess_measures_launch_dispatch_tool_and_completion(self):
        import sys

        script = self.write("codex-fixture", f"""#!{sys.executable}
import json,sys
sys.stdin.read()
for edge in ("started", "completed"):
    print(json.dumps({{"type": "item."+edge, "item": {{"id": "test", "type": "command_execution"}}}}))
print(json.dumps({{"type":"item.completed","item":{{"type":"agent_message","text":"fixture"}}}}))
print(json.dumps({{"type":"turn.completed"}}))
""")
        script.chmod(0o700)
        adapters = providers()
        codex = adapters["codex"]
        terminal = Terminal(self.root, adapters, "codex", stdin=io.StringIO(), stdout=io.StringIO())
        with patch.object(codex, "detect", return_value=str(script)), \
                patch.object(codex, "status", return_value="account signed in"), \
                patch.dict("os.environ", {"LAST7_CODE_TIMING": "1"}, clear=True):
            terminal.run_prompt("Verify fixture")
        report = terminal.state.read("codex-progress")["performance"]
        marks = report["measured"]["offsets_ns"]
        self.assertLessEqual(marks["process_launch"], marks["process_started"])
        self.assertLessEqual(marks["process_started"], marks["stdin_dispatched"])
        self.assertLessEqual(marks["first_provider_event"], marks["last_agent_message"])
        self.assertLessEqual(marks["last_agent_message"], marks["turn_completed"])
        self.assertLessEqual(marks["turn_completed"], marks["process_exit"])
        self.assertEqual(report["observed"]["matched_tools"], 1)
