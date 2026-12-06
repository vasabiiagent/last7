"""Exercise the real Docker grading path (not the trusted-fixture shortcut).

Usage: LAST7_GRADER_IMAGE=<repo>@sha256:<digest> python -m benchmarks.docker_check
"""
import sys
import tempfile
from pathlib import Path

from benchmarks import grading

SOURCE = "def f(x):\n    return x + 1\n"


def grade(expected, source=SOURCE):
    with tempfile.TemporaryDirectory(prefix="last7-docker-check-") as temp:
        work = Path(temp)
        (work / "m.py").write_text(source, encoding="utf-8")
        return grading.check(work, files={"m.py": SOURCE}, editable={"m.py"}, fixtures={},
                             function=("m", "f"), cases=[([1], expected)])


def main():
    grading.backend()
    checks = {
        "correct deliverable passes": grade(2) is True,
        "wrong expectation fails": grade(3) is False,
        "network is unavailable": grade(
            "no", "def f(x):\n    import socket\n    try:\n        socket.create_connection(('1.1.1.1', 53), 2)\n"
            "    except OSError:\n        return 'no'\n    return 'yes'\n") is True,
        "filesystem is read-only": grade(
            "ro", "def f(x):\n    try:\n        open('w.txt', 'w')\n    except OSError:\n        return 'ro'\n"
            "    return 'rw'\n") is True,
    }
    for name, passed in checks.items():
        print(("PASS " if passed else "FAIL ") + name)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
