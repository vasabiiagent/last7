import json
import tempfile
import time
import unittest
from pathlib import Path

from benchmarks import configs, run
from last7 import guard, mission, optimizer, precision, store
from tests.helpers import TempDirCase
from tests.test_v5 import post, pre

T0 = 1_800_000_000
ISO = "2027-01-15T08:00:00Z"
V_AT = 1_800_000_000.0


def m(*results):
    return {"objectives": [{"id": i, "type": "manual" if r and r[1] == "manual" else "file", "spec": f"f{i}.txt",
                            "result": ({"status": r[0], "evidence": r[1], "checked_at": r[2] if len(r) > 2 else ISO}
                                       if r else None)} for i, r in enumerate(results, 1)]}


def ev(t, kind="write", e="tool", **kw):
    return {"t": t, "ev": e, "kind": kind, "scope": "", **kw}


class PrecisionTests(TempDirCase):
    def test_next_unfinished_and_complete(self):
        mis = m(("verified", "automatic", "2000-01-01T00:00:00Z"), None, ("failed", "automatic"))
        a = precision.next_action(mis, [])
        self.assertEqual((a["code"], a["progress"]["next"][0]), (precision.CONTINUE, 2))
        self.assertIn("objective 2", a["message"])
        done = precision.next_action(m(("verified", "automatic", "2000-01-01T00:00:00Z")), [])
        self.assertEqual(done["code"], precision.COMPLETE)

    def test_stale_verification_after_edit_and_labels(self):
        mis = m(("verified", "automatic", "2000-01-01T00:00:00Z"), ("verified", "manual"))
        self.assertEqual(precision.next_action(mis, [])["code"], precision.COMPLETE)
        a = precision.next_action(mis, [ev(T0)])
        self.assertEqual((a["code"], a["progress"]["next"][0]), (precision.REVERIFY, 1))
        self.assertEqual((a["progress"]["stale"], a["progress"]["user_confirmed"], a["progress"]["verified"]), (1, 1, 0))

    def test_recommendation_priority_and_failopen(self):
        fails = [{"t": T0 + i, "ev": "fail", "tool": "Bash", "kind": "exec", "fp": "x", "scope": ""} for i in range(3)]
        self.assertEqual(precision.next_action(None, fails)["code"], precision.CHANGE_STRATEGY)
        hot = {"context_pct": 90}
        self.assertEqual(precision.next_action(None, fails, hot)["code"], precision.PRESERVE)
        for bad in (None, {}, {"context_pct": "x"}, {"five_hour": 5}):
            self.assertIsNone(precision.next_action(None, [], bad)["code"])
        for junk in ({"objectives": 5}, {"objectives": [None, 3, {"result": 7}]}, "x"):
            precision.next_action(junk, [{"t": 1}], None)  # must not raise

    def test_repeated_investigation_detected(self):
        reads = [{"t": T0 + i, "ev": "tool", "kind": "read", "fp": "r", "ver": "1", "tgt": "t", "scope": ""} for i in range(3)]
        a = precision.next_action(None, reads)
        self.assertEqual((a["code"], a["repeated_investigations"]), (precision.REUSE_FINDINGS, 1))

    def test_label_untrusted_text_capped(self):
        mis = m(None)
        mis["objectives"][0]["spec"] = "x\x1b[31m" * 100
        msg = precision.next_action(mis, [])["message"]
        self.assertNotIn("\x1b", msg)
        self.assertLess(len(msg), 120)

    def test_stale_verification_advisory_via_hook_once(self):
        mis = mission.start(self.root, "t", [("file", "a.txt")], now=T0 - 10)
        mis["objectives"][0]["result"] = {"status": "verified", "evidence": "automatic", "checked_at": "2000-01-01T00:00:00Z"}
        mission._save_active(self.root, mis)
        post(self.root, "s", "Write", {"file_path": str(self.root / "a.txt")}, T0)
        out = pre(self.root, "s", "Bash", {"command": "ls"}, T0 + 100)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("PRECISION_REVERIFY", ctx)
        self.assertLessEqual(len(ctx), guard.MAX_ADVISORY_CHARS)
        self.assertEqual(pre(self.root, "s", "Bash", {"command": "ls"}, T0 + 400), "")       # deduplicated
        self.assertEqual(pre(self.root, "other", "Bash", {"command": "ls"}, T0 + 400), "")   # other session: no edit seen
        w = optimizer.waste_evidence(store.session_events(self.root, "s"))
        self.assertEqual(w["detected"]["precision_advisories"], 1)
        self.assertEqual(w["confirmed_prevented"], 0)

    def test_breaker_unaffected_with_precision(self):
        guard.set_intervene(self.root, on=True)
        c = {"command": "python x.py"}
        for i in range(3):
            post(self.root, "s", "Bash", c, T0 + i, fail=True)
        self.assertIn("deny", pre(self.root, "s", "Bash", c, T0 + 10))

    def test_status_shows_recommendation_and_overhead(self):
        mission.start(self.root, "t", [("manual", "ship it")], now=T0)
        d = guard.intervention_summary(self.root)
        self.assertEqual(d["precision"]["code"], precision.CONTINUE)
        self.assertIn("recommended next", " ".join(m for _, m in guard.intervention_status(self.root)))
        t = time.perf_counter()
        guard.intervention_summary(self.root)
        self.assertLess(time.perf_counter() - t, 1.0)


class BenchConfigTests(unittest.TestCase):
    def test_plan_counterbalanced_isolated_and_acceptance_outside(self):
        out = Path(tempfile.mkdtemp())
        s = configs.plan(out, "2.1.311", "claude-sonnet-4-6", "low", reps=3, competitors=("rival",))
        self.assertEqual(json.loads((out / "suite.json").read_text())["mode"], "prepared-not-run")
        self.assertFalse(s["arms"]["D:rival"]["available"])
        arms = list(s["arms"])
        for task in run.CHALLENGES:
            rows = [r for r in s["schedule"] if r["task"] == task]
            self.assertEqual(len(rows), 3 * len(arms))
            for arm in arms:
                self.assertEqual(sum(1 for r in rows if r["arm"] == arm), 3)
        for r in s["schedule"]:
            files = {p.name for p in (out / "workspaces" / r["id"] / "project").iterdir()}
            self.assertNotIn("acceptance.py", files)
        for task, a in s["acceptance"].items():
            self.assertEqual(run.digest(Path(a["path"])), a["sha256"])
            self.assertFalse(Path(a["path"]).is_relative_to(out))

    def test_latin_square_and_required_pins(self):
        o = configs.latin_orders(["A", "B", "C"], 3)
        for pos in range(3):
            self.assertEqual(sorted(r[pos] for r in o), ["A", "B", "C"])
        with self.assertRaises(ValueError):
            configs.plan(tempfile.mkdtemp(), "", "m", "low")

    def test_arm_settings_and_state(self):
        log = Path("/x/log")
        self.assertNotIn("hooks", configs.arm_settings("A", log))
        self.assertIn("PreToolUse", configs.arm_settings("B", log)["hooks"])
        self.assertEqual(guard.intervene_config(Path(tempfile.mkdtemp()))["mode"], "advisory")
        root = Path(tempfile.mkdtemp()).resolve()
        configs.apply_arm_state(root, "B")
        self.assertEqual(guard.intervene_config(root)["mode"], "advisory")
        configs.apply_arm_state(root, "C")
        self.assertEqual(guard.intervene_config(root)["mode"], "active")

    def test_summary_failures_counted_and_unknown_stays_unknown(self):
        rows = [{"task": "t", "arm": "A", "rep": 1, "accepted": True, "status": "ok", "cost_usd": 0.1},
                {"task": "t", "arm": "A", "rep": 2, "accepted": False, "status": "ok", "cost_usd": 0.3},
                {"task": "t", "arm": "B", "rep": 1, "accepted": True, "status": "ok", "cost_usd": None}]
        s = configs.summarize(rows)["arms"]
        self.assertEqual((s["A"]["trials"], s["A"]["accepted"], s["A"]["cost_per_success_usd"]), (2, 1, 0.4))
        self.assertIsNone(s["B"]["cost_per_success_usd"])
        with self.assertRaises(ValueError):
            configs.summarize([{"arm": "A"}])


class RunnerTests(unittest.TestCase):
    def test_offline_preflight_all_pass(self):
        res = configs.preflight()
        self.assertEqual({k: v for k, v in res.items() if not v[0]}, {})
        self.assertGreaterEqual(len(res), 20)

    def test_synthetic_suite_rows_report_and_inconclusive(self):
        root = run.prepare(["ledger-sync"], 2, "A", "claude-sonnet-4-6", "low", "2.1.311", 6, 0.35, 120,
                           synthetic=True, second="C", tools=(*run.measure.TOOLS, "Bash"))
        plan = run.load_json(root / "plan.json")
        self.assertEqual([t["arm"] for t in plan["schedule"]], ["A", "C", "C", "A"])
        rows = configs.rows_from_suite(root)
        self.assertTrue(all(r["status"] == "not_run" and r["cost_usd"] is None for r in rows))
        self.assertEqual(configs.verdict(configs.summarize(rows))["verdict"], "INCONCLUSIVE")
        first = plan["schedule"][0]
        run.run_trial(root, first["id"], synthetic_stream=run.synthetic_events(plan, root / first["id"] / "project"))
        rows = configs.rows_from_suite(root)
        done = [r for r in rows if r["status"] != "not_run"]
        self.assertEqual(len(done), 1)
        self.assertFalse(done[0]["accepted"])          # unchanged starter fails independent acceptance
        sm = configs.summarize(rows)
        self.assertIsNone(sm["arms"]["A"]["cost_per_success_usd"])
        self.assertEqual(configs.verdict(sm)["verdict"], "INCONCLUSIVE")

    def test_verdict_only_from_valid_complete_results(self):
        def row(arm, cost, ok=True):
            return {"task": "t", "arm": arm, "rep": 1, "accepted": ok, "status": "ok", "cost_usd": cost}
        v = configs.verdict(configs.summarize([row("A", 0.10), row("C", 0.08)]))
        self.assertEqual((v["verdict"], v["cost_per_success_delta_pct"], v["direction"]), ("PRELIMINARY", -20.0, "lower"))
        worse = configs.verdict(configs.summarize([row("A", 0.10), row("C", 0.12)]))
        self.assertEqual(worse["direction"], "higher")
        bad = row("C", 0.01)
        bad["valid"] = False
        self.assertEqual(configs.verdict(configs.summarize([row("A", 0.1), bad]))["verdict"], "INCONCLUSIVE")

    def test_competitor_manifest_never_claims_tested(self):
        m = json.loads((run.HERE / "competitors.json").read_text())
        for e in m["entries"]:
            if e["arm"].startswith("D"):
                self.assertEqual(e["status"], "NOT TESTED")


if __name__ == "__main__":
    unittest.main()


class DemoTests(unittest.TestCase):
    def test_circuit_breaker_demo_runs_offline_and_denies_once(self):
        import subprocess, sys
        from pathlib import Path
        demo = Path(__file__).resolve().parents[1] / "docs" / "examples" / "circuit-breaker-demo.py"
        out = subprocess.run([sys.executable, "-I", str(demo)], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("CONTROLLED DEMONSTRATION", out.stdout)
        self.assertIn("DENY:", out.stdout)
        self.assertEqual(out.stdout.count("DENY:"), 1)
