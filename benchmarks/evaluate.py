"""Operator-side unittest entry point in a separate Python process."""

import contextlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest


def main():
    acceptance = Path(sys.argv[1])
    sys.path.insert(0, str(Path.cwd()))
    spec = importlib.util.spec_from_file_location("acceptance", acceptance)
    module = importlib.util.module_from_spec(spec)
    with open(os.devnull, "w", encoding="utf-8") as sink:
        with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            spec.loader.exec_module(module)
            suite = unittest.defaultTestLoader.loadTestsFromModule(module)
            result = unittest.TextTestRunner(stream=sink).run(suite)
    print(json.dumps({
        "run": result.testsRun,
        "failed": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "passed": result.wasSuccessful() and not result.skipped,
    }))


if __name__ == "__main__":
    main()
