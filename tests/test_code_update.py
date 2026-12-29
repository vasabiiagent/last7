import os
import unittest

if os.name != "posix":
    raise unittest.SkipTest("LAST7 Code tests require POSIX terminal and subprocess support")

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
from unittest.mock import Mock, call, patch

from last7.code import Terminal
from last7.code.providers import providers
from last7.code.session import LocalState
from last7.code.terminal_input import editor
from last7.code.updater import Artifact, GitHubReleases, Installation, Release, UpdateError, Updater
from tests.helpers import TempDirCase


def wheel_fixture(version):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("last7/code/__init__.py", "")
        archive.writestr("last7/code/updater.py", "")
        archive.writestr(f"last7-{version}.dist-info/WHEEL", "Wheel-Version: 1.0\n")
    content = buffer.getvalue()
    return Artifact(version, hashlib.sha256(content).hexdigest()), content


class UpdateTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.old, old_bytes = wheel_fixture("0.8.6")
        self.new, new_bytes = wheel_fixture("0.8.7")
        self.contents = {self.old: old_bytes, self.new: new_bytes}
        self.environment = Mock(prefix=self.root, version=self.old.version)
        self.source = Mock()
        self.source.release.return_value = Release(self.old.version, self.old)
        self.source.download.side_effect = self.contents.__getitem__
        self.updater = Updater(self.environment, self.source)
        self.checkpoint = Mock()
        self.release = Release(self.new.version, self.new)

    def test_release_metadata_is_pinned_to_official_host_and_tag(self):
        release = {"draft": False, "prerelease": False, "tag_name": "v0.8.7",
                   "assets": [{"name": self.new.filename, "digest": f"sha256:{self.new.digest}",
                               "browser_download_url": "https://example.invalid/ignore"}]}
        client = GitHubReleases()
        with patch.object(client, "_read", return_value=json.dumps(release).encode()) as read:
            self.assertEqual(client.release(), self.release)
            self.assertEqual(client.release(self.new.version), self.release)
        self.assertIn("api.github.com/repos/vasabiiagent/last7/releases/latest", read.call_args_list[0].args[0])
        self.assertTrue(read.call_args.args[0].endswith("/releases/tags/v0.8.7"))
        self.assertTrue(self.new.url.startswith("https://github.com/vasabiiagent/last7/"))

    def test_validated_update_and_rollback_preserve_workspace_configuration(self):
        state = LocalState(self.root)
        state.write("selection", provider="claude")
        state.write("context", enabled=False)
        self.assertEqual(self.updater.update(self.release, self.checkpoint), self.new.version)
        self.assertEqual(self.source.verify_provenance.call_count, 2)
        self.assertEqual(self.environment.install.call_args.args[0].name, self.new.filename)
        self.environment.version = self.new.version
        self.assertEqual(self.updater.rollback_version(), self.old.version)
        with self.assertRaisesRegex(UpdateError, "target changed"):
            self.updater.rollback(self.checkpoint, expected_version="0.8.5")
        self.assertEqual(self.updater.rollback(self.checkpoint, expected_version=self.old.version),
                         self.old.version)
        self.assertEqual(self.environment.install.call_args.args[0].name, self.old.filename)
        self.assertEqual(self.checkpoint.call_count, 2)
        self.assertEqual(state.selection(), "claude")
        self.assertFalse(state.context_enabled())

    def test_checksum_and_provenance_are_required_before_checkpoint_and_install(self):
        self.source.download.side_effect = lambda artifact: b"tampered"
        with self.assertRaisesRegex(UpdateError, "SHA-256"):
            self.updater.update(self.release, self.checkpoint)
        self.source.verify_provenance.assert_not_called()
        self.source.download.side_effect = self.contents.__getitem__
        self.source.verify_provenance.side_effect = UpdateError("attestation missing")
        with self.assertRaisesRegex(UpdateError, "attestation"):
            self.updater.update(self.release, self.checkpoint)
        self.environment.install.assert_not_called()
        self.checkpoint.assert_not_called()

    def test_recovery_on_failed_health_check(self):
        def validate(version, cwd):
            if version == self.new.version:
                raise UpdateError("entry point unavailable")

        self.environment.validate.side_effect = validate
        with self.assertRaisesRegex(UpdateError, "Restored LAST7 0.8.6"):
            self.updater.update(self.release, self.checkpoint)
        names = [entry.args[0].name for entry in self.environment.install.call_args_list]
        self.assertEqual(names, [self.new.filename, self.old.filename])
        self.assertFalse(self.updater.journal.exists())

    def test_cached_wheel_tampering_blocks_rollback(self):
        self.updater.update(self.release, self.checkpoint)
        self.environment.version = self.new.version
        self.updater._wheel(self.old).write_bytes(b"tampered")
        self.environment.install.reset_mock()
        with self.assertRaisesRegex(UpdateError, "SHA-256"):
            self.updater.rollback(self.checkpoint)
        self.environment.install.assert_not_called()

    def test_uv_install_is_offline_and_targets_the_existing_environment(self):
        installation = Installation("pipx", self.root, self.root / "bin/python",
                                    self.old.version, backend="uv")
        wheel = self.root / self.new.filename
        with patch("last7.code.updater.find_executable", return_value="/mock/uv"), \
                patch("last7.code.updater._checked") as checked:
            installation.install(wheel)
        command = checked.call_args.args[0]
        self.assertIn("--offline", command)
        self.assertIn("--no-index", command)
        self.assertIn("--no-deps", command)
        self.assertEqual(command[command.index("--python") + 1], str(installation.python))
        self.assertEqual(command[-1], str(wheel))

    def test_source_checkout_refused(self):
        with self.assertRaisesRegex(UpdateError, "Source checkouts"):
            Installation.detect()

    def test_confirmation_and_restart_preserve_workspace_provider_and_thread(self):
        terminal = Terminal(self.root, providers(), "codex", stdin=io.StringIO(),
                            stdout=io.StringIO(), plain=True)
        terminal.interactive = True
        terminal.session.thread = "00000000-0000-0000-0000-000000000123"
        installation = Installation("pipx", self.root, Path(sys.executable), self.old.version)
        with patch("last7.code.updater.Installation.detect", return_value=installation), \
                patch("last7.code.updater.GitHubReleases.release", return_value=self.release), \
                patch("last7.code.updater.Updater.update", return_value=self.new.version) as update, \
                patch.object(terminal, "read_line", side_effect=["no", self.new.version]):
            self.assertTrue(terminal.command("/update"))
            update.assert_not_called()
            self.assertFalse(terminal.command("/update"))
            update.assert_called_once()
        args = terminal.restart_args()
        self.assertEqual(args[args.index("--provider") + 1], "codex")
        self.assertEqual(args[args.index("--path") + 1], str(self.root))
        self.assertEqual(args[args.index("--restore-thread") + 1], terminal.session.thread)

    def test_editor_completion_and_nonpersistent_history(self):
        readline = Mock(__doc__="GNU Readline")
        with patch.dict(sys.modules, {"readline": readline}), \
                patch("builtins.input", side_effect=["/status", "secret prompt"]):
            with editor(True, ("/status", "/start", "/model")) as read:
                complete = readline.set_completer.call_args.args[0]
                self.assertEqual(complete("/st", 0), "/status")
                self.assertEqual(complete("/st", 1), "/start")
                readline.get_current_history_length.return_value = 1
                read("> ", command_history=True)
                read("> ", command_history=True)
        self.assertEqual(readline.add_history.call_args_list, [call("/status")])
        readline.clear_history.assert_called_once()
