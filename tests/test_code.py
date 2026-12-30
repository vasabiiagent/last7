import os
import unittest

if os.name != "posix":
    raise unittest.SkipTest("LAST7 Code tests require POSIX terminal and subprocess support")

import contextlib
import io
import json
import shutil
import subprocess
import sys
from unittest.mock import Mock, patch

from last7 import checkpoint, cli
from last7.code import Terminal, main
from last7.code.providers import Claude, Codex, Event, ProviderError, decode_event, providers
from last7.code.session import Engine, LocalState, workspace
from tests.helpers import TempDirCase


THREAD = "00000000-0000-0000-0000-000000000123"


class TerminalTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.adapters = providers()
        for adapter in self.adapters.values():
            adapter.detect = Mock(return_value=None)
            adapter.status = Mock(return_value="signed out")
        self.output = io.StringIO()

    def terminal(self, commands="", **kwargs):
        return Terminal(self.root, self.adapters, stdin=io.StringIO(commands),
                        stdout=self.output, plain=True, **kwargs)

    def test_cli_dispatch_and_version(self):
        with patch("last7.code.main", return_value=7) as entry:
            self.assertEqual(cli.main(["code", "--plain"]), 7)
            entry.assert_called_once_with(["--plain"])
        with contextlib.redirect_stdout(self.output), self.assertRaises(SystemExit) as result:
            cli.main(["--version"])
        self.assertEqual(result.exception.code, 0)
        self.assertIn("LAST7 v", self.output.getvalue())

    def test_workspace_nested_git_worktree(self):
        self.write(".git", "gitdir: fake\n")
        nested = self.root / "some" / "directory"
        nested.mkdir(parents=True)
        self.assertEqual(workspace(nested), self.root)

    def test_startup_discovers_available_provider_without_auth_probe(self):
        self.adapters["claude"].detect.return_value = "/bin/claude"
        self.assertEqual(self.terminal("/help\n/exit\n").run(), 0)
        self.assertIn("Anthropic Claude Code [selected] · auth unchecked", self.output.getvalue())
        self.assertIn("/connect codex or /connect claude", self.output.getvalue())
        self.assertNotIn("\x1b", self.output.getvalue())
        self.assertFalse((self.root / ".last7").exists())
        for adapter in self.adapters.values():
            adapter.status.assert_not_called()

    def test_missing_provider_and_explicit_selection(self):
        self.assertEqual(self.terminal("/switch claude\n/status\n/exit\n").run(), 0)
        self.assertIn("missing from PATH", self.output.getvalue())
        self.assertEqual(self.terminal().session.provider, "claude")
        self.assertEqual(self.terminal(choice="codex").session.provider, "codex")
        self.assertEqual(LocalState(self.root).selection(), "claude")

    def test_plain_eof_and_noninteractive_native_actions(self):
        self.assertEqual(self.terminal("/connect\n/start\n/resume native\n").run(), 0)
        self.assertEqual(self.output.getvalue().count("require an interactive terminal"), 3)
        with patch("sys.stdin", io.StringIO()), contextlib.redirect_stdout(self.output):
            self.assertEqual(main(["--path", str(self.root), "--plain"]), 0)

    def test_session_model_and_restart_recovery(self):
        codex = self.adapters["codex"]
        def iter_events(*args):
            yield Event("thread", THREAD)
            yield Event("message", "result\x1b")

        codex.stream = Mock(side_effect=iter_events)
        self.terminal("/model gpt-example\nprivate prompt\n/exit\n").run()
        restarted = self.terminal("/resume\nfollow-up\n/exit\n")
        restarted.run()
        codex.stream.assert_called_with(self.root, "gpt-example", "follow-up", THREAD)
        self.assertIn("result\n", self.output.getvalue())
        self.assertNotIn("\x1b", self.output.getvalue())
        directory = self.root / ".last7" / "runtime" / "code"
        self.assertFalse(any("private prompt" in f.read_text() for f in directory.glob("*.json")))

    def test_engine_checkpoint_handoff_and_reversible_context(self):
        cp = checkpoint.create(self.root, {"name": "example", "todo_total": None}, None,
                               notes=["local notes only"], goal="local goal only")
        engine = Engine(self.root)
        self.assertIn("local notes only", engine.handoff("claude"))
        codex = self.adapters["codex"]
        codex.stream = Mock(side_effect=lambda *args: (event for event in [Event("message", "ok")]))
        terminal = self.terminal("explain this\n/exit\n")
        terminal.run()
        submitted = codex.stream.call_args.args[2]
        self.assertIn(cp.stem, submitted)
        self.assertNotIn("local notes", submitted)
        self.assertNotIn("local goal", submitted)
        self.terminal("/context off\nexplain again\n/exit\n").run()
        self.assertEqual(codex.stream.call_args.args[2], "explain again")
        self.assertIn("LAST7 workspace metadata prepared", self.output.getvalue())

    def test_multiline_input_and_diagnostics(self):
        codex = self.adapters["codex"]
        codex.detect.return_value = "/bin/mock"
        codex.stream = Mock(side_effect=lambda *args: (event for event in [Event("message", "ok")]))
        terminal = self.terminal("/context off\n/multiline\nfirst\n  second\n.\n/status\n/exit\n")
        terminal.run()
        codex.stream.assert_called_once_with(self.root, None, "first\n  second", None)
        self.assertIn("Turn complete.", self.output.getvalue())
        self.assertIn("Last session: structured · completed", self.output.getvalue())
        self.assertIn("Native Codex uses manual handoff", self.output.getvalue())

    def test_native_records_local_progress_and_preserves_cross_provider_handoff(self):
        from datetime import datetime, timezone

        checkpoint.create(self.root, {"name": "example", "todo_total": None}, None,
                          goal="existing objective", notes=["local notes"],
                          now=datetime(2026, 1, 1, tzinfo=timezone.utc))
        claude = self.adapters["claude"]
        claude.start = Mock(return_value=0)
        terminal = self.terminal(choice="claude")
        terminal.interactive = True
        terminal.native("start")
        self.assertEqual(claude.start.call_args.args, (self.root, None))
        self.assertNotIn("existing objective", claude.start.call_args.kwargs["context"])
        self.assertEqual(terminal.state.read("claude-progress")["outcome"], "returned")
        terminal.select("codex")
        terminal.command("/handoff")
        self.assertIn("existing objective", self.output.getvalue())
        self.assertIn("Anthropic Claude Code terminal returned", self.output.getvalue())
        self.assertNotIn("existing objective", terminal.engine.context())

    def test_live_git_context_omits_branch_and_paths(self):
        with patch("last7.code.session.git.run", return_value="9c21de0\n"):
            metadata = Engine(self.root).context()
        self.assertIn('"current_commit":"9c21de0"', metadata)
        self.assertNotIn(str(self.root), metadata)

    def test_terminal_ctrl_c_releases_stream(self):
        released = []

        def interrupt(*args):
            try:
                yield Event("thread", THREAD)
                raise KeyboardInterrupt
            finally:
                released.append(True)

        self.adapters["codex"].stream = interrupt
        self.terminal("work\n/status\n/exit\n").run()
        self.assertEqual(released, [True])
        self.assertIn("Cancelled.", self.output.getvalue())
        self.assertEqual(LocalState(self.root).recover("codex"), THREAD)


class ProviderTests(TempDirCase):
    def test_discovery_uses_path(self):
        with patch.dict(os.environ, {"PATH": ".::tools:/bin"}, clear=True), \
                patch.object(shutil, "which", side_effect=[None, "/bin/claude"]) as which:
            self.assertIsNone(Codex().detect())
            self.assertEqual(Claude().detect(), "/bin/claude")
            which.assert_called_with("claude", path="/bin")
            self.assertEqual(Claude()._environment()["PATH"], "/bin")

    def test_environment_credentials_are_neither_read_into_output_nor_used(self):
        for adapter, key in [(Codex(), "OPENAI_API_KEY"), (Claude(), "ANTHROPIC_AUTH_TOKEN")]:
            with self.subTest(key=key), patch.dict(os.environ, {key: "secret-value"}, clear=True), \
                    patch.object(adapter, "detect", return_value="/mock/provider"), \
                    patch("subprocess.Popen") as popen:
                with self.assertRaisesRegex(ProviderError, "alternate authentication") as result:
                    adapter.connect(self.root)
                self.assertNotIn("secret-value", str(result.exception))
                popen.assert_not_called()

    def test_codex_recognizes_only_chatgpt_auth(self):
        codex = Codex()
        with patch.object(codex, "_probe", return_value=subprocess.CompletedProcess(
                [], 0, "", "Logged in using ChatGPT\n")):
            self.assertEqual(codex.status(self.root), "account signed in")
        with patch.object(codex, "_probe", return_value=subprocess.CompletedProcess(
                [], 0, "", "Logged in using an API key\n")), patch.object(codex, "_native") as native:
            with self.assertRaises(ProviderError):
                codex.start(self.root, None)
            native.assert_not_called()

    def test_claude_subscription_status_and_native_only(self):
        claude = Claude()
        report = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                  "subscriptionType": "pro", "email": "kept-out-of-terminal@example.invalid"}
        with patch.object(claude, "_probe") as probe, patch.object(claude, "_native") as native:
            probe.return_value = subprocess.CompletedProcess([], 0, json.dumps(report), "")
            self.assertEqual(claude.status(self.root), "account signed in")
            claude.connect(self.root)
            native.assert_called_with(self.root, ("auth", "login", "--claudeai"))
            claude.start(self.root, "sonnet")
            native.assert_called_with(self.root, ("--model", "sonnet"))
            claude.resume(self.root, "sonnet")
            native.assert_called_with(self.root, ("--resume", "--model", "sonnet"))
            with self.assertRaises(ProviderError):
                claude.stream(self.root, None, "never routed", None)
            report["loginExpiresAt"] = "2001-01-01T00:00:00Z"
            probe.return_value.stdout = json.dumps(report)
            self.assertEqual(claude.status(self.root), "account sign-in expired")
            report["subscriptionType"] = None
            probe.return_value.stdout = json.dumps(report)
            with self.assertRaises(ProviderError):
                claude.start(self.root, None)

    def test_sanitized_codex_schema(self):
        self.assertEqual(decode_event(json.dumps({"type": "thread.started", "thread_id": THREAD})),
                         Event("thread", THREAD))
        self.assertIsNone(decode_event('{"type":"thread.started","thread_id":"--last"}'))
        self.assertIsNone(decode_event('{"type":"item.completed","item":{"type":"command_execution"}}'))
        self.assertEqual(decode_event('{"type":"error","message":"private"}'), Event("failed"))
        self.assertIsNone(decode_event("not-json"))

    def test_codex_structured_subprocess_and_cancellation(self):
        script = self.write("codex-stub", f"""#!{sys.executable}
import json
import sys
import time
args = sys.argv[1:]
assert 'forced_login_method="chatgpt"' in args
assert args[args.index('--sandbox') + 1] == 'read-only'
assert args[args.index('resume') + 1] == {THREAD!r}
assert args[-1] == '-' and 'prompt over stdin' not in args
data = sys.stdin.read()
print(json.dumps({{"type": "thread.started", "thread_id": {THREAD!r}}}), flush=True)
if data == "cancel":
    time.sleep(30)
print(json.dumps({{"type": "item.completed", "item": {{"type": "agent_message", "text": data}}}}))
print(json.dumps({{"type": "turn.completed"}}))
""")
        script.chmod(0o700)
        codex = Codex()
        with patch.object(codex, "detect", return_value=str(script)), \
                patch.object(codex, "status", return_value="account signed in"), \
                patch.dict(os.environ, {}, clear=True), \
                patch.object(codex, "cancel", wraps=codex.cancel) as cancel:
            events = list(codex.stream(self.root, "example", "prompt over stdin", THREAD))
            self.assertEqual(events, [Event("thread", THREAD), Event("message", "prompt over stdin"),
                                      Event("completed"), Event("prompt_dispatched")])
            with contextlib.closing(codex.stream(self.root, None, "cancel", THREAD)) as active:
                self.assertEqual(next(active), Event("thread", THREAD))
            cancel.assert_called_once()
            self.assertIsNotNone(cancel.call_args.args[0].poll())


if __name__ == "__main__":
    unittest.main()
