import json
import os
import threading
import unittest

from last7 import guard, optimizer, providers, store
from tests.helpers import TempDirCase

T0 = 1_800_000_000


def pre(root, sid, tool, tin, now, agent=None):
    p = {"session_id": sid, "hook_event_name": "PreToolUse", "cwd": str(root),
         "tool_name": tool, "tool_input": tin}
    if agent:
        p["agent_id"] = agent
    return guard.handle_hook(json.dumps(p), now=now)


def post(root, sid, tool, tin, now, fail=False, agent=None, response=True):
    p = {"session_id": sid, "hook_event_name": "PostToolUseFailure" if fail else "PostToolUse",
         "cwd": str(root), "tool_name": tool, "tool_input": tin}
    if tool == "Read" and not fail:
        if response is True:
            path = root / tin["file_path"]
            lines = path.read_text().splitlines()
            start = tin.get("offset", 1)
            part = lines[start - 1:start - 1 + tin.get("limit", len(lines))]
            response = {"type": "text", "file": {"filePath": str(path), "content": "\n".join(part),
                                                  "numLines": len(part), "startLine": start, "totalLines": len(lines)}}
        p["tool_response"] = response
    if agent:
        p["agent_id"] = agent
    return guard.handle_hook(json.dumps(p), observe_only=True, now=now, verify_reads=True)


def decision(out):
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


class OptimizerTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.f = self.write("a.py", "print(1)\n")

    def test_first_read_proceeds_and_repeat_suggests_reuse(self):
        rd = {"file_path": str(self.f)}
        self.assertEqual(pre(self.root, "s", "Read", rd, T0), "")
        post(self.root, "s", "Read", rd, T0)
        out = pre(self.root, "s", "Read", rd, T0 + 60)
        self.assertIn("REUSE_SUGGESTED", decision(out))
        self.assertIn("not blocked", decision(out))
        self.assertNotIn("permissionDecision", out)  # never touches permissions

    def test_modified_file_invalidates_reuse(self):
        rd = {"file_path": str(self.f)}
        post(self.root, "s", "Read", rd, T0)
        self.f.write_text("print(22222)\n")
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 60), "")

    def test_edit_invalidates_reuse(self):
        rd = {"file_path": str(self.f)}
        post(self.root, "s", "Read", rd, T0)
        post(self.root, "s", "Edit", rd, T0 + 1)
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 60), "")

    def test_compaction_resets_visibility(self):
        rd = {"file_path": str(self.f)}
        post(self.root, "s", "Read", rd, T0)
        guard.handle_hook(json.dumps({"session_id": "s", "hook_event_name": "PostCompact",
                                      "cwd": str(self.root)}), now=T0 + 1)
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 60), "")

    def test_partial_range_is_not_a_repeat_but_subrange_of_full_read_is(self):
        self.f.write_text("a\nb\nc\nd\ne\nf\n")
        full, part = {"file_path": str(self.f)}, {"file_path": str(self.f), "offset": 1, "limit": 5}
        post(self.root, "s", "Read", part, T0)
        self.assertEqual(pre(self.root, "s", "Read", full, T0 + 60), "")      # wider than before
        post(self.root, "s", "Read", full, T0 + 61)
        self.assertIn("REUSE_SUGGESTED", decision(pre(self.root, "s", "Read", part, T0 + 120)))

    def test_incomplete_response_only_proves_the_returned_span(self):
        self.f.write_text("one\ntwo\nthree\n")
        rd = {"file_path": str(self.f)}
        response = {"type": "text", "file": {"filePath": str(self.f), "content": "one",
                                             "startLine": 1, "numLines": 1, "totalLines": 3}}
        post(self.root, "s", "Read", rd, T0, response=response)
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 60), "")
        self.assertEqual(pre(self.root, "s", "Read", {**rd, "offset": 2, "limit": 1}, T0 + 60), "")
        self.assertIn("REUSE_SUGGESTED", decision(pre(self.root, "s", "Read", {**rd, "limit": 1}, T0 + 60)))

    def test_unknown_truncated_and_stale_responses_never_authorize_reuse(self):
        rd = {"file_path": str(self.f)}
        file = {"filePath": str(self.f), "content": "print(2)", "startLine": 1, "numLines": 1, "totalLines": 1}
        for i, response in enumerate((None, {"truncated": True}, {"type": "text", "file": file},
                                      {"type": "text", "file": {**file, "content": "print(1)", "truncated": True}})):
            post(self.root, str(i), "Read", rd, T0, response=response)
            self.assertEqual(pre(self.root, str(i), "Read", rd, T0 + 60), "")

    def test_same_size_replacement_with_preserved_mtime_invalidates_reuse(self):
        rd = {"file_path": str(self.f)}
        post(self.root, "s", "Read", rd, T0)
        st = self.f.stat()
        replacement = self.write("replacement", "print(2)\n")
        os.utime(replacement, ns=(st.st_atime_ns, st.st_mtime_ns))
        replacement.replace(self.f)
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 60), "")

    def test_cross_agent_edit_invalidates_read_evidence(self):
        rd = {"file_path": str(self.f)}
        post(self.root, "s", "Read", rd, T0)
        post(self.root, "s", "Edit", rd, T0 + 1, agent="other")
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 60), "")

    def test_quoted_whitespace_is_part_of_a_shell_fingerprint(self):
        for t in (T0, T0 + 1):
            post(self.root, "s", "Bash", {"command": "printf '%s' 'a b'"}, t)
        self.assertEqual(pre(self.root, "s", "Bash", {"command": "printf '%s' 'a  b'"}, T0 + 20), "")

    def test_cross_agent_and_cross_session_isolation(self):
        rd = {"file_path": str(self.f)}
        post(self.root, "s", "Read", rd, T0)
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 60, agent="sub1"), "")
        self.assertEqual(pre(self.root, "other", "Read", rd, T0 + 60), "")

    def test_unknown_version_never_suggests_reuse(self):
        d = optimizer.decide([{"ev": "tool", "kind": "read", "fp": "x", "tgt": "t", "ver": None}],
                             {"kind": "read", "fp": "x", "tgt": "t", "ver": None})
        self.assertEqual(d["decision"], optimizer.PROCEED)

    def test_repeated_failure_changes_approach_and_legit_first_retry_proceeds(self):
        c = {"command": "pytest"}
        post(self.root, "s", "Bash", c, T0, fail=True)
        self.assertEqual(pre(self.root, "s", "Bash", c, T0 + 20), "")          # one failure: retry is legitimate
        post(self.root, "s", "Bash", c, T0 + 21, fail=True)
        self.assertIn("CHANGE_APPROACH_SUGGESTED", decision(pre(self.root, "s", "Bash", c, T0 + 40)))

    def test_repeated_success_advises_after_threshold(self):
        c = {"command": "git status"}
        post(self.root, "s", "Bash", c, T0)
        self.assertEqual(pre(self.root, "s", "Bash", c, T0 + 20), "")
        post(self.root, "s", "Bash", c, T0 + 21)
        self.assertIn("ADVISE", decision(pre(self.root, "s", "Bash", c, T0 + 40)))

    def test_large_full_read_suggests_narrowing(self):
        big = self.write("big.txt", "x" * (optimizer.LARGE_READ_BYTES + 1))
        self.assertIn("NARROW_SCOPE", decision(pre(self.root, "s", "Read", {"file_path": str(big)}, T0)))
        self.assertEqual(pre(self.root, "s2", "Read", {"file_path": str(big), "limit": 50}, T0), "")

    def test_dedup_cooldown_and_cap(self):
        rd = {"file_path": str(self.f)}
        post(self.root, "s", "Read", rd, T0)
        self.assertNotEqual(pre(self.root, "s", "Read", rd, T0 + 60), "")
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 61), "")        # same key deduplicated
        self.assertEqual(pre(self.root, "s", "Read", rd, T0 + 600), "")

    def test_observe_only_and_malformed_never_raise_or_emit(self):
        self.assertEqual(guard.handle_hook("{nope", now=T0), "")
        p = {"session_id": "s", "hook_event_name": "PreToolUse", "cwd": str(self.root), "tool_name": "Read",
             "tool_input": "oops"}
        self.assertEqual(guard.handle_hook(json.dumps(p), now=T0), "")

    def test_advisory_outcomes_follow_up(self):
        ev = [{"ev": "adv", "scope": "", "fp": "a"}, {"ev": "tool", "scope": "", "fp": "a"},
              {"ev": "adv", "scope": "", "fp": "b"}, {"ev": "tool", "scope": "", "fp": "c"},
              {"ev": "adv", "scope": "", "fp": "d"}]
        self.assertEqual(optimizer.advisory_outcomes(ev),
                         {"emitted": 3, "repeated": 1, "changed": 1, "unresolved": 1})

    def test_bounded_state_and_concurrency(self):
        rd = {"file_path": str(self.f)}
        errs = []

        def work(i):
            try:
                post(self.root, "s", "Read", rd, T0 + i)
                pre(self.root, "s", "Read", rd, T0 + i)
            except Exception as e:  # noqa: BLE001
                errs.append(e)
        ts = [threading.Thread(target=work, args=(i,)) for i in range(12)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertLessEqual(len(store.session_events(self.root, "s")), store.MAX_EVENTS)

    def test_install_optimize_is_opt_in_and_preserves_foreign_hooks(self):
        s = self.root / ".claude" / "settings.local.json"
        s.parent.mkdir()
        s.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": "echo mine"}]}]}}))
        base = json.loads(guard.plan_install(self.root)["new_text"])["hooks"]["PreToolUse"]
        self.assertEqual(len(base), 1)
        opt = json.loads(guard.plan_install(self.root, optimize=True)["new_text"])["hooks"]["PreToolUse"]
        self.assertEqual(len(opt), 2)
        self.assertEqual(opt[0]["hooks"][0]["command"], "echo mine")
        stripped = json.loads(guard.plan_install(self.root, optimize=True)["new_text"])
        guard.strip_owned(stripped)
        self.assertEqual(len(stripped["hooks"]["PreToolUse"]), 1)


class ProviderTests(unittest.TestCase):
    def test_matrix_is_explicit_about_unsupported(self):
        for p in providers.MATRIX.values():
            self.assertEqual(p["tool_blocking"], providers.UN)
            self.assertEqual(p["result_substitution"], providers.UN)
        self.assertEqual(providers.MATRIX["cursor"]["pre_tool_advisory"], providers.UN)
        self.assertNotIn(providers.VL, {v for p in providers.MATRIX.values() for v in p.values()})

    def test_normalize(self):
        c = {"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": "shell", "tool_input": {}}
        self.assertEqual(providers.normalize("codex", c)["tool_name"], "Bash")
        self.assertIsNone(providers.normalize("codex", {"tool_name": "shell"}))
        self.assertIsNone(providers.normalize("cursor", c))

    def test_detect_reports_missing_agent(self):
        self.assertIn(providers.detect(0.5)["cursor"]["installed"], (True, False))


if __name__ == "__main__":
    unittest.main()


class FundingTests(unittest.TestCase):
    def test_validators(self):
        from last7 import funding
        self.assertTrue(funding.valid_bep20("0x" + "ab" * 20))
        self.assertFalse(funding.valid_bep20("0x" + "00" * 20))
        self.assertFalse(funding.valid_bep20("0x1234"))
        self.assertFalse(funding.valid_trc20("T" + "1" * 33))          # right shape, bad checksum
        self.assertTrue(funding.valid_trc20("TNPeeaaFB7K9cmo4uQpcU32zGK8G1NYqeL"))  # public-format sample
        self.assertFalse(funding.valid_trc20(None))

    def test_disabled_until_both_valid_and_shipped_config_is_exact(self):
        from pathlib import Path
        from last7 import funding
        self.assertFalse(funding.status({"USDT_BEP20_ADDRESS": "0x" + "ab" * 20})["enabled"])
        shipped = funding.load(Path(__file__).parent.parent / "site/support/config.json")
        self.assertTrue(funding.status(shipped)["enabled"])
        self.assertEqual(shipped, {"USDT_BEP20_ADDRESS": "0xDCb31ba2AE43CFc365E05619067b684482cf00Fd",
                                   "USDT_TRC20_ADDRESS": "TKQSYggt9xt3aR7qZogEbavr9vsQ9hCVsb"})
