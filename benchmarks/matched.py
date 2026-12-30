"""Deterministic evaluation of matched offline or externally captured run records."""

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path

ARMS = {
    "A": {"direct"},
    "B": {"disabled", "observe_only"},
    "C": {"codex_fresh_metadata_memory", "claude_verified_bash", "offline_fixture"},
}
CONTROLS = (
    "provider", "provider_version", "model", "execution_path", "task_sha256",
    "workspace_sha256", "initial_context_sha256", "history_sha256", "cache_policy",
    "permissions", "environment_sha256", "rubric_sha256",
)
METRICS = (
    "input_tokens", "cached_input_tokens", "output_tokens", "context_before_bytes",
    "context_prepared_bytes", "original_output_bytes", "candidate_output_bytes",
    "delivered_output_bytes", "tool_calls", "elapsed_ns", "provider_execution_ns", "optimization_ns",
    "recovery_ns", "rework_count",
)
QUALITY = ("completed", "tests_passed", "diagnostics_retained", "recovery_exact", "execution_ok")
MODES = {
    "codex_fresh_metadata_memory": ("codex", "structured_read_only"),
    "claude_verified_bash": ("claude", "native_bash"),
}


def _quality(outcome, rubric):
    text = outcome.get("output")
    missing = (None if not isinstance(text, str) else
               sum((Counter(rubric) - Counter(text.splitlines())).values()))
    checks = {name: outcome.get(name) for name in QUALITY}
    checks["required_information_retained"] = None if missing is None else missing == 0
    if any(value is not None and type(value) is not bool for value in checks.values()):
        raise ValueError("Quality checks must be true, false or null")
    status = "failed" if False in checks.values() else (
        "unknown" if None in checks.values() else "passed"
    )
    return {"status": status, "checks": checks, "missing_required_lines": missing}


def _measurements(values):
    if set(values) - set(METRICS):
        raise ValueError("Unknown metric")
    metrics = {name: values.get(name) for name in METRICS}
    if any(value is not None and (type(value) is not int or value < 0) for value in metrics.values()):
        raise ValueError("Metrics must be nonnegative integers or null")
    total, cached = metrics["input_tokens"], metrics["cached_input_tokens"]
    if total is not None and cached is not None and cached > total:
        raise ValueError("Cached input exceeds total input")
    metrics["uncached_input_tokens"] = total - cached if total is not None and cached is not None else None
    return metrics


def _cost(metrics, rate_card):
    if rate_card is None:
        return None
    pairs = (("uncached_input_tokens", "uncached_input_per_million"),
             ("cached_input_tokens", "cached_input_per_million"),
             ("output_tokens", "output_per_million"))
    if not all(isinstance(rate_card.get(key), str) and rate_card[key]
               for key in ("currency", "source", "model", *(key for _, key in pairs))):
        raise ValueError("Rate card needs currency, source, model and decimal-string rates")
    rates = {metric: Decimal(rate_card[key]) for metric, key in pairs}
    if any(not rate.is_finite() or rate < 0 for rate in rates.values()):
        raise ValueError("Rates must be finite and nonnegative")
    if any(metrics[metric] is None for metric in rates):
        return None
    estimate = sum(rate * metrics[metric] for metric, rate in rates.items()) / 1_000_000
    return format(estimate, "f")


def _compare(baseline, treatment, controls_match):
    keys = ("input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens",
            "delivered_output_bytes", "elapsed_ns", "optimization_ns", "recovery_ns", "rework_count")
    deltas = {}
    for key in keys:
        left, right = baseline["metrics"][key], treatment["metrics"][key]
        deltas[key] = left - right if controls_match and left is not None and right is not None else None
    left, right = baseline["estimated_cost"], treatment["estimated_cost"]
    cost = (format(Decimal(left) - Decimal(right), "f")
            if controls_match and left is not None and right is not None else None)
    quality_ok = all(run["quality"]["status"] == "passed" for run in (baseline, treatment))
    # End-to-end time already includes optimization and recovery in-window.
    wall = deltas["elapsed_ns"]
    benefit = None if not controls_match or not quality_ok or wall is None else (
        "faster" if wall > 0 else "slower" if wall < 0 else "equal"
    )
    economic = None if not controls_match or not quality_ok or cost is None else (
        "lower_estimate" if Decimal(cost) > 0 else "higher_estimate" if Decimal(cost) < 0 else "equal"
    )
    return {"baseline": baseline["arm"], "treatment": treatment["arm"],
            "quality_eligible": controls_match and quality_ok,
            "baseline_minus_treatment": deltas, "estimated_cost_delta": cost,
            "net_latency_result": benefit, "estimated_cost_result": economic}


def evaluate(runs, *, rate_card=None):
    """Report each block independently. No causal inference or extrapolation."""
    groups = {}
    for run in runs:
        if run["arm"] not in ARMS or run["optimization"] not in ARMS[run["arm"]]:
            raise ValueError("Invalid arm or optimization")
        source = run["source"]
        if source not in ("synthetic", "observed"):
            raise ValueError("Specify synthetic or observed evidence")
        controls = run["controls"]
        if set(controls) != set(CONTROLS) or not all(isinstance(v, str) and v for v in controls.values()):
            raise ValueError("Incomplete controls")
        for key in controls:
            if key.endswith("_sha256"):
                value = controls[key]
                if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
                    raise ValueError("Malformed control digest")
        mode = run["optimization"]
        expected_path = MODES.get(mode)
        if expected_path and (controls["provider"], controls["execution_path"]) != expected_path:
            raise ValueError("Optimization unsupported on this path")
        if mode == "offline_fixture" and source != "synthetic":
            raise ValueError("Offline fixture requires synthetic evidence")
        if mode == "claude_verified_bash" and (run.get("verified_delivery") is not True
                                                   or run.get("verified_exit_binding") is not True):
            raise ValueError("Claude replacement requires verified delivery and trusted status")
        if mode == "codex_fresh_metadata_memory" and controls["history_sha256"] != EMPTY_HISTORY:
            raise ValueError("Codex memory comparison requires fresh history")
        metrics = _measurements(run["measurements"])
        account = run.get("account_usage")
        if account is not None and (source != "observed" or not isinstance(account, dict)
                                    or not account.get("official_source") or "value" not in account):
            raise ValueError("Account usage requires an official observed measurement")
        rubric = run["required_lines"]
        if not isinstance(rubric, list) or not all(isinstance(line, str) and line for line in rubric):
            raise ValueError("Required lines must be a list of nonempty strings")
        if controls["rubric_sha256"] != digest(rubric):
            raise ValueError("Rubric digest mismatch")
        if rate_card and rate_card.get("model") != controls["model"]:
            raise ValueError("Rate card model mismatch")
        groups.setdefault(run["block"], []).append({
            "arm": run["arm"], "order": run["order"], "optimization": mode,
            "source": source, "controls": controls, "metrics": metrics,
            "quality": _quality(run["outcome"], rubric), "account_usage": account,
            "estimated_cost": _cost(metrics, rate_card),
        })

    if not groups:
        raise ValueError("At least one matched block is required")
    blocks = []
    for name, group in sorted(groups.items()):
        if sorted(run["arm"] for run in group) != ["A", "B", "C"]:
            raise ValueError("Each block must have one run per arm")
        if any(type(run["order"]) is not int for run in group) or sorted(
                run["order"] for run in group) != [1, 2, 3]:
            raise ValueError("Run order must be a permutation of 1, 2, 3")
        indexed = {run["arm"]: run for run in group}
        baseline = indexed["A"]
        mismatches = [key for key in CONTROLS
                      if any(run["controls"][key] != baseline["controls"][key] for run in group)]
        if any(run["source"] != baseline["source"] for run in group):
            mismatches.append("evidence_source")
        blocks.append({"id": name, "comparable": not mismatches, "mismatches": mismatches,
                       "runs": sorted(group, key=lambda run: run["order"]),
                       "comparisons": [_compare(indexed[a], indexed[b], not mismatches)
                                       for a, b in (("A", "B"), ("A", "C"), ("B", "C"))]})
    return {"schema_version": 1, "rate_card": rate_card, "cache_attribution": None, "blocks": blocks}


def digest(value):
    from hashlib import sha256

    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


EMPTY_HISTORY = digest([])


def summary(report):
    lines = ["Matched benchmark · positive deltas favor the treatment.",
             "Cache attribution and actual billing are unavailable unless separately measured."]
    for block in report["blocks"]:
        source = block["runs"][0]["source"]
        qualities = ", ".join(f"{r['arm']} {r['quality']['status']}" for r in block["runs"])
        lines.append(f"{block['id']} ({source}) · {qualities}")
        if block["mismatches"]:
            lines.append("  Incomparable: " + ", ".join(block["mismatches"]))
        for comparison in block["comparisons"]:
            delta = comparison["baseline_minus_treatment"]["elapsed_ns"]
            label = f"{comparison['baseline']}→{comparison['treatment']}"
            result = comparison["net_latency_result"] or "no quality-qualified result"
            lines.append(f"  {label} · {result} · wall delta {delta if delta is not None else 'unknown'} ns")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Run record JSON file, or fixture")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    if args.input == "fixture":
        from .matched_fixture import fixture_runs

        document = {"runs": fixture_runs()}
    else:
        document = json.loads(Path(args.input).read_text())
    report = evaluate(document["runs"], rate_card=document.get("rate_card"))
    print(summary(report) if args.summary else json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
