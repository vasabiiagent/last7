from copy import deepcopy
import unittest

from benchmarks.matched import evaluate, summary
from benchmarks.matched_fixture import fixture_runs


class MatchedBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.runs = list(fixture_runs())
        self.one = deepcopy(self.runs[:3])

    def test_synthetic_workload_is_reproducible_and_gates_low_quality(self):
        report = evaluate(self.runs)
        self.assertEqual(report, evaluate(reversed(list(fixture_runs()))))
        self.assertEqual(len(report["blocks"]), 7)
        debug = next(block for block in report["blocks"] if block["id"] == "context_heavy_debugging")
        candidate = debug["comparisons"][1]
        self.assertFalse(candidate["quality_eligible"])
        self.assertGreater(candidate["baseline_minus_treatment"]["elapsed_ns"], 0)
        self.assertIsNone(candidate["net_latency_result"])
        self.assertIn("slower", summary(report))

    def test_cache_and_missing_outputs_are_kept_separate(self):
        result = evaluate(self.one)
        self.assertIsNone(result["cache_attribution"])
        for run in result["blocks"][0]["runs"]:
            self.assertIsNone(run["metrics"]["uncached_input_tokens"])
            self.assertIsNone(run["account_usage"])
        block = evaluate(list(fixture_runs())[3:6])["blocks"][0]
        self.assertEqual({r["arm"]: r["metrics"]["uncached_input_tokens"] for r in block["runs"]},
                         {"A": 1100, "B": 1050, "C": 1290})
        self.one[0]["outcome"]["tests_passed"] = None
        self.assertEqual(evaluate(self.one)["blocks"][0]["runs"][0]["quality"]["status"], "unknown")
        self.one[0]["measurements"]["cached_input_tokens"] = 9000
        with self.assertRaisesRegex(ValueError, "exceeds"):
            evaluate(self.one)

    def test_comparability_and_delivery_limits(self):
        self.one[1]["controls"]["cache_policy"] = "different"
        block = evaluate(self.one)["blocks"][0]
        self.assertFalse(block["comparable"])
        self.assertEqual(block["mismatches"], ["cache_policy"])
        self.assertIsNone(block["comparisons"][0]["baseline_minus_treatment"]["elapsed_ns"])
        candidate = next(run for run in self.one if run["arm"] == "C")
        candidate["optimization"] = "claude_verified_bash"
        candidate["controls"].update(provider="claude", execution_path="native_bash")
        candidate["verified_delivery"] = True
        with self.assertRaisesRegex(ValueError, "trusted status"):
            evaluate(self.one)

    def test_optional_cost_estimate_preserves_negative_savings(self):
        rates = {"currency": "USD", "source": "synthetic fixture rates",
                 "model": "fixture-model", "uncached_input_per_million": "4",
                 "cached_input_per_million": "1", "output_per_million": "5"}
        self.assertIsNone(evaluate(self.one, rate_card=rates)["blocks"][0]["runs"][0]["estimated_cost"])
        runs = [r for r in self.runs if r["block"] == "verbose_success"]
        result = evaluate(runs, rate_card=rates)["blocks"][0]["comparisons"][1]
        self.assertEqual(result["estimated_cost_delta"], "-0.00056")
        self.assertEqual(result["estimated_cost_result"], "higher_estimate")
        self.assertTrue(result["quality_eligible"])
