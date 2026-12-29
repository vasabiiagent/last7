import os
import unittest

if os.name != "posix":
    raise unittest.SkipTest("LAST7 Code tests require POSIX terminal and subprocess support")

import io
import json
import sys
from unittest.mock import Mock, patch

from benchmarks.code_context import run as benchmark
from last7 import checkpoint
from last7.code import Terminal
from last7.code.intelligence import Pipeline, classify, reviewed_handoff
from last7.code.providers import Claude, Codex, Event, ProviderError, decode_event, providers
from last7.code.session import Engine, LocalState
from tests.helpers import TempDirCase

THREAD = "00000000-0000-0000-0000-000000000123"


class IntelligenceTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.adapters = providers()
        for adapter in self.adapters.values():
            adapter.detect = Mock(return_value="/mock/provider")
        self.output = io.StringIO()

    def terminal(self, text="", choice="codex"):
        return Terminal(self.root, self.adapters, choice, plain=True,
                        stdin=io.StringIO(text), stdout=self.output)

    def test_classification_and_benchmark_retention(self):
        self.assertEqual(classify("Fix the error and add tests"), "debug")
        self.assertEqual(classify("Verify persisted state"), "verify")
        self.assertEqual(classify("Implement thread recovery"), "change")
        report = benchmark(3)
        self.assertLess(report["handoff_optimized"]["bytes"], report["handoff_baseline"]["bytes"])
        for key in ("diagnostics", "critical", "recovery"):
            self.assertEqual(report["handoff_optimized"][key], report["fixture_totals"][key])

    def test_automatic_checkpoint_recovery_preserves_only_allowlisted_metadata(self):
        cp = checkpoint.create(self.root, {"name": "a", "todo_total": None}, None,
                               goal="private objective",
                               notes=["Decision: internal decision",
                                      "Evidence (user reported): proprietary error"])
        pipeline = Pipeline(Engine(self.root), LocalState(self.root))
        prepared = pipeline.prepare("verify error handling", automatic=True)
        self.assertIn(cp.stem, prepared.text)
        self.assertEqual(prepared.kind, "debug")
        self.assertLessEqual(prepared.after, prepared.before)
        self.assertNotIn("private objective", prepared.text)
        self.assertNotIn("internal decision", prepared.text)
        self.assertNotIn("proprietary error", prepared.text)
        self.assertIn('"evidence":1', prepared.text)
        self.assertNotIn('"decision":1', prepared.text)
        self.assertIn('"decision":1', pipeline.prepare("implement it", automatic=True).text)
        self.assertEqual(pipeline.prepare("review").text, "")

    def test_review_excludes_secret_material_and_retains_diagnostic_and_paths(self):
        secret = "sk-ant-" + "x" * 25
        cp = {"id": "test", "created_at": "today", "goal": "Preserve retries",
              "notes": [f"Decision: token={secret}", "Evidence: test failed on late retry.",
                        "Evidence: test failed on late retry."],
              "next_actions": ["Check failed retry before merge"],
              "changed_files": {"staged": [".codex/auth.json", ".CLAUDE/.credentials.json",
                                           "app.py", ".env"], "modified": ["app.py"]}}
        text = reviewed_handoff(cp, None, [])
        self.assertNotIn(secret, text)
        self.assertNotIn(".env", text)
        self.assertNotIn("auth.json", text)
        self.assertNotIn(".credentials.json", text)
        self.assertEqual(text.count("app.py"), 1)
        self.assertEqual(text.count("test failed on late retry"), 1)
        self.assertIn("Check failed retry before merge", text)
        cp["notes"] = [str(n) + "x" * 510 for n in range(20)]
        with self.assertRaisesRegex(ProviderError, "exceeds the reviewed handoff limit"):
            reviewed_handoff(cp, None, [])

    def test_notes_and_switch_preserve_objective_decisions_progress_and_evidence(self):
        cli = self.terminal()
        for annotation in ("objective Make retry safe", "decision Keep UTC", "done Add guard",
                           "pending Replay old data", "evidence Unit suite passed",
                           "next Check retries"):
            cli.command("/note " + annotation)
        cli.command("/switch claude")
        cli.command("/resume workspace")
        for text in ("Make retry safe", "Keep UTC", "Add guard", "Replay old data",
                     "Unit suite passed", "Check retries"):
            self.assertIn(text, self.output.getvalue())

    def test_reviewed_handoff_requires_consent_and_is_single_use(self):
        cli = self.terminal()
        cli.interactive = True
        codex = self.adapters["codex"]

        def events(*args):
            yield Event("thread", THREAD)
            yield Event("completed", usage={"input_tokens": 15, "output_tokens": 2})

        codex.stream = Mock(side_effect=events)
        cli.command("/note objective Internal plan")
        with patch.object(cli, "read_line", side_effect=["no", "codex"]):
            cli.command("/handoff share")
            cli.run_prompt("review first")
            self.assertNotIn("Internal plan", codex.stream.call_args.args[2])
            cli.command("/handoff share")
            cli.run_prompt("review second")
            self.assertIn("Internal plan", codex.stream.call_args.args[2])
            cli.run_prompt("review third")
            self.assertEqual(codex.stream.call_args.args[2], "review third")
        cli.command("/usage")
        self.assertIn("Provider-reported turn tokens: input 15 · output 2", self.output.getvalue())
        metadata = cli.state.read("codex-progress")
        self.assertEqual(metadata["context_after"], 0)
        self.assertNotIn("review third", json.dumps(metadata))

    def test_claude_native_start_gets_safe_metadata_but_resume_and_context_off_do_not(self):
        cli = self.terminal(choice="claude")
        cli.interactive = True
        cli.command("/note objective Internal objective")
        claude = self.adapters["claude"]
        claude.start, claude.resume = Mock(return_value=0), Mock(return_value=0)
        cli.command("/start")
        sent = claude.start.call_args.kwargs["context"]
        self.assertNotIn("Internal objective", sent)
        cli.command("/resume")
        claude.resume.assert_called_once_with(self.root, None)
        cli.command("/context off")
        cli.command("/start")
        claude.start.assert_called_with(self.root, None)

    def test_startup_does_not_prepare_context_or_probe_authentication(self):
        with patch("last7.code.intelligence.Pipeline.prepare") as prepare, \
                patch("last7.code.session.git.run") as git_run, \
                patch.object(self.adapters["codex"], "status") as status:
            self.assertEqual(self.terminal("/exit\n").run(), 0)
            prepare.assert_not_called()
            git_run.assert_not_called()
            status.assert_not_called()

    def test_provider_safe_diagnostics_and_structured_usage(self):
        script = self.write("codex-fixture", f"""#!{sys.executable}
import sys
sys.stdin.read()
print("Error: failed to initialize in-process app-server client: Operation not permitted", file=sys.stderr)
print("secret provider diagnostic", file=sys.stderr)
sys.exit(1)
""")
        script.chmod(0o700)
        codex = Codex()
        with patch.object(codex, "detect", return_value=str(script)), \
                patch.object(codex, "status", return_value="account signed in"), \
                patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ProviderError, "operation not permitted") as result:
                list(codex.stream(self.root, None, "small prompt", None))
        self.assertNotIn("secret provider diagnostic", str(result.exception))
        event = decode_event('{"type":"turn.completed","usage":{"input_tokens":18,'
                             '"output_tokens":2,"cached_input_tokens":false,"key":"secret"}}')
        self.assertEqual(event.usage, {"input_tokens": 18, "output_tokens": 2})
        claude = Claude()
        with patch.object(claude, "_check_account"), patch.object(claude, "_native") as native:
            claude.start(self.root, "sonnet", context="allowlisted metadata")
        native.assert_called_once_with(self.root, ("--model", "sonnet", "--append-system-prompt",
                                                  "allowlisted metadata"))
