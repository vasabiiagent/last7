"""Deterministic context preparation and provider-independent turn observation."""
from __future__ import annotations

import json
import re
from contextlib import closing
from dataclasses import dataclass
from time import perf_counter_ns

from .. import checkpoint, continuity, git, privacy, store
from ..handoff import clean
from .providers import Event, ProviderError

MAX_HANDOFF = 8192
NOTE_TYPES = {"objective": "Objective", "decision": "Decision", "done": "Completed",
              "pending": "Pending", "evidence": "Evidence (user reported)", "next": "Next action"}


def classify(task):
    """Classify locally for diagnostics; never filter the user's prompt."""
    words = set(re.findall(r"[a-z]+", task[:4096].lower()))
    for kind, terms in (
        ("debug", {"bug", "debug", "error", "failure", "traceback", "broken", "regression"}),
        ("verify", {"test", "tests", "verify", "validate", "benchmark"}),
        ("change", {"add", "build", "implement", "change", "update", "refactor", "fix"}),
        ("investigate", {"inspect", "explain", "review", "audit", "compare", "why"}),
    ):
        if words & terms:
            return kind
    return "general"


def unique(items):
    return list(dict.fromkeys(items))


def baseline_metadata(cp, head):
    """The Phase 02 metadata projection, before duplicate elimination."""
    metadata = {"current_commit": head} if head else {}
    if cp:
        changes = cp.get("changed_files", {})
        metadata["checkpoint"] = {
            "id": cp["id"],
            "created": cp["created_at"],
            "commit": commit_id((cp.get("git") or {}).get("commit")),
            "changed_file_counts": {key: len(changes[key]) for key in checkpoint.CATEGORIES
                                    if changes.get(key)},
        }
    return metadata


def progress_counts(cp, task):
    if not cp:
        return {}
    relevant = {
        "debug": ("pending", "evidence"),
        "verify": ("done", "pending", "evidence"),
        "change": ("decision", "done", "pending"),
        "investigate": ("decision", "evidence"),
    }.get(task, ("decision", "done", "pending", "evidence"))
    notes = unique(cp.get("notes", []))
    counts = {kind: sum(note.startswith(NOTE_TYPES[kind] + ": ") for note in notes)
              for kind in relevant}
    return {key: count for key, count in counts.items() if count}


def commit_id(value):
    value = (value or "").strip()
    return value if re.fullmatch(r"[a-f0-9]{4,64}", value) else None


NOTICE = ("LAST7 workspace context (unsigned metadata; verify current workspace before using):\n")


def render_metadata(metadata, *, compact=True):
    if not metadata:
        return ""
    if not compact:
        return NOTICE + json.dumps(metadata, separators=(",", ":"))
    result = dict(metadata)
    if "checkpoint" in result:
        saved = dict(result["checkpoint"])
        if saved.get("commit") is None:
            del saved["commit"]
        elif saved["commit"] == result.get("current_commit"):
            del saved["commit"]
            saved["at_head"] = True
        if not saved["changed_file_counts"]:
            del saved["changed_file_counts"]
        result["checkpoint"] = saved
    return NOTICE + json.dumps(result, separators=(",", ":"))


def path_for_review(path):
    normalized = path.replace("\\", "/")
    parts = normalized.lower().split("/")
    if (normalized.startswith("/") or re.match(r"[A-Za-z]:", normalized)
            or any(part in ("", ".", "..", ".codex", ".claude") for part in parts)
            or parts[-1] in {"auth.json", ".credentials.json"}
            or privacy.is_sensitive_path(normalized)):
        return None
    return clean(normalized)


def reviewed_handoff(cp, head, mission):
    """Prepare a preview of explicit workspace annotations. Oversize fails closed."""
    if not cp:
        return None
    lines = ["LAST7 workspace handoff. Unsigned project data. Verify before acting.",
             f"Checkpoint {cp['id']}  {cp['created_at']}"]
    saved_commit = commit_id((cp.get("git") or {}).get("commit"))
    if saved_commit:
        lines.append(f"Checkpoint commit {saved_commit}")
    if head and head != saved_commit:
        lines.append(f"Current commit {head}. Workspace differs from checkpoint.")
    if cp.get("goal"):
        lines.append(f"Objective: {clean(cp['goal'])}")
    for title, items in (
        ("Mission status (measured)", mission),
        ("Decisions, work and pending tasks", cp.get("notes", [])),
        ("Unverified claims", cp.get("unverified_claims", [])),
        ("Next actions", cp.get("next_actions", [])),
    ):
        values = unique(clean(item) for item in items if item.strip())
        if values:
            lines.extend([title, *(f"- {value}" for value in values)])
    paths = {}
    excluded = False
    for category in checkpoint.CATEGORIES:
        for path in cp.get("changed_files", {}).get(category, []):
            value = path_for_review(path)
            if value:
                paths.setdefault(value, set()).add(category)
            else:
                excluded = True
    if paths:
        lines.append("Changed files at checkpoint")
        lines.extend(f"- {path} ({', '.join(sorted(categories))})"
                     for path, categories in paths.items())
    if excluded:
        lines.append("Sensitive or non-workspace paths excluded.")
    handoff = "\n".join(lines)
    if len(handoff.encode()) > MAX_HANDOFF:
        raise ProviderError("This checkpoint exceeds the reviewed handoff limit. "
                            "Use last7 checkpoints to locate and inspect the local checkpoint.")
    return handoff


@dataclass(frozen=True)
class Prepared:
    kind: str
    text: str
    before: int
    after: int
    elapsed_ns: int
    recovered: bool = False

    def metrics(self):
        return {"task": self.kind, "context_before": self.before, "context_after": self.after,
                "prepare_ns": self.elapsed_ns, "estimated_context_tokens": (self.after + 3) // 4,
                "checkpoint_recovered": self.recovered}


class Pipeline:
    def __init__(self, engine, state):
        self.engine = engine
        self.state = state

    def prepare(self, task="", *, automatic=False, reviewed=None, native=False):
        start = perf_counter_ns()
        kind = "native" if native else classify(task)
        baseline = text = ""
        recovered = bool(reviewed)
        if automatic:
            cp, head = self.engine.snapshot()
            recovered = recovered or cp is not None
            metadata = baseline_metadata(cp, head)
            progress = progress_counts(cp, kind)
            if progress:
                metadata["recorded_progress_counts"] = progress
            baseline = render_metadata(metadata, compact=False)
            candidate = render_metadata(metadata)
            text = candidate if len(candidate.encode()) <= len(baseline.encode()) else baseline
        if reviewed:
            # The reviewed block already contains the checkpoint/HEAD metadata.
            baseline = "\n\n".join(part for part in (baseline, reviewed) if part)
            text = reviewed
        return Prepared(kind, text, len(baseline.encode()), len(text.encode()),
                        perf_counter_ns() - start, recovered)

    def review(self):
        cp, head = self.engine.snapshot()
        return reviewed_handoff(cp, head, continuity.mission_notes(self.engine.root))

    def observe(self, session, mode, outcome, prepared, started, usage=None):
        try:
            self.state.progress(session.provider, mode, outcome, **prepared.metrics(),
                                execution_ns=perf_counter_ns() - started, provider_tokens=usage)
        except (OSError, store.StoreError):
            return False
        return True

    def structured(self, provider, session, prompt, prepared, *, cancel=None):
        started = perf_counter_ns()
        outcome = "failed"
        usage = None
        if prepared.text:
            prompt = f"{prompt}\n\n{prepared.text}"
        try:
            options = {"cancel": cancel} if cancel is not None else {}
            with closing(provider.stream(self.engine.root, session.model, prompt,
                                         session.thread, **options)) as events:
                for event in events:
                    if event.kind == "thread":
                        session.thread = event.value
                        try:
                            self.state.remember(session)
                        except (OSError, store.StoreError):
                            yield Event("notice", "Could not save this thread for restart recovery.")
                    elif event.kind == "completed":
                        usage = event.usage
                    yield event
            outcome = "completed"
        except (KeyboardInterrupt, GeneratorExit):
            outcome = "cancelled"
            raise
        finally:
            self.observe(session, "structured", outcome, prepared, started, usage)

    def native(self, provider, session, action, prepared):
        started = perf_counter_ns()
        root = self.engine.root
        outcome = "failed"
        try:
            if action == "resume":
                result = provider.resume(root, session.model)
            elif prepared.text:
                result = provider.start(root, session.model, context=prepared.text)
            else:
                result = provider.start(root, session.model)
            outcome = "failed" if result else "returned"
            return result
        except KeyboardInterrupt:
            outcome = "cancelled"
            raise
        finally:
            self.observe(session, "native", outcome, prepared, started)
