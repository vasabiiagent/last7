import unittest

from benchmarks import mech_gate

EXACT = ("python3 replay.py",)


def verdict(cmd):
    return mech_gate.decide({"hook_event_name": "PreToolUse", "tool_input": {"command": cmd}}, EXACT)


class Gate(unittest.TestCase):
    def test_exact_command_allowed(self):
        self.assertEqual(verdict("python3 replay.py"), "")

    def test_everything_else_rejected(self):
        for cmd in ("python3 replay.py | grep -c DIFF", "python3 replay.py > out.txt", "python3 replay.py >> out", "python3 replay.py 2>&1",
                    "python3 replay.py; echo x", "python3 replay.py && ls", "python3 replay.py || true", "python3 replay.py &",
                    "(python3 replay.py)", "$(python3 replay.py)", "`python3 replay.py`", "python3 replay.py ", " python3 replay.py",
                    "python3 replay.py\\ncat events.log", "python3 replay.py < events.log", "cat events.log", "python3 -c 'print(1)'",
                    "echo hi", "python3 replay.py --x", ""):
            self.assertIn("HARNESS-REJECT", verdict(cmd), cmd)


if __name__ == "__main__":
    unittest.main()
