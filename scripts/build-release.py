"""Build pure-Python release artifacts with canonical archive metadata.

Build in an isolated checkout with the pinned setuptools version and
SOURCE_DATE_EPOCH. The wheel is built from the canonical source distribution.
"""
from __future__ import annotations

import argparse
import gzip
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile


def backend(hook: str, source: Path, output: Path) -> Path:
    code = "import sys; from setuptools import build_meta; print(getattr(build_meta, sys.argv[1])(sys.argv[2]))"
    result = subprocess.check_output(
        [sys.executable, "-I", "-c", code, hook, str(output)],
        cwd=source, text=True,
    )
    return output / result.splitlines()[-1]


def canonical_sdist(source: Path, output: Path, epoch: int) -> None:
    with tarfile.open(source, "r:gz") as original, output.open("xb") as stream:
        # Stored compression avoids platform-dependent compression choices.
        with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=epoch,
                           compresslevel=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as release:
                seen = set()
                for entry in sorted(original, key=lambda member: member.name):
                    path = PurePosixPath(entry.name)
                    if (path.is_absolute() or ".." in path.parts or path in seen
                            or not (entry.isfile() or entry.isdir())):
                        raise ValueError(f"Unexpected source archive entry: {entry.name}")
                    seen.add(path)
                    item = tarfile.TarInfo(entry.name)
                    item.type, item.size, item.mtime = entry.type, entry.size, epoch
                    item.mode = 0o755 if entry.isdir() or entry.mode & 0o111 else 0o644
                    if entry.isfile():
                        with original.extractfile(entry) as data:
                            release.addfile(item, data)
                    else:
                        release.addfile(item)


def canonical_wheel(source: Path, output: Path, epoch: int) -> None:
    stamp = time.gmtime(epoch)[:6]
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(output, "x") as release:
        for entry in sorted(original.infolist(), key=lambda item: item.filename):
            item = zipfile.ZipInfo(entry.filename, stamp)
            mode = (entry.external_attr >> 16) & 0o111
            item.create_system = 3  # Normalize ZIP host to Unix.
            item.external_attr = ((0o40755 if entry.is_dir() else 0o100644 | mode) << 16)
            item.compress_type = zipfile.ZIP_STORED
            release.writestr(item, original.read(entry))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    epoch = int(os.environ["SOURCE_DATE_EPOCH"])

    with tempfile.TemporaryDirectory(prefix="last7-build-") as work:
        scratch = Path(work)
        raw = backend("build_sdist", Path.cwd(), scratch)
        sdist = output / raw.name
        canonical_sdist(raw, sdist, epoch)
        extracted = scratch / "source"
        with tarfile.open(sdist) as archive:
            archive.extractall(extracted, filter="data")
        (source,) = extracted.iterdir()
        raw = backend("build_wheel", source, scratch)
        wheel = output / raw.name
        canonical_wheel(raw, wheel, epoch)

    print(sdist)
    print(wheel)


if __name__ == "__main__":
    main()
