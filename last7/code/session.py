"""Workspace-local preferences, thread recovery and LAST7 continuity."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .. import checkpoint, continuity, git, store
from ..handoff import clean
from .intelligence import NOTE_TYPES, baseline_metadata, commit_id, render_metadata
from .providers import thread_id

MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,119}")


def workspace(path: Path) -> Path:
    path = path.expanduser().resolve(strict=True)
    if not path.is_dir():
        raise ValueError("Workspace must be a directory.")
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return path


@dataclass
class Session:
    provider: str
    model: Optional[str] = None
    thread: Optional[str] = None


class LocalState:
    def __init__(self, root: Path):
        self.root = root

    def read(self, key: str) -> dict:
        return store.read_json(store.runtime_dir(self.root, "code") / f"{key}.json", {}) or {}

    def write(self, key: str, **data) -> None:
        directory = store._make(self.root, "code")
        store.atomic_write(directory / f"{key}.json", json.dumps(data) + "\n")

    def selection(self) -> Optional[str]:
        value = self.read("selection").get("provider")
        return value if isinstance(value, str) else None

    def session(self, provider: str) -> Session:
        value = self.read(f"{provider}-model").get("model")
        model = value if isinstance(value, str) and MODEL.fullmatch(value) else None
        return Session(provider, model)

    def recover(self, provider: str) -> Optional[str]:
        data = self.read(f"{provider}-thread")
        if data.get("schema") == 1 and data.get("provider") == provider:
            return thread_id(data.get("thread"))
        return None

    def remember(self, session: Session) -> None:
        if thread_id(session.thread):
            self.write(f"{session.provider}-thread", schema=1,
                       provider=session.provider, thread=session.thread)

    def progress(self, provider: str, mode: str, outcome: str, **metrics) -> None:
        self.write(f"{provider}-progress", mode=mode, outcome=outcome, **metrics)

    def context_enabled(self) -> bool:
        return self.read("context").get("enabled", True) is True


class Engine:
    def __init__(self, root: Path):
        self.root = root

    def latest(self) -> Optional[dict]:
        directory = checkpoint.checkpoint_dir(self.root)
        entries = []
        for path in directory.glob("*.json"):
            try:
                modified = path.lstat().st_mtime_ns
            except FileNotFoundError:
                continue
            entries.append((path.name.split("-", 1)[0], modified, path))
        for _, _, path in sorted(entries, reverse=True):
            try:
                cp = checkpoint.load(self.root, path.stem)
            except checkpoint.CheckpointError:
                continue
            if cp["project"].get("identity") == checkpoint.identity(self.root):
                return cp
        return None

    def preserve(self, note=None, *, annotation=None) -> Path:
        import fcntl

        lock = store._make(self.root, "code") / "checkpoint.lock"
        fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            return self._preserve(note, annotation)
        finally:
            os.close(fd)

    def _preserve(self, note, annotation):
        # The existing checkpoint accepts an unavailable task-comment count.
        # Avoid scanning source files just to count comments.
        previous = self.latest() or {}
        notes = list(previous.get("notes", []))
        goal = previous.get("goal")
        nexts = list(previous.get("next_actions", []))
        notes.extend(item for item in continuity.mission_notes(self.root) if item not in notes)
        if note and note not in notes:
            notes.append(note)
        if annotation:
            kind, value = annotation
            value = clean(value)
            prefix = NOTE_TYPES[kind] + ": "
            if not value or len(prefix + value) > checkpoint.MAX_NOTE_CHARS:
                raise checkpoint.CheckpointError("Annotation is empty or exceeds the checkpoint note limit.")
            if kind == "objective":
                goal = value
            elif kind == "next":
                nexts = [value, *(item for item in nexts if item != value)]
            elif prefix + value not in notes:
                notes.append(prefix + value)
        return checkpoint.create(self.root, {"name": self.root.name, "todo_total": None},
                                 git.collect(self.root), goal=goal, notes=notes, nexts=nexts,
                                 claims=previous.get("unverified_claims", []))

    def handoff(self, provider: str) -> Optional[str]:
        cp = self.latest()
        if cp is None:
            return None
        return continuity.build_continue(cp, git.collect(self.root), True, provider,
                                         continuity.mission_notes(self.root))

    def snapshot(self):
        return self.latest(), commit_id(git.run(self.root, "rev-parse", "--short", "HEAD"))

    def context(self) -> Optional[str]:
        cp, head = self.snapshot()
        return render_metadata(baseline_metadata(cp, head)) or None
