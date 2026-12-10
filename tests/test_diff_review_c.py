"""Mission 14.1.5.1: diff-review-c is diff-review-b plus an explicit domain contract; fixture and grader are frozen byte-identical, and all five
defects are discoverable from authorized information (docstrings in the diff and the contract)."""
import hashlib
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

C = Path(__file__).resolve().parent.parent / "benchmarks" / "challenges"


class Corrected(unittest.TestCase):
    def test_frozen_identical_and_contract_present_without_defect_locations(self):
        for f in ("fixture.py", "acceptance.py", "starter/review.py"):
            self.assertEqual(hashlib.sha256((C / "diff-review-b" / f).read_bytes()).hexdigest(), hashlib.sha256((C / "diff-review-c" / f).read_bytes()).hexdigest(), f)
        b, c = (C / "diff-review-b" / "prompt.txt").read_text(), (C / "diff-review-c" / "prompt.txt").read_text()
        self.assertTrue(c.startswith(b.rstrip("\n")))
        self.assertIn("amount / rates[S] * rates[D]", c)
        for leak in ("accounts.py", "transfer.py", "fees.py", "audit.py", "rates.py", "line 17", "inverted", "off by one", "boundary"):
            self.assertNotIn(leak, c)

    def test_every_defect_contradicts_authorized_information(self):
        spec = importlib.util.spec_from_file_location("fx_c", C / "diff-review-c" / "fixture.py")
        fx = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fx)
        h, prompt = fx.HEAD_FILES, (C / "diff-review-c" / "prompt.txt").read_text()
        # (head code with the defect, authorized statement the code contradicts)
        pairs = [(h["ledger/accounts.py"], "if amount < self.balance:", "a withdrawal larger than the balance is refused"),
                 (h["ledger/transfer.py"], "    src.withdraw(amount)\n    if dst is src:", "either both balances change or neither"),
                 (h["ledger/fees.py"], "if amount > threshold:", "highest tier whose threshold the amount reaches"),
                 (h["ledger/rates.py"], "amount * table[src] / table[dst]", "amount / rates[S] * rates[D]"),
                 (h["ledger/audit.py"], "entries[-count:-1]", "def last(entries, count=10)")]
        for text, code, authority in pairs:
            self.assertIn(code, text)
            self.assertTrue(authority in text or authority in prompt, authority)
        d = tempfile.mkdtemp()
        fx.build(d)
        diff = subprocess.run(["git", "diff", "review-base", "review-head"], cwd=d, capture_output=True, text=True).stdout
        for authority in ("a withdrawal larger than the balance is refused", "either both balances change or neither", "highest tier whose threshold the amount reaches"):
            self.assertIn(authority, diff)   # the authority itself is part of the reviewed diff


if __name__ == "__main__":
    unittest.main()
