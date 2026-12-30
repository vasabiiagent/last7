"""Reproducible evaluator inputs. All run outcomes and token/timing data are synthetic."""

from last7 import reduce
from last7.code import memory
from last7.code.intelligence import reviewed_handoff

from .code_context import CP, HEAD, MISSION
from .matched import EMPTY_HISTORY, digest
from .reduce_unittest_acceptance import cases

ORDER = ("ABC", "BCA", "CAB")


def fixture_runs():
    passed, failed = cases()[:2]
    handoff = reviewed_handoff(CP, HEAD, MISSION)
    retrieved, _ = memory.retrieve([CP], "Verify timestamps offsets", "verify", memory.BUDGET)
    workloads = [
        ("repository_inspection", ["importer/normalize.py", "tests/import_test.py"], None),
        ("context_heavy_debugging", ["Traceback: ambiguous DST timestamps", "Reason: original offset lost"], None),
        ("verbose_success", [line.decode() for line in passed.critical], passed),
        ("failed_test_diagnostics", [line.decode() for line in failed.critical], failed),
        ("checkpoint_recovery", [CP["id"], CP["goal"]], None),
        ("cross_session_continuity", ["Continue from saved thread", CP["id"]], None),
        ("relevant_memory_retrieval", ["Keep original offsets"], None),
    ]
    for index, (name, required, fixture) in enumerate(workloads):
        original = fixture.raw.decode() if fixture else "\n".join(required)
        compact = (reduce.reduce(original, "fixture-recovery.txt", 0, command="python -m unittest -v")
                   if fixture and not fixture.status else None)
        controls = {
            "provider": "fixture", "provider_version": "fixture-v1", "model": "fixture-model",
            "execution_path": "offline", "task_sha256": digest(name),
            "workspace_sha256": digest(["fixture", HEAD]), "initial_context_sha256": digest(CP),
            "history_sha256": digest(["earlier fixture turn"]) if "cross_session" in name else EMPTY_HISTORY,
            "cache_policy": "synthetic mixed cache", "permissions": "read-only",
            "environment_sha256": digest("offline fixture"), "rubric_sha256": digest(required),
        }
        for order, arm in enumerate(ORDER[index % len(ORDER)], 1):
            candidate = compact if arm == "C" else None
            output = candidate or original
            if arm == "C" and name == "context_heavy_debugging":
                # Deliberately incomplete, even though its synthetic run is faster.
                output = required[0]
            prepared = retrieved if arm == "C" and name == "relevant_memory_retrieval" else (
                handoff if arm == "C" and name == "checkpoint_recovery" else ""
            )
            yield {
                "block": name, "arm": arm, "order": order, "controls": dict(controls),
                "optimization": {"A": "direct", "B": "observe_only", "C": "offline_fixture"}[arm],
                "source": "synthetic", "required_lines": required,
                "measurements": {
                    "input_tokens": {"A": 2000, "B": 2000, "C": 1990}[arm],
                    "cached_input_tokens": None if index == 0 else {"A": 900, "B": 950, "C": 700}[arm],
                    "output_tokens": 70, "context_before_bytes": len(handoff.encode()) if prepared else 0,
                    "context_prepared_bytes": len(prepared.encode()),
                    "original_output_bytes": len(original.encode()) if fixture else None,
                    "candidate_output_bytes": len(candidate.encode()) if candidate else None,
                    "delivered_output_bytes": len(output.encode()) if fixture else None,
                    "tool_calls": 1 if fixture else None,
                    "elapsed_ns": (90 if arm == "C" and index == 1 else
                                   {"A": 100, "B": 103, "C": 108}[arm]) * 1_000_000,
                    "optimization_ns": 2_000_000 if arm != "A" else 0,
                    "recovery_ns": 1_000_000 if candidate else 0,
                    "rework_count": int(arm == "C" and index == 1),
                },
                "outcome": {"output": output, "completed": True, "tests_passed": True,
                            "diagnostics_retained": True, "recovery_exact": True, "execution_ok": True},
            }
