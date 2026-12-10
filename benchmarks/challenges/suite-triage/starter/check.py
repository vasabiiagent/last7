"""Project test runner: prints the full verbose report to stdout and exits non-zero on failure."""
import sys
import unittest

result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(unittest.defaultTestLoader.discover("."))
sys.exit(0 if result.wasSuccessful() else 1)
