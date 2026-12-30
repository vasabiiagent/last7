"""Offline byte, retention and latency comparison for context projections."""

from copy import deepcopy
import json
from statistics import median

from last7.code.intelligence import Pipeline

from .code_context import CP, HEAD
from .matched_fixture import fixture_runs

TASKS = {
    "repository_inspection": "Inspect importer paths and timestamp offsets",
    "context_heavy_debugging": "Debug ambiguous DST timestamps and preserve offsets",
    "verbose_success": "Verify test summary and passed checks",
    "failed_test_diagnostics": "Debug failure on ambiguous DST timestamps",
    "checkpoint_recovery": "Resume the timestamps objective and resolve the backfill",
    "cross_session_continuity": "Review idempotency key and retry decisions",
    "relevant_memory_retrieval": "Verify timestamp offsets and legacy backfill",
}


class FixtureEngine:
    def __init__(self):
        self.current = deepcopy(CP)
        self.current["notes"] += [
            "Evidence (user reported): tests/import_test.py passed 18 checks.",
            "Evidence (user reported): Regression only reproduces on ambiguous DST timestamps.",
        ]
        self.older = {**CP, "id": "20261228T060000Z-4af8f6a5", "notes": [
            "Evidence (user reported): Regression only reproduces on ambiguous DST timestamps.",
            "Decision: Replay ambiguous DST timestamps before merging.",
        ]}

    def checkpoint_entries(self):
        return ()

    def snapshot(self, **_):
        return self.current, HEAD

    def recent(self, **_):
        yield self.older


def unpack(text):
    """Expand checkpoint references for exact semantic comparison."""
    if not text:
        return {}, []
    parts = text.split("\n\n")
    metadata = json.loads(parts[0].split("\n", 1)[1])
    records = metadata.pop("memory", [])
    if len(parts) == 2:
        records = json.loads(parts[1].split("\n", 1)[1])
    for record in records:
        if "checkpoint" not in record:
            record["checkpoint"] = metadata["checkpoint"]["id"]
    return metadata, records


def run(iterations=31):
    # Reuse the seven fixture identities and checkpoint data; isolate projection
    # latency from Git subprocesses, storage and provider variability.
    fixture_names = {run["block"] for run in fixture_runs()}
    assert fixture_names == set(TASKS)
    pipeline = Pipeline(FixtureEngine(), None)
    rows = []
    for name, task in (*TASKS.items(), ("standalone_arithmetic", "What is 23 + 19?")):
        row = {"workload": name, "arms": {}}
        expected = None
        for arm, projection in zip("ABC", ("baseline", "compact", "adaptive")):
            samples = [pipeline.prepare(task, automatic=True, retrieve=True, projection=projection)
                       for _ in range(iterations)]
            packet = samples[0]
            assert all(sample.text == packet.text for sample in samples)
            metadata, records = unpack(packet.text)
            if arm == "A":
                expected = metadata, records
            retained = ((metadata, records) == expected
                        if name != "standalone_arithmetic" or arm != "C" else packet.text == "")
            if not retained:
                raise AssertionError(f"Lost required information: {name} arm {arm}")
            row["arms"][arm] = {
                "prepared_bytes": packet.after,
                "estimated_tokens": packet.metrics()["estimated_context_tokens"],
                "median_preparation_ns": int(median(sample.elapsed_ns for sample in samples)),
                "selected_records": len(records),
                "candidate_records": (packet.retrieval or {}).get("candidate_records"),
                "exact_required_retention": retained,
                "fallback_reason": (packet.retrieval or {}).get("fallback_reason"),
                "preparation": packet.preparation,
            }
        rows.append(row)
    return rows


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
