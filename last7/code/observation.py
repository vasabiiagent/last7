"""Offline advisory checks for a narrow unittest reduction candidate."""

import re
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from .. import gateway, guard, precision, reduce, store
from .intelligence import classify
from .memory import words

_SUMMARY = re.compile(r"\b(?:summary|summari[sz]e)\b", re.I)


def _protected_lines(text, task):
    query = words(task)
    for line in text.split("\n"):
        row = reduce._UNITTEST_ROW.match(line)
        if (not row or line[row.end():] != "ok"
                or reduce._DIAG.search(line) or query & words(line)):
            yield line


def _missing(protected, candidate):
    available = Counter(candidate.split("\n"))
    return sum((Counter(protected) - available).values())


def observe_unittest(root, raw, *, task, command, status, critical=(),
                     mission=None, events=(), usage_sample=None):
    """Measure an advisory candidate and return only content-free telemetry."""
    report, _, _ = _assess_unittest(root, raw, task=task, command=command, status=status,
                                 critical=critical, mission=mission, events=events,
                                 usage_sample=usage_sample)
    return report


def _assess_unittest(root, raw, *, task, command, status, critical=(),
                     mission=None, events=(), usage_sample=None):
    """Pair a candidate with its validation. Return no candidate on fallback."""
    started = perf_counter_ns()
    task_class = classify(task)
    report = {
        "mode": "observe_only", "task_class": task_class,
        "precision_advice": None, "original_bytes": len(raw) if isinstance(raw, bytes) else None,
        "estimated_original_tokens": (len(raw) + 3) // 4 if isinstance(raw, bytes) else None,
        "candidate_bytes": None, "estimated_candidate_tokens": None,
        "protected_lines_missing": None, "annotated_missing": None,
        "recovery_exact": None, "failure_class": None,
        "delivered_bytes": len(raw) if isinstance(raw, bytes) else None,
    }

    def finish(reason, risk="uncertain", confidence="low", *, candidate=None, recovery=None):
        return ({**report, "reason": reason, "risk": risk, "confidence": confidence,
                 "raw_fallback": candidate is None, "processing_ns": perf_counter_ns() - started},
                candidate, recovery)

    if not isinstance(raw, bytes) or type(status) is not int:
        return finish("invalid_result")
    if status:
        report["failure_class"] = guard.classify_failure(raw[:4096].decode("utf-8", "replace")).get("cls")
        return finish("nonzero_exit", "high", "high")
    if not isinstance(command, str) or not reduce._UNITTEST.fullmatch(command):
        return finish("unsupported_command")
    if task_class != "verify" or not _SUMMARY.search(task):
        return finish("task_does_not_request_test_summary")
    try:
        advice = precision.next_action(mission, events, usage_sample)
    except (KeyError, TypeError, ValueError, AttributeError):
        return finish("precision_evidence_unavailable")
    report["precision_advice"] = advice["code"]
    if advice["code"] in (precision.REVERIFY, precision.CHANGE_STRATEGY):
        return finish("precision_requires_review")
    if not raw or len(raw) > reduce.MAX_SPILL_FILE:
        return finish("invalid_size")

    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        return finish("invalid_encoding")
    view, reason = gateway._view(root, raw, status, command)
    if view is None:
        return finish(reason or "no_candidate")

    report["candidate_bytes"] = len(view)
    report["estimated_candidate_tokens"] = (len(view) + 3) // 4
    try:
        candidate = view.decode("utf-8")
        report["protected_lines_missing"] = _missing(_protected_lines(text, task), candidate)
        report["annotated_missing"] = _missing(critical, candidate)
        _, separator, reference = candidate.rstrip("\n").rpartition("Full output: ")
        if separator:
            path = Path(reference.removesuffix("]"))
            report["recovery_exact"] = (path.parent == store.runtime_dir(root, "spill")
                                        and not path.is_symlink() and path.is_file()
                                        and path.read_bytes() == raw)
    except (OSError, UnicodeError):
        return finish("verification_unavailable", "high")
    if report["protected_lines_missing"] or report["annotated_missing"]:
        return finish("critical_information_missing", "high", "high")
    if report["recovery_exact"] is not True:
        return finish("recovery_unverified", "high")
    if len(view) >= len(raw):
        return finish("no_byte_reduction", "low", "high")
    return finish("eligible_candidate", "low", "high", candidate=candidate, recovery=path)
