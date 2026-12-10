"""Mission 14.2: quota intelligence is conservative: UNKNOWN/UNMEASURABLE unless a value can be established; intervals, never point guesses."""
import json
import unittest
from pathlib import Path
import tempfile
from unittest import mock

from last7 import quota, usage

NOW = 1_800_000_000.0
RESET = NOW + 2 * 3600


def s(t, five=None, week=None, sid="a", reset=RESET, wreset=NOW + 86400):
    return {"t": t, "sid": sid, "five_hour": None if five is None else {"used_pct": five, "resets_at": reset},
            "seven_day": None if week is None else {"used_pct": week, "resets_at": wreset}, "context_pct": None, "cost_usd": None}


class View(unittest.TestCase):
    def test_absent_is_unknown_never_zero(self):
        v = quota.view([], "five_hour", NOW)
        self.assertEqual(v["state"], "absent")
        self.assertNotIn("used_pct", v)

    def test_remaining_is_an_interval_of_the_quantization_step(self):
        v = quota.view([s(NOW - 60, five=40)], "five_hour", NOW)
        self.assertEqual((v["state"], v["remaining_pct"]), ("fresh", [59.0, 61.0]))
        self.assertEqual(v["seconds_to_reset"], 7200)

    def test_stale_and_reset(self):
        self.assertEqual(quota.view([s(NOW - 3600, five=40)], "five_hour", NOW)["state"], "stale")
        v = quota.view([s(NOW - 3600, five=40, reset=NOW - 10)], "five_hour", NOW)
        self.assertEqual(v["state"], "reset")
        self.assertNotIn("used_pct", v)                      # the new window's usage is unknown, not 0

    def test_fractional_readings_use_a_finer_step(self):
        self.assertEqual(quota.resolution([s(NOW, five=40.5)], "five_hour"), 0.1)


class Rate(unittest.TestCase):
    def test_unmeasurable_cases(self):
        cases = {"one reading": [s(NOW - 100, five=40)], "short span": [s(NOW - 300, five=40), s(NOW - 10, five=50)],
                 "small delta": [s(NOW - 3000, five=40), s(NOW - 10, five=42)],
                 "decrease": [s(NOW - 3000, five=50), s(NOW - 2000, five=60), s(NOW - 10, five=55)],
                 "window reset": [s(NOW - 3000, five=40, reset=NOW - 5), s(NOW - 2000, five=50, reset=NOW - 5)]}
        for name, samples in cases.items():
            self.assertEqual(quota.rate(samples, "five_hour", NOW)["verdict"], "UNMEASURABLE", name)

    def test_measured_interval_and_attribution(self):
        r = quota.rate([s(NOW - 3600, five=40, sid="a"), s(NOW - 10, five=48, sid="b")], "five_hour", NOW)
        self.assertEqual(r["verdict"], "MEASURED")
        lo, hi = r["pts_per_hour"]
        self.assertLess(lo, 8 * 3600 / 3590)
        self.assertGreater(hi, 8 * 3600 / 3590)
        self.assertEqual(r["last7_sessions_seen"], 2)
        self.assertIn("account-wide", r["attribution"])

    def test_old_readings_outside_the_lookback_are_ignored(self):
        old = [s(NOW - 5 * 3600, five=10), s(NOW - 4.9 * 3600, five=20)]
        self.assertEqual(quota.rate(old + [s(NOW - 10, five=50)], "five_hour", NOW)["verdict"], "UNMEASURABLE")


class Forecast(unittest.TestCase):
    def fc(self, used0, used1, span_h, to_reset_h):
        reset = NOW + to_reset_h * 3600
        samples = [s(NOW - span_h * 3600, five=used0, reset=reset), s(NOW - 5, five=used1, reset=reset)]
        v = quota.view(samples, "five_hour", NOW)
        return quota.forecast(v, quota.rate(samples, "five_hour", NOW))

    def test_verdicts(self):
        self.assertEqual(self.fc(30, 60, 1, 3)["verdict"], "AT_RISK")      # 30 pts/h, 40 left, 3 h to go
        self.assertEqual(self.fc(10, 14, 1, 1)["verdict"], "LASTS_UNTIL_RESET")          # ~4 pts/h, 86 left, 1 h to go
        self.assertEqual(self.fc(40, 50, 1, 5)["verdict"], "UNCERTAIN")                  # intervals straddle the reset

    def test_unknown_without_reliable_inputs(self):
        self.assertEqual(quota.forecast({"state": "absent"}, {"verdict": "MEASURED"})["verdict"], "UNKNOWN")
        v = quota.view([s(NOW - 5, five=40)], "five_hour", NOW)
        self.assertEqual(quota.forecast(v, quota.rate([s(NOW - 5, five=40)], "five_hour", NOW))["verdict"], "UNKNOWN")


class Recommendations(unittest.TestCase):
    def test_low_quota_advice_never_changes_model_effort_or_permissions(self):
        samples = [s(NOW - 3600, five=30), s(NOW - 5, five=60)]
        rep = quota.report(samples, [], NOW)
        text = " ".join(rep["recommendations"])
        self.assertIn("last7 preserve", text)
        self.assertIn("never changes your model, effort, permissions or task", text)

    def test_efficiency_option_needs_recorded_large_outputs_and_claims_no_quota_saving(self):
        big = [{"ev": "tool", "tool": "Bash", "out": 20000}] * 3
        rec = " ".join(quota.report([], big, NOW)["recommendations"])
        self.assertIn("--reduce", rec)
        self.assertIn("UNMEASURED", rec)
        self.assertEqual(quota.report([], big[:2], NOW)["recommendations"], [])
        self.assertEqual(quota.large_outputs([{"ev": "tool", "tool": "Read", "out": 99999}, {"ev": "tool", "tool": "Bash", "out": 100}])["count"], 0)

    def test_nothing_recorded_means_unknown_everywhere(self):
        rep = quota.report([], [], NOW)
        self.assertTrue(all(w["forecast"]["verdict"] == "UNKNOWN" for w in rep["windows"].values()))
        self.assertEqual(rep["recommendations"], [])


class Evidence(unittest.TestCase):
    def sess(self, sid, t0, t1, five0, five1, reset=RESET):
        return [s(t0, five=five0, sid=sid, reset=reset), s(t1, five=five1, sid=sid, reset=reset)]

    def test_validate_statusline_flags_bad_units_and_reset_semantics(self):
        good = quota.validate_statusline([s(NOW, five=11, week=94)])
        self.assertTrue(good["windows"]["five_hour"]["reliable_for_use"])
        self.assertIn("behaviour across a reset (needs readings from two windows)", good["windows"]["five_hour"]["not_checked"])
        bad = quota.validate_statusline([s(NOW, five=140), s(NOW, five=30, reset=NOW - 5)])
        self.assertFalse(bad["windows"]["five_hour"]["reliable_for_use"])
        self.assertEqual(quota.validate_statusline([])["windows"]["five_hour"]["reliable_for_use"], False)

    def test_records_never_attribute_account_wide_changes(self):
        samples = self.sess("a", NOW - 900, NOW - 10, 40, 47) + self.sess("b", NOW - 600, NOW - 100, 41, 44)
        ev = [{"sid": "a", "ev": "tool", "tool": "Bash", "out": 20000, "opt": "gateway"}, {"sid": "a", "ev": "tool", "tool": "Read", "rec": True},
              {"sid": "a", "ev": "tool", "tool": "Bash", "out": 100, "opt": "reducer"}]
        recs = {r["session"]: r for r in quota.session_evidence(samples, ev, {"a": "success"})}
        a = recs["a"]
        self.assertEqual((a["five_hour"]["before_pct"], a["five_hour"]["after_pct"], a["five_hour"]["delta_pts"], a["five_hour"]["delta_uncertainty_pts"]), (40, 47, 7, 2.0))
        self.assertFalse(a["quota_delta_attributable_to_session_or_last7"])
        self.assertEqual(a["concurrency"]["other_sessions_with_overlapping_readings"], 1)
        self.assertEqual((a["optimizer_engagement"], a["recovery_reads"], a["task_outcome"]), ({"gateway_results": 1, "reducer_results": 1, "large_bash_outputs": 1}, 1, "success"))
        self.assertTrue(a["provider_tokens"].startswith("UNKNOWN"))
        self.assertTrue(recs["b"]["task_outcome"].startswith("UNKNOWN"))
        self.assertEqual(recs["b"]["recovery_reads"], "UNKNOWN (no tool events recorded for this session)")

    def test_a_window_reset_inside_a_session_is_unmeasurable(self):
        r = quota.session_evidence([s(NOW - 900, five=90, sid="a"), s(NOW - 10, five=3, sid="a", reset=RESET + 18000)], [], {})[0]
        self.assertEqual(r["five_hour"]["verdict"], "UNMEASURABLE")
        self.assertIsNone(r["five_hour"]["delta_pts"])

    def test_export_has_no_paths_or_content_and_keeps_classes_separate(self):
        root = Path(tempfile.mkdtemp())
        for sm in self.sess("a", NOW - 900, NOW - 10, 40, 47):
            usage.record(root, {**usage.parse_statusline({"session_id": "a", "rate_limits": {"five_hour": {"used_percentage": sm["five_hour"]["used_pct"], "resets_at": int(RESET)}}}, now=sm["t"])})
        import io
        from contextlib import redirect_stdout
        out = root / "ev.json"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(quota.run(["outcome", "success", "--path", str(root)]), 0)
            self.assertEqual(quota.run(["evidence", "--export", str(out), "--path", str(root)]), 0)
            self.assertEqual(quota.run(["outcome", "maybe", "--path", str(root)]), 2)
        text = out.read_text()
        ev = json.loads(text)
        self.assertEqual(ev["evidence_class"], "observational")
        self.assertEqual(ev["records"][0]["task_outcome"], "success")
        self.assertNotIn(str(root), text)
        self.assertIn("never merged", ev["controlled_evidence"])

    def test_event_flags_for_recovery_reads_and_gateway_engagement(self):
        from last7 import guard
        root = Path(tempfile.mkdtemp())
        spill = root / ".last7" / "runtime" / "spill" / "x.txt"
        spill.parent.mkdir(parents=True)
        spill.write_text("orig")
        e = guard.build_event({"hook_event_name": "PostToolUse", "tool_name": "Read", "tool_input": {"file_path": str(spill)}, "cwd": str(root), "tool_response": {}}, root, "salt", NOW)
        self.assertTrue(e.get("rec"))
        e2 = guard.build_event({"hook_event_name": "PostToolUse", "tool_name": "Read", "tool_input": {"file_path": str(root / "a.py")}, "cwd": str(root), "tool_response": {}}, root, "salt", NOW)
        self.assertNotIn("rec", e2)
        g = guard.build_event({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "git diff a b"}, "cwd": str(root),
                               "tool_response": {"stdout": "x\n[LAST7 gateway: original 9 bytes, sha256 ab]\n"}}, root, "salt", NOW)
        self.assertEqual(g.get("opt"), "gateway")
        self.assertNotIn("sha256", json.dumps(g))


class Profiles(unittest.TestCase):
    def install(self, *flags):
        import subprocess
        import sys
        d = Path(tempfile.mkdtemp())
        r = subprocess.run([sys.executable, "-B", "-m", "last7", "guard", "install", "--claude", "--path", str(d), "--yes", *flags], capture_output=True, text=True,
                           env={**__import__("os").environ, "PYTHONPATH": str(Path(__file__).resolve().parent.parent), "HOME": str(d)})
        self.assertEqual(r.returncode, 0, r.stderr)
        cfg = json.loads((d / ".claude" / "settings.local.json").read_text())
        hooks = {h["command"].split("guard ")[1] for g in cfg["hooks"].values() for x in g for h in x["hooks"]}
        return hooks, cfg["statusLine"]["command"].split("guard ")[1], cfg

    def test_profiles_only_select_existing_opt_in_hooks(self):
        self.assertEqual(self.install("--profile", "standard")[:2], ({"hook"}, "statusline"))
        self.assertEqual(self.install("--profile", "adaptive")[:2], ({"hook --reduce --gateway"}, "statusline"))
        hooks, status, cfg = self.install("--profile", "survival")
        self.assertEqual((hooks, status), ({"hook --inject-context --reduce --gateway"}, "statusline --checkpoint-at 85"))
        self.assertEqual(self.install("--profile", "survival", "--checkpoint-at", "70")[1], "statusline --checkpoint-at 70")
        for k in ("model", "effortLevel", "permissions", "env"):
            self.assertNotIn(k, cfg)                                 # never touches model, effort or permissions


class Budget(unittest.TestCase):
    def test_budget_never_invents_a_per_task_cost(self):
        rep = quota.report([s(NOW - 60, five=40)], [], NOW)
        b = quota.budget(rep, None)["five_hour"]
        self.assertIsNone(b["tasks_that_fit"])
        self.assertIn("UNMEASURED", b["note"])
        self.assertEqual(quota.budget(rep, 5)["five_hour"]["tasks_that_fit"], [11, 12])     # remaining 59-61 pts
        self.assertEqual(quota.budget(rep, 5)["seven_day"]["verdict"], "UNKNOWN")


class Cli(unittest.TestCase):
    def test_cli_reads_stored_statusline_samples(self):
        import io
        from contextlib import redirect_stdout
        root = Path(tempfile.mkdtemp())
        m = usage.parse_statusline({"session_id": "x", "rate_limits": {"five_hour": {"used_percentage": 40, "resets_at": int(NOW + 7200)}}}, now=NOW - 5)
        usage.record(root, m)
        buf = io.StringIO()
        with redirect_stdout(buf), mock.patch.object(quota.time, "time", return_value=NOW):
            self.assertEqual(quota.run(["--path", str(root), "--json"]), 0)
        rep = json.loads(buf.getvalue())
        self.assertEqual(rep["windows"]["five_hour"]["view"]["state"], "fresh")
        self.assertEqual(rep["windows"]["seven_day"]["view"]["state"], "absent")


if __name__ == "__main__":
    unittest.main()
