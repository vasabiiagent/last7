import json, os, tempfile, unittest
from benchmarks import transcript_usage as t

def rec(mid, inp, read, write, out, model="claude-test", ts="2026-01-01T00:00:00Z", side=False, typ="assistant"):
    return {"type": typ, "timestamp": ts, "isSidechain": side, "message": {"id": mid, "model": model,
            "content": "CANARY-PROMPT-TEXT CANARY-PATH-TEXT",
            "usage": {"input_tokens": inp, "cache_read_input_tokens": read, "cache_creation_input_tokens": write, "output_tokens": out}}}

def write(rows):
    fd, p = tempfile.mkstemp(suffix=".jsonl"); os.close(fd)
    with open(p, "w") as f:
        for r in rows: f.write((r if isinstance(r, str) else json.dumps(r)) + "\n")
    return p

class T(unittest.TestCase):
    def test_dedup_growth_drops_and_shares(self):
        rows = [rec("a", 10, 0, 1000, 5), rec("a", 10, 0, 1000, 50),  # streamed duplicate, larger output wins
                rec("b", 5, 1000, 100, 20), rec("c", 5, 1100, 400, 20), rec("d", 5, 300, 0, 10),  # drop
                rec("e", 5, 305, 50, 10), rec("x", 1, 1, 1, 1, model="<synthetic>"), rec("s", 9, 9, 9, 9, side=True),
                "not json", {"type": "user"}, rec("f", 0, 0, 0, 0, typ="user")]
        p = write(rows); calls, meta = t.load(p); s = t.summarize(calls, meta); os.unlink(p)
        self.assertEqual((meta["raw_records"], s["calls"]), (6, 5))
        self.assertEqual(s["output_tokens"], 50 + 20 + 20 + 10 + 10)
        self.assertEqual(s["context_drops (compaction/new context)"], 1)
        self.assertEqual(s["max_single_step_growth"], 400)  # 1105 -> 1505
        self.assertEqual(s["cache_read_tokens"], 0 + 1000 + 1100 + 300 + 305)
        self.assertAlmostEqual(s["cache_read_share"], round(2705 / 4285, 4), places=4)
        self.assertEqual(s["calls_with_zero_cache_read_after_first"], 0)
        self.assertEqual(s["model_id_style"], "bare provider id")
    def test_sidechain_flag_and_gateway_style(self):
        p = write([rec("a", 1, 0, 10, 1, model="anthropic/claude-test"), rec("b", 1, 10, 0, 1, side=True)])
        self.assertEqual(t.summarize(*t.load(p))["calls"], 1)
        s = t.summarize(*t.load(p, True)); os.unlink(p)
        self.assertEqual(s["calls"], 2); self.assertIn("gateway", s["model_id_style"])
    def test_until_snapshot(self):
        p = write([rec("a", 1, 0, 10, 1, ts="2026-01-01T00:00:01Z"), rec("b", 1, 10, 0, 1, ts="2026-01-01T00:00:09Z")])
        c, m = t.load(p, until="2026-01-01T00:00:05Z"); os.unlink(p)
        self.assertEqual(len(c), 1)
    def test_hostile_values_and_empty(self):
        p = write([rec("a", "x", None, -5, 1.5), {"type": "assistant", "message": {"id": "z", "usage": []}}])
        s = t.summarize(*t.load(p)); os.unlink(p)
        self.assertEqual(s["calls"], 1); self.assertEqual(s["total_tokens"], 0)
        e = t.summarize([]); self.assertIsNone(e["cache_read_share"]); self.assertIsNone(e["final_context"])
    def test_output_has_no_content_or_paths(self):
        p = write([rec("a", 1, 2, 3, 4)]); calls, meta = t.load(p); out = json.dumps(t.summarize(calls, meta)); os.unlink(p)
        for bad in ("CANARY", "jsonl", "/tmp"): self.assertNotIn(bad, out)
if __name__ == "__main__": unittest.main()
