import json
import time
import unittest
from unittest import mock

from last7 import dashboard, guard, optimizer, store
from tests.helpers import TempDirCase
from tests.test_v5 import post, pre

T0 = 1_800_000_000
CMD = {"command": "python build_report.py --input data.csv"}


def decision(out):
    return json.loads(out)["hookSpecificOutput"] if out else None


class InterventionTests(TempDirCase):
    def fails(self, n, sid="s", cmd=CMD, t=T0, **kw):
        for i in range(n):
            post(self.root, sid, "Bash", cmd, t + i, fail=True, **kw)

    def ints(self, sid="s"):
        return [e for e in store.session_events(self.root, sid) if e.get("ev") == "int"]

    def test_normal_operation_proceeds(self):
        guard.set_intervene(self.root, on=True)
        self.assertEqual(pre(self.root, "s", "Bash", CMD, T0), "")
        self.fails(2)
        self.assertNotIn("permissionDecision", pre(self.root, "s", "Bash", CMD, T0 + 5))  # advisory only

    def test_repeated_identical_failures_denied_with_documented_contract(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3)
        out = decision(pre(self.root, "s", "Bash", CMD, T0 + 10))
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("allow-once", out["permissionDecisionReason"])
        self.assertNotIn("allow", {k for k in out if k != "permissionDecision"} - {"permissionDecisionReason"})
        self.assertEqual([e["act"] for e in self.ints()], ["deny"])

    def test_advisory_default_never_blocks(self):
        self.fails(6)
        for off in (10, 40, 80):
            out = pre(self.root, "s", "Bash", CMD, T0 + off)
            self.assertNotIn("permissionDecision", out)
        guard.set_intervene(self.root, on=True)
        guard.set_intervene(self.root, on=False)
        self.assertNotIn("permissionDecision", pre(self.root, "s", "Bash", CMD, T0 + 200))
        self.assertEqual(self.ints(), [])

    def test_changed_inputs_or_state_invalidate_evidence(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3)
        other = {"command": "python build_report.py --input other.csv"}
        self.assertEqual(pre(self.root, "s", "Bash", other, T0 + 10), "")
        post(self.root, "s", "Write", {"file_path": "x.py"}, T0 + 11)       # edit
        self.assertEqual(pre(self.root, "s", "Bash", CMD, T0 + 12), "")
        self.fails(2, t=T0 + 20)
        post(self.root, "s", "Bash", {"command": "pip install foo"}, T0 + 30)  # state change
        self.fails(1, t=T0 + 40)
        self.assertNotIn("permissionDecision", pre(self.root, "s", "Bash", CMD, T0 + 50))
        self.assertEqual(self.ints(), [])

    def test_sessions_and_agents_isolated(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3, sid="a")
        self.assertEqual(pre(self.root, "b", "Bash", CMD, T0 + 10), "")
        self.assertEqual(pre(self.root, "a", "Bash", CMD, T0 + 10, agent="sub"), "")
        self.assertIn("deny", pre(self.root, "a", "Bash", CMD, T0 + 10))

    def test_legitimate_retry_and_denial_loop_bounded(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3)
        self.assertIn("deny", pre(self.root, "s", "Bash", CMD, T0 + 10))
        self.assertNotIn("permissionDecision", pre(self.root, "s", "Bash", CMD, T0 + 11))  # retry allowed
        post(self.root, "s", "Bash", CMD, T0 + 12, fail=True)
        self.assertNotIn("permissionDecision", pre(self.root, "s", "Bash", CMD, T0 + 13))
        self.assertEqual([e["act"] for e in self.ints()], ["deny", "bounded", "bounded"])

    def test_session_cap_and_cooldown(self):
        guard.set_intervene(self.root, on=True)
        cmds = [{"command": f"python job{i}.py"} for i in range(5)]
        acts = []
        for i, c in enumerate(cmds):
            self.fails(3, cmd=c, t=T0 + i * 100)
            pre(self.root, "s", "Bash", c, T0 + i * 100 + 50)
        acts = [e["act"] for e in self.ints()]
        self.assertEqual(acts.count("deny"), optimizer.INT_MAX_PER_SESSION)
        self.assertEqual(len(acts), 5)
        # cooldown: a second distinct eligible command right after a denial proceeds
        self.fails(3, sid="c", cmd=cmds[0], t=T0)
        self.fails(3, sid="c", cmd=cmds[1], t=T0 + 5)
        self.assertIn("deny", pre(self.root, "c", "Bash", cmds[1], T0 + 8))
        self.fails(3, sid="c", cmd=cmds[2], t=T0 + 9)
        self.assertNotIn("deny", pre(self.root, "c", "Bash", cmds[2], T0 + 12))

    def test_manual_override_and_disable(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3)
        guard.set_intervene(self.root, allow_once=True)
        self.assertNotIn("deny", pre(self.root, "s", "Bash", CMD, T0 + 10))
        self.assertEqual(self.ints()[0]["act"], "override")
        self.assertEqual(guard.intervene_config(self.root), {"mode": "active", "allow": 0})
        self.assertEqual(guard.set_intervene(self.root, on=False)["mode"], "advisory")

    def test_override_is_consumed_once(self):
        guard.set_intervene(self.root, on=True)
        guard.set_intervene(self.root, allow_once=True)
        self.fails(3)
        pre(self.root, "s", "Bash", CMD, T0 + 10)
        pre(self.root, "s", "Bash", CMD, T0 + 11)
        self.assertEqual([e["act"] for e in self.ints()], ["override", "bounded"])

    def test_malformed_config_and_evidence_fail_safe(self):
        d = store._make(self.root)
        (d / guard.INTERVENE_FILE).write_text("{not json")
        self.assertEqual(guard.intervene_config(self.root), {"mode": "advisory", "allow": 0})
        (d / guard.INTERVENE_FILE).write_text(json.dumps({"mode": "active", "allow": "x"}))
        self.assertEqual(guard.intervene_config(self.root), {"mode": "active", "allow": 0})
        self.fails(3)
        junk = [{"t": T0, "ev": "fail"}, {"t": T0, "ev": "fail", "fp": None},
                {"t": T0, "ev": "int", "act": 7}, {"t": T0, "ev": 5}]
        self.assertEqual(optimizer.circuit(junk, {"kind": "exec", "fp": "x"})["decision"], optimizer.PROCEED)
        self.assertEqual(optimizer.circuit([], {"kind": "exec"})["decision"], optimizer.PROCEED)
        self.assertEqual(guard.handle_hook("not json"), "")
        self.assertEqual(guard.handle_hook(json.dumps({"hook_event_name": "PreToolUse"})), "")

    def test_exempt_commands_never_intervened(self):
        guard.set_intervene(self.root, on=True)
        for c in ("curl https://example.com/api", "git status", "sudo make install", "pytest --version"):
            tin = {"command": c}
            self.fails(3, cmd=tin, sid=c)
            self.assertNotIn("deny", pre(self.root, c, "Bash", tin, T0 + 10))

    def test_env_kill_switch(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3)
        with mock.patch.dict("os.environ", {"LAST7_NO_INTERVENE": "1"}):
            self.assertNotIn("deny", pre(self.root, "s", "Bash", CMD, T0 + 10))

    def test_evidence_records_are_accurate(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3)
        pre(self.root, "s", "Bash", CMD, T0 + 10)          # deny
        post(self.root, "s", "Bash", {"command": "ls src"}, T0 + 11)  # strategy changed
        ev = optimizer.intervention_evidence(store.session_events(self.root, "s"))
        o = ev["observed"]
        self.assertEqual((o["denied"], o["overrides"], o["bounded_allowed"], o["eligible"]), (1, 0, 0, 1))
        self.assertEqual(o["after_denial"], {"emitted": 1, "repeated": 0, "changed": 1, "unresolved": 0})
        self.assertGreaterEqual(o["overhead_ms_total"], 0)
        self.assertIsNone(ev["inferred"]["avoided_cost"])
        json.dumps(ev)

    def test_overhead_is_small(self):
        guard.set_intervene(self.root, on=True)
        self.fails(3)
        t = time.perf_counter()
        pre(self.root, "s", "Bash", CMD, T0 + 10)
        self.assertLess(time.perf_counter() - t, 1.0)
        self.assertLess(self.ints()[0]["ms"], 1000)

    def test_status_and_dashboard_show_mode(self):
        self.fails(3)
        msgs = " ".join(m for _, m in guard.intervention_status(self.root))
        self.assertIn("advisory (default)", msgs)
        self.assertIn("intervene --on", msgs)
        guard.set_intervene(self.root, on=True)
        pre(self.root, "s", "Bash", CMD, T0 + 10)
        msgs = " ".join(m for _, m in guard.intervention_status(self.root))
        self.assertIn("ACTIVE", msgs)
        self.assertIn("1 denied", msgs)
        data = dashboard.collect(self.root)
        self.assertIn("Intervention: ACTIVE", "\n".join(dashboard.lines(data, T0, plain=True)))


if __name__ == "__main__":
    unittest.main()
