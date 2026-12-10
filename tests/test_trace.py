"""Mission 14.1.2b: the live engagement detector matches results to `git diff` calls by id and sees each optimizer's own marker."""
import unittest

from benchmarks import measure


def ev(text, cmd="git diff a b", error=False):
    return [{"message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": cmd}}]}},
            {"message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": text, "is_error": error}]}}]


class Trace(unittest.TestCase):
    def test_rtk_output_without_diff_text_is_detected(self):
        t = measure.trace(ev("src/a.py +3 -1\n... (more changes truncated)\n[full diff: rtk git diff --no-compact]"))
        self.assertTrue(t["rtk_marker"] and not t["last7_marker"])
        self.assertEqual(len(t["diff_result_bytes"]), 1)

    def test_last7_marker_and_unrelated_results(self):
        self.assertTrue(measure.trace(ev("x\n[LAST7 reduced successful output: 1 of 9 chars shown, 1 of 2 lines. Full output: /p]"))["last7_marker"])
        t = measure.trace(ev("plain", cmd="ls"))
        self.assertEqual(t["diff_result_bytes"], [])
        self.assertFalse(measure.trace(ev("boom", error=True))["diff_result_bytes"])

    def test_host_persisted_preview_is_not_credited_to_either_optimizer(self):
        t = measure.trace(ev("<persisted-output>\nOutput too large (35.6KB). Full output saved to: /x\n"))
        self.assertTrue(t["host_persisted_marker"] and not t["last7_marker"] and not t["rtk_marker"])


if __name__ == "__main__":
    unittest.main()
