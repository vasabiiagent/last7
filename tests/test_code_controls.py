import io
import json
from unittest.mock import Mock, patch

from last7.code import Terminal
from last7.code.providers import Event, ProviderError, providers
from last7.code.session import LocalState
from tests.helpers import TempDirCase

THREAD = "00000000-0000-0000-0000-000000000123"


class ControlTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.adapters = providers()
        for adapter in self.adapters.values():
            adapter.detect = Mock(return_value="/fixture/cli")
            adapter.status = Mock(return_value="signed out")
            adapter.connect = Mock()
            adapter.start = Mock()
        self.output = io.StringIO()
        self.cli = self.terminal()

    def terminal(self):
        return Terminal(self.root, self.adapters, stdin=io.StringIO(), stdout=self.output, plain=True)

    def test_explicit_provider_models_and_default_are_independent(self):
        self.cli.command("/model codex-fixture")
        self.cli.command("/switch claude")
        self.cli.command("/model claude-fixture")
        self.cli.command("/switch codex")
        self.assertEqual(self.cli.session.model, "codex-fixture")
        self.assertIn("availability and plan access are unverified", self.output.getvalue())
        self.cli.command("/model default")
        state = LocalState(self.root)
        self.assertIsNone(state.session("codex").model)
        self.assertEqual(state.session("claude").model, "claude-fixture")
        for provider in self.adapters.values():
            provider.status.assert_not_called()
            provider.connect.assert_not_called()

    def test_invalid_or_secret_model_blocks_run_until_explicit_reset(self):
        self.cli.state.write("codex-model", model=["not", "an", "id"])
        self.cli = self.terminal()
        codex = self.adapters["codex"]
        codex.stream = Mock(return_value=iter(()))
        with self.assertRaisesRegex(ProviderError, "preference is invalid"):
            self.cli.run_prompt("Verify fixture")
        codex.stream.assert_not_called()
        secret = "sk-" + "x" * 24
        with self.assertRaisesRegex(ProviderError, "provider model identifier"):
            self.cli.command("/model " + secret)
        self.assertNotIn(secret, self.output.getvalue())
        self.cli.command("/model default")
        self.assertFalse(self.cli.session.invalid_model)
        self.assertIsNone(self.cli.session.model)

    def test_binding_of_memory_and_observation_never_replaces_anything(self):
        self.cli.command("/note objective Verify retry")
        self.cli.command("/memory on")
        self.cli.command("/observe on")
        codex = self.adapters["codex"]

        def events(*args, timing=None):
            yield Event("thread", THREAD)
            yield Event("completed")
            yield Event("prompt_dispatched")

        codex.stream = Mock(side_effect=events)
        with patch.dict("os.environ", {}, clear=True):
            self.cli.run_prompt("Verify retry")
            self.assertIn("Verify retry", codex.stream.call_args.args[2].split("\n\n")[1])
            self.assertIsNotNone(codex.stream.call_args.kwargs["timing"])
            self.cli.run_prompt("Verify resumed")
            self.assertEqual(codex.stream.call_args.args[2], "Verify resumed")
            self.cli.command("/capabilities")
            self.assertIn("skipped on this resumed thread", self.output.getvalue())
            self.assertIn("Gateway replacement is disabled", self.output.getvalue())
        self.cli.command("/context off")
        self.cli.command("/new")
        with patch.dict("os.environ", {"LAST7_CODE_TIMING": "0"}):
            self.cli.run_prompt("Verify disabled")
            self.assertEqual(codex.stream.call_args.args[2], "Verify disabled")
            self.assertNotIn("timing", codex.stream.call_args.kwargs)
        self.assertNotIn("performance", self.cli.state.read("codex-progress"))
        self.cli.command("/switch claude")
        self.cli.command("/capabilities")
        self.assertIn("unsupported on this provider", self.output.getvalue())

    def test_provider_failure_never_falls_back_to_another_model_or_provider(self):
        self.cli.command("/model explicit-fixture")
        codex = self.adapters["codex"]
        claude = self.adapters["claude"]
        claude.stream = Mock()

        def failed(*args):
            raise ProviderError("provider refused model request")
            yield

        codex.stream = Mock(side_effect=failed)
        with self.assertRaises(ProviderError):
            self.cli.run_prompt("Verify fixture")
        self.assertEqual(codex.stream.call_count, 1)
        self.assertEqual(codex.stream.call_args.args[1], "explicit-fixture")
        self.assertEqual(self.cli.session.model, "explicit-fixture")
        self.assertEqual(self.cli.session.provider, "codex")
        self.cli.command("/model")
        self.assertIn("Cause and availability unverified", self.output.getvalue())
        claude.stream.assert_not_called()
        self.assertNotIn("credential", json.dumps(self.cli.state.read("codex-progress")))
