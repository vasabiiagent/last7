"""Mission 14.3.2: the calibration runner refuses contaminated conditions and analyses readings conservatively (no live session)."""
import json
import unittest
from unittest import mock

from benchmarks import calibrate

RST, WRST = 1796943600.0, 1797120000.0


def sess(i, five, seven=0.48, acc=True, cost=0.06, reset=RST, reading=True):
    return {"id": f"s{i}", "accepted": acc, "status": "complete", "cost_usd": cost,
            "reading": {"five": five, "five_reset": reset, "seven": seven, "seven_reset": WRST} if reading else None}


class Guards(unittest.TestCase):
    def test_refuses_inside_claude_code_and_without_attestation(self):
        self.assertTrue(calibrate.inside_claude({"CLAUDECODE": "1"}))
        self.assertTrue(calibrate.inside_claude({"CLAUDE_CODE_SESSION_ID": "x"}))
        self.assertFalse(calibrate.inside_claude({"PATH": "/bin"}))
        with mock.patch.dict("os.environ", {"CLAUDECODE": "1"}):
            self.assertEqual(calibrate.main(["run", "--attest-account-idle", "--out", "/tmp/x.json"]), 3)
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(calibrate.main(["run", "--out", "/tmp/x.json"]), 3)
            self.assertEqual(calibrate.main(["run", "--attest-account-idle"]), 3)

    def test_idle_check_sees_other_claude_processes_but_not_itself_or_look_alikes(self):
        ps = "  10 /opt/homebrew/Caskroom/claude-code/2.1.311/claude --print\n  11 /bin/zsh -l\n  12 python3 -m benchmarks.calibrate run\n  13 vim claude-notes.txt\n  14 node /x/@anthropic-ai/claude-code/cli.js"
        self.assertEqual(len(calibrate.claude_processes(ps)), 2)
        self.assertEqual(len(calibrate.claude_processes(ps, {10, 14})), 0)


class Analysis(unittest.TestCase):
    def five(self, sessions):
        return calibrate.analyze(sessions)["windows"]["five_hour"]

    def test_measured_requires_three_steps_and_one_window(self):
        ok = [sess(i, 0.50 + 0.01 * i) for i in range(8)]
        w = self.five(ok)
        self.assertEqual((w["verdict"], w["observed_total_pts"], w["observed_sessions"]), ("MEASURED", 7.0, 7))
        self.assertEqual(w["per_session_pts"], [1.0] * 7)
        lo, hi = w["pts_per_accepted_task"]
        self.assertTrue(lo < 1.0 < hi)
        self.assertEqual(self.five([sess(0, 0.50), sess(1, 0.51)])["verdict"], "UNMEASURABLE")          # one step
        self.assertEqual(self.five([sess(0, 0.50)])["verdict"], "UNMEASURABLE")
        self.assertEqual(self.five([sess(0, 0.50), sess(1, 0.60, reset=RST + 18000)])["verdict"], "UNMEASURABLE")   # window reset
        self.assertEqual(self.five([sess(0, 0.60), sess(1, 0.50), sess(2, 0.70)])["verdict"], "UNMEASURABLE")       # decrease
        self.assertEqual(self.five([sess(0, 0.5, reading=False), sess(1, 0.6, reading=False)])["verdict"], "UNMEASURABLE")

    def test_failed_attempts_stay_in_the_accounting_and_weekly_is_separate(self):
        ss = [sess(0, 0.50), sess(1, 0.55, acc=False), sess(2, 0.60), sess(3, 0.65, seven=0.49)]
        a = calibrate.analyze(ss)
        self.assertEqual((a["accepted"], a["failed_or_rejected"]), (3, 1))
        self.assertEqual(a["windows"]["five_hour"]["observed_total_pts"], 15.0)
        self.assertEqual(a["windows"]["seven_day"]["verdict"], "UNMEASURABLE")                           # 1 pt of weekly: below 3 steps
        self.assertIn("pts_per_session_all_attempts", a["windows"]["five_hour"])
        self.assertIn("effect_50pct", a["next_experiment_planning"]["native_vs_adaptive_5h"])

    def test_consumption_never_uses_cost(self):
        cheap = calibrate.analyze([sess(0, 0.50, cost=0.001), sess(1, 0.60, cost=0.001)])["windows"]["five_hour"]
        dear = calibrate.analyze([sess(0, 0.50, cost=9.0), sess(1, 0.60, cost=9.0)])["windows"]["five_hour"]
        self.assertEqual(cheap, dear)

    def test_finer_data_changes_the_resolution(self):
        w = self.five([sess(0, 0.500), sess(1, 0.5105), sess(2, 0.5310)])
        self.assertEqual(w["resolution_pts"], 0.1)

    def test_reading_extracts_the_raw_last_host_reading(self):
        r = {"quota": {"events": 2, "sequence": [{"five_hour": {"utilization": 0.1234567, "resets_at": RST}, "seven_day": {"utilization": 0.2, "resets_at": WRST}},
                                                 {"five_hour": {"utilization": 0.1334567, "resets_at": RST}, "seven_day": {"utilization": 0.2, "resets_at": WRST}}]}}
        self.assertEqual(calibrate.reading(r)["five"], 0.1334567)
        self.assertIsNone(calibrate.reading({"quota": {"sequence": []}}))


if __name__ == "__main__":
    unittest.main()
