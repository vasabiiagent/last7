
# Isolation: tests feed garbage to hooks with no project; without this they bump the malformed-input counter of the checkout's own .last7
# (17 per run, which once looked like 51 real malformed inputs). Counting into any other root is unchanged.
import atexit as _atexit, shutil as _shutil, tempfile as _tempfile
from pathlib import Path as _Path
from last7 import guard as _guard
_iso = _Path(_tempfile.mkdtemp(prefix="last7-tests-")).resolve()
_atexit.register(_shutil.rmtree, _iso, True)
_real_bump, _checkout = _guard._bump_malformed, _Path(__file__).resolve().parent.parent
_guard._bump_malformed = lambda root, why="unknown": _real_bump(_iso if _Path(root).resolve() == _checkout else root, why)
