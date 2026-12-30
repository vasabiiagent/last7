import json
import os
from pathlib import Path
from unittest.mock import patch

from benchmarks.reduce_unittest_acceptance import cases
from last7 import gateway, guard, precision, reduce
from last7.code.observation import observe_unittest
from tests.helpers import TempDirCase


class ObservationTests(TempDirCase):
    def observe(self, case, **overrides):
        options = {
            "task": "Verify test summary",
            "command": "python -m unittest -v",
            "status": case.status,
            "critical": tuple(line.decode() for line in case.critical),
        }
        options.update(overrides)
        return observe_unittest(self.root, case.raw, **options)

    def test_existing_fixtures_qualify_only_the_successful_summary(self):
        for case in cases():
            with self.subTest(case=case.name), patch(
                "last7.reduce._spill", wraps=reduce._spill if case.spill_available else None
            ) as spill:
                if not case.spill_available:
                    spill.return_value = None
                result = self.observe(case)
                self.assertEqual(result["mode"], "observe_only")
                self.assertEqual(result["delivered_bytes"], len(case.raw))
                self.assertNotIn("stdout", result)
                self.assertEqual(result["raw_fallback"], case.expects_raw)
                if case.expects_raw:
                    self.assertIsNone(result["candidate_bytes"])
                else:
                    self.assertTrue(result["recovery_exact"])
                    self.assertEqual(result["annotated_missing"], 0)
                    self.assertEqual(result["protected_lines_missing"], 0)
                    self.assertLess(result["candidate_bytes"], len(case.raw))

    def test_task_eligibility_and_precision_evidence(self):
        case = cases()[0]
        self.assertEqual(self.observe(case, task="List every test name")["reason"],
                         "task_does_not_request_test_summary")
        self.assertEqual(self.observe(case, command="vendor-report")["reason"], "unsupported_command")
        mission = {"objectives": [{"type": "manual", "spec": "check", "result": {
            "status": "verified", "checked_at": "2026-01-01T00:00:00Z",
        }}]}
        result = self.observe(case, mission=mission,
                              events=[{"ev": "tool", "kind": "write", "t": 1800000000}])
        self.assertEqual(result["precision_advice"], precision.REVERIFY)
        self.assertTrue(result["raw_fallback"])

    def test_missing_critical_line_and_bad_recovery_decline_candidate(self):
        case = cases()[0]
        view, _ = gateway._view(self.root, case.raw, 0, "python -m unittest -v")
        with patch("last7.gateway._view", return_value=(view.replace(b"\nOK\n", b"\n"), None)):
            result = self.observe(case)
        self.assertTrue(result["raw_fallback"])
        self.assertEqual(result["reason"], "critical_information_missing")
        reference = Path(view.rstrip(b"\n").rsplit(b"Full output: ", 1)[1][:-1].decode())
        reference.write_bytes(b"corrupted")
        with patch("last7.gateway._view", return_value=(view, None)):
            result = self.observe(case)
        self.assertTrue(result["raw_fallback"])
        self.assertEqual(result["reason"], "recovery_unverified")

    def test_claude_fixture_matches_documented_bash_shape_and_observe_never_rewrites(self):
        case = cases()[0]
        response = {"stdout": case.raw.decode(), "stderr": "", "interrupted": False, "isImage": False}
        payload = {"session_id": "fixture", "hook_event_name": "PostToolUse", "cwd": str(self.root),
                   "tool_name": "Bash", "tool_input": {"command": "python -m unittest -v"},
                   "tool_response": response}
        (self.root / ".git").mkdir()
        with patch.dict(os.environ, {"HOME": str(self.root)}):
            result = reduce.post(payload, self.root)["hookSpecificOutput"]
        self.assertEqual(result["hookEventName"], "PostToolUse")
        replacement = result["updatedToolOutput"]
        self.assertEqual(set(replacement), set(response))
        self.assertEqual({key: value for key, value in replacement.items() if key != "stdout"},
                         {key: value for key, value in response.items() if key != "stdout"})
        self.assertTrue(all(line.decode() in replacement["stdout"].splitlines() for line in case.critical))
        recovery = Path(replacement["stdout"].rsplit("Full output: ", 1)[1].removesuffix("]"))
        self.assertEqual(recovery.read_bytes(), case.raw)
        with patch("last7.guard.reducer.post") as rewrite:
            emitted = guard.handle_hook(json.dumps(payload), observe_only=True, reduce=True,
                                        gateway=True, reduce_tools="classic")
        self.assertEqual(emitted, "")
        rewrite.assert_not_called()
