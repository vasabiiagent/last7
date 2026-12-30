from dataclasses import replace
from pathlib import Path
import os
import subprocess
from unittest import skipUnless

from last7 import reduce
from last7.code.delivery import (
    DeliveryPolicy, Execution, ExecutionReceipt, approve_candidate, check_delivery,
)
from tests.helpers import TempDirCase


class DeliveryContractTests(TempDirCase):
    @skipUnless(os.name == "posix", "POSIX process and private spill fixture")
    def test_authoritative_process_result_and_fail_closed_recheck(self):
        root = self.root.resolve()
        command = "/usr/bin/printf fixture"
        identity = Execution("claude", "fixture", root, "session", "tool", command)
        result = subprocess.run(command.split(), capture_output=True, check=True)
        receipt = ExecutionReceipt.from_completed(identity, result)
        self.assertEqual(receipt.status, 0)
        self.assertTrue(receipt.matches(identity, b"fixture", b""))

        path = reduce._spill(root, "fixture", 0)
        boundary = "bash_post_tool_use"
        candidate = approve_candidate(receipt, boundary, "candidate", path)
        allowed = DeliveryPolicy("replace", frozenset({("claude", "fixture", boundary)}))

        def check(proposal=candidate, policy=allowed):
            return check_delivery(proposal, receipt, identity, b"fixture", b"", policy)

        reason, recovery_ns = check()
        self.assertIsNone(reason)
        self.assertIsInstance(recovery_ns, int)
        self.assertEqual(check(policy=DeliveryPolicy())[0], "replacement_disabled")
        self.assertEqual(check(policy=replace(allowed, mode="observe"))[0], "replacement_disabled")
        self.assertEqual(check(replace(candidate, stdout="substituted"))[0], "candidate_mismatch")
        self.assertEqual(check(replace(candidate, recovery=Path("/unknown")))[0], "recovery_unverified")
        path.write_bytes(b"altered")
        self.assertEqual(check()[0], "recovery_unverified")

    def test_wrong_executable_or_ambiguous_completion_cannot_issue_receipt(self):
        identity = Execution("claude", "fixture", self.root, "session", "tool", "python -m unittest")
        for result in (
            subprocess.CompletedProcess(["python", "-m", "other"], 0, b"OK", b""),
            subprocess.CompletedProcess(["python", "-m", "unittest"], True, b"OK", b""),
            subprocess.CompletedProcess(["python", "-m", "unittest"], 0, b"OK", None),
        ):
            with self.assertRaises(ValueError):
                ExecutionReceipt.from_completed(identity, result)
