"""Mission 14.1.2.2: a dedicated, read-only LAST7 runtime outside the protected repository (no build backend, no network, no dependency).

The wheel layout of this project is exactly `last7/*.py` + `last7/support_config.json` (pyproject: packages=["last7"], package-data). `build`
copies those files into DEST/last7, writes MANIFEST.json (sha256 per file, version, source git commit) and makes the tree read-only.
`verify` re-hashes the tree against the manifest AND against the current source. The wrapper imports from here via PYTHONPATH (launcher()).

  python3 -m benchmarks.gateway_runtime build DEST
  python3 -m benchmarks.gateway_runtime verify DEST
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "last7"


def _files():
    return sorted([*SRC.glob("*.py"), SRC / "support_config.json"], key=lambda p: p.name)


def _hash(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build(dest):
    dest = Path(dest).resolve()
    if dest.exists():
        raise SystemExit("destination exists; runtimes are immutable, use a new directory")
    pkg = dest / "last7"
    pkg.mkdir(parents=True)
    for f in _files():
        shutil.copyfile(f, pkg / f.name)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=SRC.parent, capture_output=True, text=True).stdout.strip()
    version = next(l for l in (SRC / "__init__.py").read_text().splitlines() if l.startswith("__version__")).split('"')[1]
    (dest / "MANIFEST.json").write_text(json.dumps({"version": version, "source_commit": commit, "files": {f.name: _hash(pkg / f.name) for f in _files()}}, indent=1))
    for p in [*pkg.iterdir(), pkg, dest / "MANIFEST.json", dest]:
        p.chmod(p.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    return verify(dest)


def verify(dest):
    """Raises AssertionError on any mismatch; returns the identity record."""
    dest = Path(dest).resolve()
    m = json.loads((dest / "MANIFEST.json").read_text())
    pkg = dest / "last7"
    assert {p.name for p in pkg.iterdir() if p.name != "__pycache__"} == set(m["files"]), "file set differs from the manifest"
    for name, h in m["files"].items():
        assert _hash(pkg / name) == h, f"{name} differs from the manifest"
        assert _hash(SRC / name) == h, f"{name} differs from the current source"
    assert not any(os.access(p, os.W_OK) for p in [dest, pkg, *pkg.iterdir()]), "runtime is writable"
    imp = subprocess.run([sys.executable, "-c", "import last7,sys;print(last7.__file__, last7.__version__)"], cwd="/", capture_output=True, text=True,
                         env={"PATH": os.environ["PATH"], "PYTHONPATH": str(dest), "PYTHONDONTWRITEBYTECODE": "1"})
    assert imp.stdout.split()[0] == str(pkg / "__init__.py") and imp.stdout.split()[1] == m["version"], "imported package is not the runtime copy"
    return {"dest": str(dest), "version": m["version"], "source_commit": m["source_commit"], "files": len(m["files"]), "manifest_sha256": _hash(dest / "MANIFEST.json")}


if __name__ == "__main__":
    print(json.dumps({"build": build, "verify": verify}[sys.argv[1]](sys.argv[2]), indent=1))
