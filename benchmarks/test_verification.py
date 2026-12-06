import json
import tempfile
import unittest
from pathlib import Path

from benchmarks import delivery, recovery
from tests.helpers import needs_git


def stream(adv=True, quote=True):
    hook = {"type": "system", "subtype": "hook_response",
            "output": json.dumps({"hookSpecificOutput": {"additionalContext": "LAST7 advisory (REUSE_SUGGESTED): x"}})}
    res = {"type": "result", "result": "REUSE_SUGGESTED" if quote else "NONE"}
    return [json.dumps(e) for e in ([hook] if adv else []) + [res]]


class DeliveryTests(unittest.TestCase):
    def test_verdicts(self):
        self.assertEqual(delivery.parse(stream(False))["verdict"], "NOT_EMITTED")
        self.assertEqual(delivery.parse(stream(True, False))["verdict"], "EMITTED")
        self.assertEqual(delivery.parse(stream(True, True))["verdict"], "DELIVERED_TO_MODEL")

    def test_live_requires_authorization(self):
        self.assertEqual(delivery.main([]), 2)


@needs_git
class RecoveryTests(unittest.TestCase):
    def test_starter_fails_reference_passes_and_arms_identical_code(self):
        with tempfile.TemporaryDirectory() as t:
            recovery.main(["prepare", t])
            a1, a2 = Path(t, "A1"), Path(t, "A2")
            self.assertEqual((a1 / "slug.py").read_text(), (a2 / "slug.py").read_text())
            self.assertFalse(recovery.accept(a1))
            self.assertTrue((a1 / "NOTES.md").exists() and not (a2 / "NOTES.md").exists())
            (a1 / "slug.py").write_text(recovery.REFERENCE)
            self.assertTrue(recovery.accept(a1))
            self.assertFalse(recovery.accept(a2))


if __name__ == "__main__":
    unittest.main()
