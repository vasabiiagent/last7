"""Offline baseline and optimized LAST7 Code checkpoint benchmark.

Run with python3 -m benchmarks.code_context.
"""
import argparse
import json
from statistics import median
from time import perf_counter_ns

from last7.code.intelligence import baseline_metadata, render_metadata, reviewed_handoff
from last7.continuity import build_continue

HEAD = "13ea2b1"
CP = {
    "id": "20261229T060000Z-4af8f6a5", "created_at": "2026-12-29T06:00:00Z",
    "project": {"name": "fixture"}, "git": {"branch": "main", "commit": HEAD},
    "goal": "Preserve imported timestamps across retries",
    "notes": ["Decision: Store UTC timestamps with original offsets.",
              "Completed: Idempotency key lives in import_id.",
              "Pending: Backfill legacy rows on a separate migration.",
              "Evidence: tests/import_test.py passed 18 checks.",
              "Diagnostic: regression only reproduces on ambiguous DST timestamps."] * 2,
    "unverified_claims": ["Older exports may use local time."],
    "next_actions": ["Run the DST fallback fixture before merging."] * 2,
    "changed_files": {"staged": ["importer/normalize.py", "tests/import_test.py"],
                      "modified": ["importer/normalize.py", "tests/import_test.py"]},
}
MISSION = ["Mission objectives verified by LAST7: 2/3"]
DIAGNOSTICS = (
    "ambiguous DST timestamps", "passed 18 checks", "Older exports may use local time",
)
CRITICAL = (
    "Preserve imported timestamps across retries", "Store UTC timestamps with original offsets",
    "Idempotency key lives in import_id", "Backfill legacy rows", "Run the DST fallback fixture",
)
RECOVERY = (*CRITICAL, *DIAGNOSTICS, "importer/normalize.py", "tests/import_test.py",
            "Mission objectives verified by LAST7: 2/3", CP["id"], HEAD)


def measure(make, iterations):
    samples = []
    for _ in range(iterations):
        start = perf_counter_ns()
        text = make()
        samples.append(perf_counter_ns() - start)
    return {
        "bytes": len(text.encode()),
        "median_us": round(median(samples) / 1000, 1),
        "diagnostics": sum(item in text for item in DIAGNOSTICS),
        "critical": sum(item in text for item in CRITICAL),
        "recovery": sum(item in text for item in RECOVERY),
    }


def run(iterations):
    before = measure(lambda: build_continue(CP, CP["git"], True, "any", MISSION), iterations)
    after = measure(lambda: reviewed_handoff(CP, HEAD, MISSION), iterations)
    for key in ("diagnostics", "critical", "recovery"):
        if after[key] != before[key]:
            raise AssertionError(f"Optimized fixture lost {key}")
    metadata = baseline_metadata(CP, HEAD)
    return {
        "iterations": iterations, "handoff_baseline": before, "handoff_optimized": after,
        "automatic_metadata_bytes": [len(render_metadata(metadata, compact=flag).encode())
                                     for flag in (False, True)],
        "fixture_totals": {"diagnostics": len(DIAGNOSTICS), "critical": len(CRITICAL),
                           "recovery": len(RECOVERY)},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=300)
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("--iterations must be positive")
    print(json.dumps(run(args.iterations), indent=2))
