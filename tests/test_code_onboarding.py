import io
import subprocess
from unittest.mock import Mock, patch

from last7.code import Terminal
from last7.code.providers import AUTH_UNAVAILABLE, UNSUPPORTED_AUTH, Claude, Codex, ProviderError, providers
from last7.code.session import LocalState
from tests.helpers import TempDirCase


class Interactive(io.StringIO):
    def isatty(self):
        return True


class OnboardingTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.adapters = providers()
        for adapter in self.adapters.values():
            adapter.detect = Mock(return_value="/fixture/provider")
            adapter.version = Mock(return_value="2.1.353")
            adapter.status = Mock(return_value="signed out")
            adapter.connect = Mock()
            adapter.stream = Mock()
            adapter.start = Mock()

    def terminal(self, commands="/exit\n", **kwargs):
        self.output = Interactive()
        return Terminal(self.root, self.adapters, stdin=Interactive(commands), stdout=self.output,
                        plain=True, **kwargs)

    def test_interactive_first_launch_versions_and_returning_fast_path(self):
        self.adapters["claude"].status.return_value = "account sign-in expired"
        state = LocalState(self.root)
        self.assertTrue(self.terminal().first_run)
        self.assertEqual(self.terminal().run(), 0)
        first = self.output.getvalue()
        self.assertIn("first setup in this workspace", first)
        self.assertIn(str(self.root), first)
        self.assertIn("Claude Code 2.1.353: account sign-in expired", first)
        self.assertIn("/switch", first)
        self.assertEqual(state.selection(), "codex")
        for provider in self.adapters.values():
            provider.version.assert_called_once()
            provider.status.assert_called_once()
            provider.start.assert_not_called()
            provider.stream.assert_not_called()
            provider.connect.assert_not_called()
        self.assertFalse(self.terminal().first_run)
        self.assertEqual(self.terminal().run(), 0)
        self.assertNotIn("first setup", self.output.getvalue())
        for provider in self.adapters.values():
            provider.version.assert_called_once()
            provider.status.assert_called_once()

    def test_existing_preferences_and_missing_provider_do_not_overwrite_selection(self):
        state = LocalState(self.root)
        state.write("claude-model", model="sonnet")
        configured = self.terminal(choice="claude")
        self.assertFalse(configured.first_run)
        self.assertEqual(configured.session.model, "sonnet")
        self.adapters["codex"].detect.return_value = None
        self.adapters["claude"].detect.return_value = None
        missing = self.terminal()
        missing.command("/connect codex")
        self.assertIn("Install the official OpenAI Codex CLI", self.output.getvalue())
        self.adapters["codex"].connect.assert_not_called()
        self.assertEqual(state.selection(), "codex")
        self.assertEqual(state.session("claude").model, "sonnet")

    def test_cancelled_and_failed_signin_recover_without_leaking_error_details(self):
        codex = self.adapters["codex"]
        codex.connect.side_effect = [KeyboardInterrupt, ProviderError("credential fixture-secret"), 1, 0]
        self.assertEqual(self.terminal("/connect\n/connect\n/connect\n/connect\n/exit\n").run(), 0)
        output = self.output.getvalue()
        self.assertIn("Sign-in cancelled", output)
        self.assertIn("Official sign-in could not start", output)
        self.assertIn("Sign-in command exited with status 1", output)
        self.assertNotIn("fixture-secret", output)
        self.assertEqual(codex.connect.call_count, 4)

    def test_unsupported_version_and_unrecognized_auth_are_safe(self):
        for adapter, command in ((Codex(), "login"), (Claude(), "auth")):
            with patch.object(adapter, "_probe", return_value=subprocess.CompletedProcess(
                [], 2, "", f"error: unrecognized subcommand '{command}' followed by fixture-secret"
            )):
                self.assertEqual(adapter.status(self.root), UNSUPPORTED_AUTH)
        self.adapters["codex"].status.return_value = UNSUPPORTED_AUTH
        self.adapters["claude"].status.side_effect = ProviderError("credential fixture-secret")
        self.adapters["claude"].version.return_value = "fixture-secret"
        term = self.terminal()
        term.command("/connect")
        term.command("/doctor")
        term.command("/status")
        output = self.output.getvalue()
        self.assertIn(UNSUPPORTED_AUTH, output)
        self.assertIn(AUTH_UNAVAILABLE, output)
        self.assertIn("unknown version", output)
        self.assertIn("Gateway replacement is disabled", output)
        self.assertIn("live validation remains pending", output)
        self.assertNotIn("fixture-secret", output)
        self.adapters["codex"].connect.assert_not_called()
