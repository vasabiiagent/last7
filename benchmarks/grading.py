"""Verify benchmark deliverables in an operator-owned, disposable grader."""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

MAX_BYTES = 1024 * 1024
IMAGE = re.compile(r"(?:[\w./:-]+@)?sha256:[0-9a-f]{64}")
WORKER = """
import importlib, json, os, sys
os.chdir(sys.argv[1])
sys.path.insert(0, sys.argv[1])
module, name, cases = json.load(sys.stdin)
function = getattr(importlib.import_module(module), name)
print(json.dumps([function(*args) for args in cases], allow_nan=False))
"""


def backend():
    image = os.environ.get("LAST7_GRADER_IMAGE", "")
    docker = shutil.which("docker")
    if not docker or not IMAGE.fullmatch(image):
        raise ValueError("grading needs Docker and a locally available digest-pinned LAST7_GRADER_IMAGE")
    probe = subprocess.run([docker, "image", "inspect", image], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=15)
    if probe.returncode:
        raise ValueError("the grading image is unavailable locally")
    return docker, image


def workspace_file(path):
    """Read a small regular file without following a final symlink or trusting a size precheck."""
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or getattr(before, "st_file_attributes", 0) & 0x400):
        raise ValueError("invalid deliverable file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            raise ValueError("deliverable changed during open")
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("deliverable exceeds the file size limit")
    return payload


def run_worker(directory, worker, args, stdin, *, trusted_fixture=False, isolation=None):
    if trusted_fixture:
        return subprocess.run([sys.executable, "-I", "-B", "-c", worker, str(directory), *args],
                              input=stdin, capture_output=True, timeout=15,
                              env={k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR"}})
    docker, image = isolation or backend()
    name = "last7-grading-" + uuid.uuid4().hex
    try:
        return subprocess.run(
            [docker, "run", "--rm", "--name", name, "--pull", "never", "--network", "none",
             "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
             "--pids-limit", "32", "--memory", "128m", "--cpus", "1", "--log-driver", "none",
             "--user", "65534:65534", "--mount", f"type=bind,src={directory},dst=/submission,readonly",
             "--entrypoint", "python3", "-i", image, "-I", "-B", "-c", worker, "/submission", *args],
            input=stdin, capture_output=True, timeout=15,
        )
    except subprocess.TimeoutExpired:
        subprocess.run([docker, "rm", "-f", name], capture_output=True, timeout=10)
        raise


def check(work, *, files, editable, fixtures, function, cases, runtime=(), trusted_fixture=False, isolation=None):
    """Run only copied deliverables. Expected outputs and comparisons stay on the operator side."""
    try:
        if work.is_symlink() or {p.name for p in work.iterdir()} - (set(files) | set(fixtures) | set(runtime)):
            return False
        with tempfile.TemporaryDirectory(prefix="last7-grade-") as temp:
            directory = Path(temp).resolve()
            directory.chmod(0o755)
            for name, text in fixtures.items():
                if workspace_file(work / name).decode("utf-8").replace("\r\n", "\n") != text:
                    return False
            for name, original in files.items():
                content = workspace_file(work / name)
                if name not in editable and content.decode("utf-8").replace("\r\n", "\n") != original:
                    return False
                (directory / name).write_bytes(content)
            args, expected = zip(*cases)
            request = json.dumps([*function, args]).encode()
            result = run_worker(directory, WORKER, [], request, trusted_fixture=trusted_fixture,
                                isolation=isolation)
        return result.returncode == 0 and json.loads(result.stdout) == list(expected)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
