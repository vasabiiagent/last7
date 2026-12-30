from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from benchmarks.reduce_unittest_acceptance import cases
from last7 import gateway
from last7.code.claude_delivery import BOUNDARY, prepare_bash_replacement
from last7.code.delivery import DeliveryPolicy, Execution, ExecutionReceipt

VERIFIED = frozenset({("claude", "fixture", BOUNDARY)})
REPLACE = DeliveryPolicy("replace", VERIFIED)
from tests.helpers import TempDirCase


class ClaudeDeliveryTests(TempDirCase):
    def payload(self, case=None):
        case = case or cases()[0]
        return {
            "session_id": "fixture", "tool_use_id": "fixture-call", "cwd": str(self.root),
            "hook_event_name": "PostToolUse", "tool_name": "Bash",
            "tool_input": {"command": "python -m unittest -v"},
            "tool_response": {"stdout": case.raw.decode(), "stderr": "warning on stderr",
                              "interrupted": False, "isImage": False},
        }

    def receipt(self, payload, status=0):
        response = payload["tool_response"]
        command = payload["tool_input"]["command"]
        identity = Execution("claude", "fixture", self.root.resolve(), payload["session_id"],
                             payload["tool_use_id"], command)
        return ExecutionReceipt.from_completed(identity, CompletedProcess(
            command.split(), status, response["stdout"].encode(), response["stderr"].encode()))

    def prepare(self, payload, **options):
        arguments = {"task": "Verify test summary", "policy": REPLACE}
        if "receipt" not in options:
            arguments["receipt"] = self.receipt(self.payload())
        arguments.update(options)
        return prepare_bash_replacement(self.root, payload, **arguments)

    def test_exact_verified_candidate_is_reused_and_only_stdout_changes(self):
        payload = self.payload()
        original = payload["tool_response"].copy()
        with patch("last7.gateway._view", wraps=gateway._view) as view:
            replacement, stats = self.prepare(payload, critical=("OK", "Ran 240 tests in 0.250s"))
        view.assert_called_once()
        inner = replacement["hookSpecificOutput"]
        self.assertEqual(inner["hookEventName"], "PostToolUse")
        result = inner["updatedToolOutput"]
        self.assertEqual(payload["tool_response"], original)
        self.assertEqual({**result, "stdout": original["stdout"]}, original)
        self.assertTrue(stats["recovery_exact"])
        self.assertEqual(stats["annotated_missing"], 0)
        self.assertEqual(stats["candidate_bytes"], len(result["stdout"].encode()))
        self.assertEqual(stats["replacement_stdout_bytes"], stats["candidate_bytes"])
        self.assertIsNone(stats["delivered_bytes"])
        recovery = Path(result["stdout"].rsplit("Full output: ", 1)[1].strip().removesuffix("]"))
        self.assertEqual(recovery.read_bytes(), original["stdout"].encode())

    def test_disabled_failed_or_untrusted_status_never_evaluates_a_candidate(self):
        with patch("last7.gateway._view") as view:
            for options, reason in (({"policy": DeliveryPolicy()}, "replacement_disabled"),
                                    ({"policy": DeliveryPolicy("replace")}, "provider_boundary_unverified"),
                                    ({"receipt": None}, "exit_status_unavailable"),
                                    ({"receipt": self.receipt(self.payload(), 1)}, "nonzero_exit")):
                with self.subTest(reason=reason):
                    replacement, stats = self.prepare(self.payload(), **options)
                    self.assertIsNone(replacement)
                    self.assertTrue(stats["raw_fallback"])
                    self.assertEqual(stats["reason"], reason)
            view.assert_not_called()

    def test_malformed_wrong_workspace_and_unsupported_shapes_fail_open(self):
        payload = self.payload()
        for bad in (None, {**payload, "cwd": "/"}, {**payload, "tool_use_id": ""},
                    {**payload, "tool_name": "Read"}):
            self.assertIsNone(self.prepare(bad)[0])
        for overrides in ({"interrupted": True}, {"isImage": True}, {"stdout": ["not text"]},
                          {"persistedOutputPath": "/fixture"}, {"stdout": "\ud800"}):
            malformed = {**payload, "tool_response": {**payload["tool_response"], **overrides}}
            self.assertIsNone(self.prepare(malformed)[0])

    def test_uncertain_format_storage_or_diagnostics_never_returns_a_replacement(self):
        for case in cases()[1:5]:
            payload = self.payload(case)
            replacement, stats = self.prepare(payload, receipt=self.receipt(payload, case.status))
            self.assertIsNone(replacement)
            self.assertTrue(stats["raw_fallback"])
        with patch("last7.reduce._spill", return_value=None):
            self.assertIsNone(self.prepare(self.payload())[0])
        with patch("last7.gateway._view", wraps=gateway._view) as view:
            replacement, stats = self.prepare(self.payload(), critical=(
                "test_case_105 (tests.test_parser.ParserTests.test_case_105) ... ok",
            ))
            view.assert_called_once()
        self.assertIsNone(replacement)
        self.assertEqual(stats["reason"], "critical_information_missing")
        self.assertIsNone(stats["delivered_bytes"])

    def test_receipt_must_match_call_command_and_both_output_digests(self):
        payload = self.payload()
        receipt = self.receipt(payload)
        for changed in (
            {**payload, "session_id": "wrong-session"},
            {**payload, "tool_use_id": "other-call"},
            {**payload, "tool_input": {"command": "python -m unittest -v 2>&1"}},
            {**payload, "tool_response": {**payload["tool_response"], "stdout": "changed"}},
            {**payload, "tool_response": {**payload["tool_response"], "stderr": "changed"}},
        ):
            with self.subTest(changed=changed.keys()), patch("last7.gateway._view") as view:
                replacement, report = self.prepare(changed, receipt=receipt)
                self.assertIsNone(replacement)
                self.assertEqual(report["reason"], "execution_mismatch")
                view.assert_not_called()

    def test_observe_mode_evaluates_but_never_proposes_a_replacement(self):
        replacement, report = self.prepare(self.payload(), policy=DeliveryPolicy("observe", VERIFIED))
        self.assertIsNone(replacement)
        self.assertEqual(report["reason"], "observe_only")
        self.assertTrue(report["recovery_exact"])
        self.assertIsNotNone(report["candidate_bytes"])
        self.assertIsNone(report["delivered_bytes"])
