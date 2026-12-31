import io
import json
from datetime import datetime, timezone
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from last7 import checkpoint
from last7.code import Terminal
from last7.code.intelligence import coalesce_record_text
from last7.code.providers import Event, providers
from last7.code.session import Engine
from tests.helpers import TempDirCase

THREAD = "00000000-0000-0000-0000-000000000123"


class ContinuityControlsTests(TempDirCase):
    def setUp(self):
        super().setUp()
        self.output = io.StringIO()
        self.adapters = providers()
        for provider in self.adapters.values():
            provider.detect = Mock(return_value="/fixture/provider")
            provider.start = Mock()
            provider.resume = Mock()
            provider.connect = Mock()
        self.cli = Terminal(self.root, self.adapters, stdin=io.StringIO(), stdout=self.output, plain=True)

    def save(self, day, goal, notes=()):
        return checkpoint.create(self.root, {"name": "fixture", "todo_total": None}, None,
                                 goal=goal, notes=list(notes),
                                 now=datetime(2026, 1, day, tzinfo=timezone.utc))

    def test_select_checkpoint_without_starting_or_replacing_native_session(self):
        old = self.save(1, "Previous objective", ["Constraint: Keep the old journal.",
                                                 f"Decision: native thread {THREAD}"])
        self.save(2, "Current objective")
        self.cli.session.thread = THREAD
        self.cli.command("/checkpoint list")
        self.cli.command(f"/checkpoint show {old.stem}")
        self.cli.command(f"/resume workspace {old.stem}")
        output = self.output.getvalue()
        self.assertIn("Current project freshness is unknown", output)
        self.assertIn("Keep the old journal", output)
        self.assertNotIn(THREAD, output)
        self.assertEqual(self.cli.checkpoint_selection, old.stem)
        self.assertEqual(self.cli.session.thread, THREAD)
        self.cli.command("/resume workspace latest")
        self.assertIsNone(self.cli.checkpoint_selection)
        for provider in self.adapters.values():
            provider.resume.assert_not_called()
            provider.start.assert_not_called()
            provider.connect.assert_not_called()

    def test_approval_is_cancelled_or_invalidated_on_checkpoint_change(self):
        self.cli.interactive = True
        self.save(1, "First fixture objective")
        codex = self.adapters["codex"]

        def events(*args):
            yield Event("completed")
            yield Event("prompt_dispatched")

        codex.stream = Mock(side_effect=events)
        with patch.object(self.cli, "read_line", return_value="codex"):
            self.cli.command("/handoff share")
            self.cli.command("/handoff cancel")
            self.assertIsNone(self.cli.queued_handoff)
            self.cli.command("/handoff share")
            self.save(2, "Changed fixture objective")
            self.cli.run_prompt("Verify approved context")
            self.assertEqual(codex.stream.call_args.args[2], "Verify approved context")
            self.assertIn("changed. Use /handoff share", self.output.getvalue())
            self.cli.command("/handoff share")
            self.cli.run_prompt("Verify reviewed context")
            self.assertIn("Changed fixture objective", codex.stream.call_args.args[2])
        self.assertIsNone(self.cli.queued_handoff)

    def test_checkpoint_lock_serializes_writers_and_recovers_after_exit(self):
        original = self.save(1, "Preserve this checkpoint")
        original_bytes = original.read_bytes()
        runner = """
import os
import sys
import time
from pathlib import Path
from last7.code.session import Engine

class FixtureEngine(Engine):
    def _preserve(self, note, annotation):
        if note == "crash":
            os._exit(17)
        time.sleep(0.1)
        return super()._preserve(note, annotation)

FixtureEngine(Path(sys.argv[1])).preserve(sys.argv[2])
"""
        def write(note):
            return subprocess.run(
                [sys.executable, "-c", runner, str(self.root), note],
                cwd=Path(__file__).resolve().parents[1], timeout=30, capture_output=True,
            )

        self.assertEqual(write("crash").returncode, 17)
        with ThreadPoolExecutor(2) as writers:
            for result in writers.map(write, ("first writer", "second writer")):
                self.assertEqual(result.returncode, 0, result.stderr)
        latest = Engine(self.root).latest()
        self.assertIn("first writer", latest["notes"])
        self.assertIn("second writer", latest["notes"])
        self.assertEqual(original.read_bytes(), original_bytes)

    def test_source_cue_requires_tracked_unmodified_path_and_matching_head(self):
        for args in (["init", "-q"],):
            subprocess.run(["git", *args], cwd=self.root, check=True)
        path = self.write("docs/journal.md", "The authoritative retry journal.")
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-qm", "fixture"], cwd=self.root, check=True)
        self.cli.command("/note objective Verify retry")
        self.cli.command("/note decision Review docs/journal.md for retry evidence.")
        self.cli.command("/note constraint Preserve the active retry journal.")
        ready = self.cli.pipeline.prepare("Verify retry evidence", automatic=True, retrieve=True, source_cues=True)
        self.assertIn('"source_cues":["docs/journal.md"]', ready.text)
        self.assertIn("Preserve the active retry journal", ready.text)
        self.assertEqual(ready.retrieval["source_cue_count"], 1)
        path.write_text("changed")
        stale = self.cli.pipeline.prepare("Verify retry evidence", automatic=True, retrieve=True, source_cues=True)
        self.assertNotIn('"source_cues":', stale.text)
        self.assertIn("Preserve the active retry journal", stale.text)
        self.assertEqual(stale.retrieval["source_cue_status"], "source_unverified")

    def test_duplicate_text_keeps_roles_and_usage_separates_unknowns(self):
        shared = "Source policy " + "x" * 100
        records = [{"kind": "decision", "field": "notes[1]", "text": shared},
                   {"kind": "constraint", "field": "notes[2]", "text": shared}]
        decoded = json.loads(coalesce_record_text(records))
        self.assertEqual(decoded[1], {"kind":"constraint", "field":"notes[2]", "text_from_record":1})
        self.cli.state.write("codex-progress", context_dispatched=125, prepare_ns=200,
                             provider_tokens={"input_tokens": 18, "cached_input_tokens": 6})
        self.cli.command("/usage")
        output = self.output.getvalue()
        self.assertIn("125 locally dispatched", output)
        self.assertIn("Derived uncached provider input tokens: 12", output)
        self.assertIn("Observed supported tool completions: unknown", output)
        self.assertIn("weekly usage and billing: unknown", output)
