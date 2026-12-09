"""Mission 12.1 offline checks: pinned arena fixtures, quota assessment, token-accounting protocol."""
import json
import unittest
from pathlib import Path

from benchmarks import arena, competitive, quota, run

ROOT = Path(__file__).resolve().parent.parent
EVID = ROOT / "benchmarks/evidence/mission-11-1"


class Arena(unittest.TestCase):
    def test_fixtures_match_pins(self):
        pins = json.loads((ROOT / "benchmarks/arena.json").read_text())["tasks"]
        for name, pin in pins.items():
            for rel, digest in pin["sha256"].items():
                self.assertEqual(arena.sha((ROOT / "benchmarks/challenges" / name / rel).read_bytes()), digest, (name, rel))
            self.assertIn(name, run.CHALLENGES)

    def test_plans_balanced_and_bounded(self):
        orders = competitive.arena_orders()
        groups = [g for o in orders.values() for g in o]
        self.assertEqual((len(groups), sum(g[0] == "A" for g in groups)), (10, 5))
        self.assertEqual(len(competitive.SCREENING), 2)


class Quota(unittest.TestCase):
    def stream(self, name):
        return [json.loads(line) for line in (EVID / name).read_text().splitlines() if line.startswith("{")]

    def test_observe_real_stream_and_missing(self):
        got = quota.observe(self.stream("gate01-mech2-raw.jsonl"))
        self.assertEqual((got["events"], got["five_hour"]["utilization"], got["seven_day"]["utilization"]), (1, 0.24, 0.32))
        self.assertIsNone(quota.observe([])["five_hour"]["utilization"])

    def test_assess_unmeasurable_cases(self):
        a = {"utilization": 0.23, "resets_at": 1}
        self.assertEqual(quota.assess(a, {"utilization": 0.24, "resets_at": 1}, resolution=0.01, concurrent_activity=False)["verdict"], "UNMEASURABLE")  # below 3 steps
        self.assertEqual(quota.assess(a, {"utilization": 0.30, "resets_at": 2}, resolution=0.01, concurrent_activity=False)["verdict"], "UNMEASURABLE")  # reset
        self.assertEqual(quota.assess(a, {"utilization": 0.30, "resets_at": 1}, resolution=0.01)["verdict"], "UNMEASURABLE")  # concurrency unknown
        self.assertEqual(quota.assess(a, {"utilization": None, "resets_at": 1}, resolution=0.01, concurrent_activity=False)["verdict"], "UNMEASURABLE")
        self.assertEqual(quota.assess(a, {"utilization": 0.30, "resets_at": 1}, resolution=0.01, concurrent_activity=False)["verdict"], "MEASURED")

    def test_statusline_fields_and_missing(self):
        row = quota.statusline_record({"rate_limits": {"five_hour": {"used_percentage": 12.5, "resets_at": 99}}}, now=1)
        self.assertEqual((row["five_hour"]["used_percentage"], row["seven_day"]["used_percentage"]), (12.5, None))
        self.assertFalse(quota.statusline_record({}, now=1)["rate_limits_present"])


class TokenProtocol(unittest.TestCase):
    def test_result_usage_is_authoritative(self):
        """Input and cache tokens equal the per-message sums; per-message output is a streamed partial, so result.usage is used."""
        seen, res = {}, None
        for line in (EVID / "gate01-mech2-raw.jsonl").read_text().splitlines():
            e = json.loads(line) if line.startswith("{") else {}
            if e.get("type") == "assistant" and isinstance(e.get("message"), dict) and e["message"].get("usage"):
                seen[e["message"]["id"]] = e["message"]["usage"]
            if e.get("type") == "result":
                res = e
        for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            self.assertEqual(sum(u[k] for u in seen.values()), res["usage"][k])
        self.assertLess(sum(u["output_tokens"] for u in seen.values()), res["usage"]["output_tokens"])


if __name__ == "__main__":
    unittest.main()
