"""Mission 14.3.2: the calibration runner refuses contaminated conditions and analyses readings conservatively (no live session)."""
import json
import unittest
from pathlib import Path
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


def exp_sessions(per_block, order, rate, seed_noise=0.0, start=0.30):
    """Warm-up + blocks with a given per-session consumption (pts) per arm; readings quantized to whole points like the host."""
    out, used = [], start * 100
    mk = lambda i, arm, u, acc=True: {"id": f"x{i}", "arm": arm, "accepted": acc, "reading": {"five": int(u) / 100, "five_reset": RST, "seven": 0.5, "seven_reset": WRST}}
    out.append(mk(0, "A", used))
    i = 1
    for arm in order:
        for _ in range(per_block):
            used += rate[arm]
            out.append(mk(i, arm, used))
            i += 1
    return out


class Experiment(unittest.TestCase):
    def test_design_is_balanced_alternating_abba(self):
        o = calibrate.design_order(5)
        self.assertEqual(o, list("AGGAAGGAAG"))
        self.assertEqual((o.count("A"), o.count("G")), (5, 5))

    def test_window_guard(self):
        r = {"five": 0.4, "five_reset": 10_000}
        self.assertTrue(calibrate.window_ok(r, 10_000 - 6000)[0])
        self.assertFalse(calibrate.window_ok(r, 10_000 - 3000)[0])                  # too close to the reset
        self.assertFalse(calibrate.window_ok({"five": 0.7, "five_reset": 10_000}, 10_000 - 6000)[0])   # too little headroom

    def test_a_real_halving_is_supported_and_no_effect_is_inconclusive(self):
        order = calibrate.design_order(5)
        halved = calibrate.analyze_experiment(exp_sessions(5, order, {"A": 1.0, "G": 0.5}), 5, order)["windows"]["five_hour"]
        self.assertEqual(halved["verdict"], "SAVINGS_SUPPORTED")
        self.assertLess(halved["relative_change_vs_native"], -0.3)
        same = calibrate.analyze_experiment(exp_sessions(5, order, {"A": 0.6, "G": 0.6}), 5, order)["windows"]["five_hour"]
        self.assertEqual(same["verdict"], "NO_DETECTABLE_DIFFERENCE")
        worse = calibrate.analyze_experiment(exp_sessions(5, order, {"A": 0.5, "G": 1.0}), 5, order)["windows"]["five_hour"]
        self.assertEqual(worse["verdict"], "HIGHER_CONSUMPTION")

    def test_unmeasurable_excluded_blocks_and_separate_weekly(self):
        order = calibrate.design_order(3)
        a = calibrate.analyze_experiment(exp_sessions(3, order, {"A": 0.4, "G": 0.1}), 3, order)
        self.assertEqual(a["windows"]["seven_day"]["verdict"], "UNMEASURABLE")          # weekly never moved
        ss = exp_sessions(3, order, {"A": 1.0, "G": 0.5})
        for x in ss[7:10]:
            x["reading"]["five_reset"] = RST + 18000                                      # a window reset inside one block
        w = calibrate.analyze_experiment(ss, 3, order)["windows"]["five_hour"]
        self.assertTrue(any(e["reason"] == "window reset" for e in w["excluded"]))
        self.assertEqual(calibrate.analyze_experiment(ss[:5], 3, order)["windows"]["five_hour"]["verdict"], "UNMEASURABLE")

    def test_failed_attempts_stay_in_the_numerator(self):
        order = calibrate.design_order(3)
        ss = exp_sessions(3, order, {"A": 1.0, "G": 1.0})
        for x in ss[1:4]:
            x["accepted"] = False
        w = calibrate.analyze_experiment(ss, 3, order)["windows"]["five_hour"]
        b0 = w["blocks"][0]
        self.assertEqual((b0["points"], b0["accepted"], b0["pts_per_accepted"]), (3.0, 0, None))   # nothing accepted: block has no per-task rate
        self.assertEqual(w["verdict"], "UNMEASURABLE")


EVID = Path(__file__).resolve().parent.parent / "benchmarks" / "evidence"


class Integrity(unittest.TestCase):
    """Mission 14.3.3.1: replay of the recorded failed Tier 1 session and of the real calibration data."""

    def replay(self):
        return json.loads((EVID / "mission-14-3-3" / "failed-session-replay.json").read_text())["session"]

    def init_from(self, meta, extra=()):
        plugins = [{"name": p["name"], "source": p["source"], "path": "builtin" if p["builtin_path"] else "/x"} for p in meta["plugins"]] + list(extra)
        return {"plugins": plugins, "plugin_errors": [], "plugin_warnings": []}

    def test_recorded_failure_was_the_unlisted_builtin_plugin_not_the_arm(self):
        from benchmarks import measure
        s = self.replay()
        self.assertEqual({k for k, v in s["provider_checks"].items() if v is not True}, {"plugins"})
        names = [p["name"] for p in s["init_meta"]["plugins"]]
        self.assertIn("cc-plugin-easel", names)
        self.assertIsNotNone(measure.plugin_inventory(self.init_from(s["init_meta"]), "2.1.311"))                # accepted now
        old = {"2.1.311": tuple(n for n in measure.BUILTIN_PLUGINS["2.1.311"] if n != "cc-plugin-easel")}
        with mock.patch.dict(measure.BUILTIN_PLUGINS, old, clear=True):
            self.assertIsNone(measure.plugin_inventory(self.init_from(s["init_meta"]), "2.1.311"))               # the old list rejected it

    def test_validation_was_not_weakened(self):
        from benchmarks import measure
        meta = self.replay()["init_meta"]
        for extra in ({"name": "cc-plugin-evil", "source": "cc-plugin-evil@builtin", "path": "builtin"}, {"name": "cc-plugin-easel", "source": "cc-plugin-easel@market", "path": "builtin"},
                      {"name": "third-party", "source": "third-party@builtin", "path": "/home/x"}):
            self.assertIsNone(measure.plugin_inventory(self.init_from(meta, [extra]), "2.1.311"), extra)

    def test_native_arm_expects_host_persistence_and_still_rejects_optimizer_activity(self):
        from benchmarks import arena1412
        patch = mock.patch.object(arena1412, "TASK", "diff-review-c")
        patch.start()
        self.addCleanup(patch.stop)
        s = self.replay()
        r = {"status": "complete", "provider_setup_confirmed": True, "guard_setup_confirmed": s["guard_setup_confirmed"], "acceptance": s["acceptance"], "metrics": s["metrics"],
             "trace": dict(s["trace"]), "reduction": s["reduction"], "init_meta": s["init_meta"], "provider_checks": {}}
        rep = arena1412.session_report(Path("/nonexistent"), "x", "A", r, ("00" * 32, 54381))
        self.assertTrue(rep["valid_evidence"], rep["validity"])
        self.assertTrue(rep["host_persisted_output"])
        self.assertEqual(rep["accepted"], True)
        for mut in ({"gateway_marker": True}, {"last7_marker": True}, {"rtk_marker": True}):
            bad = dict(r, trace={**s["trace"], **mut})
            self.assertFalse(arena1412.session_report(Path("/nonexistent"), "x", "A", bad, ("00" * 32, 54381))["valid_evidence"], mut)
        self.assertFalse(arena1412.session_report(Path("/nonexistent"), "x", "A", dict(r, status="protocol_mismatch"), ("00" * 32, 54381))["valid_evidence"])
        self.assertFalse(arena1412.session_report(Path("/nonexistent"), "x", "A", dict(r, reduction={"reduced_results": 1}), ("00" * 32, 54381))["valid_evidence"])

    def test_adaptive_arm_still_requires_genuine_gateway_activation(self):
        from benchmarks import arena1412
        s = self.replay()                                   # a native-looking session labelled G must fail: no marker, host persisted
        r = {"status": "complete", "provider_setup_confirmed": True, "guard_setup_confirmed": True, "acceptance": s["acceptance"], "metrics": s["metrics"], "trace": dict(s["trace"]),
             "reduction": s["reduction"], "init_meta": s["init_meta"]}
        v = arena1412.session_report(Path("/nonexistent"), "x", "G", r, ("00" * 32, 54381))
        self.assertFalse(v["valid_evidence"])
        self.assertFalse(v["validity"]["not_host_persisted"])
        self.assertFalse(v["validity"]["gateway_marker_with_trusted_sha"])

    def test_placebo_on_real_calibration_data_finds_no_effect(self):
        """Pipeline check on recorded native consumption: labelling real native sessions A/G must not 'find' savings."""
        d = json.loads((EVID / "mission-14-3-2" / "calibration.json").read_text())
        ss = [{"id": s["id"], "accepted": s["accepted"], "reading": s["reading"]} for s in d["sessions"]]
        order = list("AGGAAGG")
        w = calibrate.analyze_experiment(ss, 1, order)["windows"]["five_hour"]
        self.assertNotIn(w["verdict"], ("SAVINGS_SUPPORTED", "HIGHER_CONSUMPTION"), w)
        self.assertEqual(sum(b["points"] for b in w["blocks"]), 4.0)                    # boundary readings telescope to the observed total
        self.assertEqual(calibrate.analyze_experiment(ss, 1, order)["windows"]["seven_day"]["verdict"], "UNMEASURABLE")


class Pipeline(unittest.TestCase):
    """Whole experiment() loop with the model and host replaced by a deterministic simulator: stopping rules, boundary readings and the written analysis."""

    def run_sim(self, per_block=2, blocks=2, rates=None, mutate=None, busy=False):
        import argparse
        import tempfile
        from benchmarks import arena1412, run
        rates = rates or {"A": 1.0, "G": 0.5}
        order = calibrate.design_order(blocks)
        seq = ["A"] + [x for x in order for _ in range(per_block)]
        root = Path(tempfile.mkdtemp())
        (root / "plan.json").write_text(json.dumps({"schedule": [{"id": f"s{i:02d}", "arm": arm} for i, arm in enumerate(seq)]}))
        state = {"used": 30.0, "n": 0}

        def trial(_root, sid):
            i = int(sid[1:])
            state["used"] += rates[seq[i]] if i else 0.0
            r = {"status": "complete", "acceptance": {"status": "passed", "run": 6}, "metrics": {"estimated_cost_usd": 0.07, "wall_seconds": 20}, "provider_setup_confirmed": True,
                 "quota": {"events": 1, "sequence": [{"five_hour": {"utilization": int(state["used"]) / 100, "resets_at": RST}, "seven_day": {"utilization": 0.5, "resets_at": WRST}}]}}
            if mutate:
                mutate(i, r)
            return r

        def report(_root, sid, arm, r, trusted):
            return {"valid_evidence": r.get("_valid", True), "validity": {}, "accepted": r["acceptance"]["status"] == "passed", "wall_seconds": 20, "tool_calls": 5, "tokens": {},
                    "plugins": ["cc-plugin-easel"], "host_persisted_output": arm == "A"}
        out = root / "out.json"
        a = argparse.Namespace(blocks_per_arm=blocks, per_block=per_block, budget=5.0, out=str(out), attest_account_idle=True)
        with mock.patch.object(arena1412, "prepare", return_value=root), mock.patch.object(arena1412, "trusted_native_sha", return_value=("0" * 64, 1)), \
                mock.patch.object(arena1412, "session_report", report), mock.patch.object(run, "run_trial", trial), \
                mock.patch.object(calibrate, "idle_check", return_value=["claude"] if busy else []), mock.patch.object(calibrate.time, "time", return_value=RST - 20000):
            calibrate.experiment(a)
        return json.loads(out.read_text())

    def test_complete_run_is_analysed_with_boundary_readings(self):
        ev = self.run_sim(per_block=5, blocks=5)
        self.assertEqual((ev["stop_reason"], len(ev["sessions"])), ("completed 51 sessions", 51))
        w = ev["analysis"]["windows"]["five_hour"]
        self.assertEqual(w["blocks_used"], 10)
        self.assertEqual(w["verdict"], "SAVINGS_SUPPORTED")
        self.assertAlmostEqual(sum(b["points"] for b in w["blocks"]), 5 * 5 * 1.0 + 5 * 5 * 0.5, delta=1.0)   # whole-point readings: the total is exact only to one step
        self.assertEqual(ev["analysis"]["windows"]["seven_day"]["verdict"], "UNMEASURABLE")

    def test_stopping_rules(self):
        self.assertTrue(self.run_sim(busy=True)["stop_reason"].startswith("INVALID: other Claude processes"))
        self.assertTrue(self.run_sim(mutate=lambda i, r: r.update(_valid=False) if i == 3 else None)["stop_reason"].startswith("INVALID evidence at s03"))
        self.assertTrue(self.run_sim(mutate=lambda i, r: r.update(quota={"events": 0, "sequence": []}) if i == 2 else None)["stop_reason"].startswith("INVALID evidence at s02"))
        reset = self.run_sim(mutate=lambda i, r: r["quota"]["sequence"][0]["five_hour"].update(resets_at=RST + 18000) if i == 4 else None)
        self.assertIn("window reset", reset["stop_reason"])
        rej = self.run_sim(mutate=lambda i, r: r["acceptance"].update(status="failed") if i in (3, 4, 5) else None)
        self.assertTrue(rej["stop_reason"].startswith("STOP: three consecutive rejected"))
        self.assertTrue(all(isinstance(rej["analysis"], str) for _ in [0]))        # incomplete runs are never analysed as a comparison

    def test_unsuitable_window_after_warmup_runs_nothing_else(self):
        ev = self.run_sim(mutate=lambda i, r: r["quota"]["sequence"][0]["five_hour"].update(utilization=0.9) if i == 0 else None)
        self.assertTrue(ev["stop_reason"].startswith("NOT STARTED"))
        self.assertEqual(len(ev["sessions"]), 1)


if __name__ == "__main__":
    unittest.main()
