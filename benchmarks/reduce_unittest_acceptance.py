"""Offline acceptance for verbose unittest output; never invokes a provider."""

import json
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from last7 import gateway


@dataclass(frozen=True)
class Case:
    name: str
    raw: bytes
    critical: tuple[bytes, ...]
    status: int = 0
    expects_raw: bool = False
    spill_available: bool = True


def fixture(name, lines, critical, **options):
    return Case(name, ("\n".join(lines) + "\n").encode(),
                tuple(line.encode() for line in critical), **options)


def cases():
    passes = [f"test_case_{i:03d} (tests.test_parser.ParserTests.test_case_{i:03d}) ... ok"
              for i in range(240)]
    summary = ["Ran 240 tests in 0.250s", "OK"]
    warning = "tests/test_parser.py:44: RuntimeWarning: stale parser cache"
    failure = [
        "test_empty (tests.test_parser.ParserTests.test_empty) ... FAIL",
        "FAIL: test_empty (tests.test_parser.ParserTests.test_empty)",
        "Traceback (most recent call last):",
        '  File "tests/test_parser.py", line 91, in test_empty',
        "    self.assertEqual(parse(''), [])",
        "AssertionError: None != []",
        "Ran 241 tests in 0.250s",
        "FAILED (failures=1)",
    ]
    errors = [f"test_schema_{i:03d} (tests.test_parser.ParserTests.test_schema_{i:03d}) ... ERROR"
              for i in range(240)]
    opaque = [f"vendor event item-{i:03d} has generic output" for i in range(240)]
    return (
        fixture("verbose_success", passes + summary, summary),
        fixture("warnings_and_failed_test", passes[:100] + [warning] + passes[100:] + failure,
                [warning] + failure, status=1, expects_raw=True),
        fixture("dominant_errors", errors + failure[2:6] + ["FAILED (errors=240)"],
                [errors[105], *failure[2:6], "FAILED (errors=240)"], status=1, expects_raw=True),
        fixture("unsupported_output", opaque, [opaque[105]], expects_raw=True),
        fixture("malformed_output", ["\x00" * 24] + passes, [passes[105]], expects_raw=True),
        fixture("recovery_unavailable", passes + summary, [passes[105], *summary],
                expects_raw=True, spill_available=False),
    )


def measure(case, root, repetitions=5):
    timings = []

    def view_once():
        start = perf_counter_ns()
        view, reason = gateway._view(root, case.raw, case.status, "python -m unittest -v")
        timings.append(perf_counter_ns() - start)
        return view, reason

    if case.spill_available:
        outputs = [view_once() for _ in range(repetitions)]
    else:
        with patch("last7.reduce._spill", return_value=None):
            outputs = [view_once() for _ in range(repetitions)]
    view, reason = outputs[0]
    delivered = case.raw if view is None else view
    recovered = None
    if view is not None:
        _, separator, reference = view.rstrip(b"\n").rpartition(b"Full output: ")
        recovered = bool(separator) and Path(reference.removesuffix(b"]").decode()).read_bytes() == case.raw
    return {
        "name": case.name, "exit_status": case.status,
        "failure_status_retained": not case.status or view is None
        or f"exited {case.status}".encode() in view,
        "original_bytes": len(case.raw), "delivered_bytes": len(delivered),
        "critical_retained": sum(line in delivered.splitlines() for line in case.critical),
        "critical_total": len(case.critical), "recovered_exact": recovered,
        "raw_fallback": view is None, "expected_raw": case.expects_raw, "fallback_reason": reason,
        "deterministic": all(item == outputs[0] for item in outputs),
        "median_ms": round(median(timings) / 1e6, 3),
    }


def run():
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        return [measure(case, root) for case in cases()]


if __name__ == "__main__":
    rows = run()
    print(json.dumps(rows, indent=2))
    if any(row["critical_retained"] != row["critical_total"]
           or row["recovered_exact"] is False
           or not row["failure_status_retained"] or not row["deterministic"]
           or row["expected_raw"] and not row["raw_fallback"] for row in rows):
        raise SystemExit(1)
