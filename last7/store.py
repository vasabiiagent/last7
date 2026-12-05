"""Bounded, project-local runtime storage under <project>/.last7/.

Everything is plain JSON/JSONL. Each session writes its own files, so
concurrent Claude Code sessions never share a writer. Nothing here holds
prompts, source code, tool output, or full commands.
"""
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Optional

MAX_EVENTS = 1000          # events kept per session file
COMPACT_BYTES = 256 * 1024  # rewrite the file when it grows past this
MAX_SESSIONS = 40
MAX_AGE_S = 30 * 86400
READ_TAIL_BYTES = 512 * 1024
MAX_JSON_BYTES = 1024 * 1024


class StoreError(Exception):
    """Unsafe or unusable runtime directory."""


def sid_key(session_id: str) -> str:
    return hashlib.sha256(str(session_id).encode("utf-8", "replace")).hexdigest()[:16]


def _retry(fn, tries: int = 20):
    """Windows raises PermissionError for races POSIX tolerates (mkdir, open); retry briefly."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.005 * (i + 1))


def append_line(path: Path, line: str) -> None:
    """Append one line. POSIX O_APPEND is atomic; Windows is not, so guard it with a lock file."""
    data = line.encode("utf-8")
    lock = path.with_name(path.name + ".lock")
    held = False
    if os.name == "nt":
        for i in range(400):
            try:
                os.close(os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
                held = True
                break
            except OSError:
                try:
                    if time.time() - lock.stat().st_mtime > 5:
                        lock.unlink()  # stale lock from a crashed writer
                except OSError:
                    pass
                time.sleep(0.005)
    try:
        fd = _retry(lambda: os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600))
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
    finally:
        if held:
            try:
                lock.unlink()
            except OSError:
                pass


def _safe_dir(root: Path, *parts: str, create: bool = False) -> Path:
    cur = root.resolve()
    for part in (".last7", *parts):
        cur = cur / part
        if cur.is_symlink():
            raise StoreError(f"refusing symlinked directory: {cur.name}")
        if create and not cur.exists():
            _retry(lambda: cur.mkdir(mode=0o700, exist_ok=True))  # concurrent sessions may race here
        if cur.exists() and not cur.is_dir():
            raise StoreError(f"not a directory: {cur.name}")
    return cur


def runtime_dir(root: Path, sub: str = "") -> Path:
    """Existing-or-not runtime path; raises StoreError on symlinks. Does not create."""
    return _safe_dir(root, "runtime", *([sub] if sub else []))


def _make(root: Path, sub: str = "") -> Path:
    """Create (if needed) and return .last7/runtime[/sub]."""
    _safe_dir(root, "runtime", create=True)
    return _safe_dir(root, "runtime", *([sub] if sub else []), create=True)


def atomic_write(path: Path, data: str, mode: int = 0o600) -> None:
    if path.is_symlink():
        raise StoreError(f"refusing to write through symlink: {path.name}")
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        _retry(lambda: os.replace(tmp, path))
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def read_json(path: Path, default=None):
    """Load a JSON object from an untrusted file; any problem yields `default`."""
    try:
        if path.is_symlink() or path.stat().st_size > MAX_JSON_BYTES:
            return default
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data if isinstance(data, dict) else default


def salt(root: Path) -> str:
    """Per-project random salt so operation fingerprints cannot be dictionary-reversed."""
    d = _make(root)
    path = d / "salt"
    try:
        s = path.read_text(encoding="utf-8").strip()
        if len(s) == 32:
            return s
    except OSError:
        pass
    s = secrets.token_hex(16)
    try:  # first writer wins; losers read the winner's value
        fd = _retry(lambda: os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(s)
        return s
    except FileExistsError:
        pass
    for _ in range(50):
        try:
            cur = path.read_text(encoding="utf-8").strip()
            if len(cur) == 32:
                return cur
        except OSError:
            pass
        time.sleep(0.01)
    return s


def fingerprint(salt_value: str, *parts) -> str:
    h = hashlib.sha256(salt_value.encode())
    for p in parts:
        h.update(b"\0" + str(p).encode("utf-8", "replace"))
    return h.hexdigest()[:16]


def append_event(root: Path, session_id: str, event: dict) -> None:
    d = _make(root, "events")
    path = d / f"{sid_key(session_id)}.jsonl"
    if path.is_symlink():
        raise StoreError("refusing symlinked event file")
    line = json.dumps(event, separators=(",", ":")) + "\n"
    new = not path.exists()
    append_line(path, line)
    if new:
        _prune(d)
    elif path.stat().st_size > COMPACT_BYTES:
        events = read_events(path)[-MAX_EVENTS // 2:]
        atomic_write(path, "".join(json.dumps(e, separators=(",", ":")) + "\n" for e in events))


def _prune(d: Path) -> None:
    files = sorted((p for p in d.glob("*.jsonl") if not p.is_symlink()),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    cutoff = time.time() - MAX_AGE_S
    for i, p in enumerate(files):
        if i >= MAX_SESSIONS or p.stat().st_mtime < cutoff:
            try:
                p.unlink()
            except OSError:
                pass


def read_events(path: Path) -> list:
    """Parse the tail of an event file; malformed lines are skipped."""
    try:
        if path.is_symlink():
            return []
        size = path.stat().st_size
        with open(path, "rb") as fh:
            if size > READ_TAIL_BYTES:
                fh.seek(size - READ_TAIL_BYTES)
                fh.readline()  # drop the partial first line
            raw = fh.read().decode("utf-8", "replace")
    except OSError:
        return []
    out = []
    for line in raw.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and isinstance(e.get("t"), (int, float)):
            out.append(e)
    return out[-MAX_EVENTS:]


def session_events(root: Path, session_id: str) -> list:
    return read_events(runtime_dir(root, "events") / f"{sid_key(session_id)}.jsonl")


def all_events(root: Path) -> list:
    """Events from every session in this project, oldest first, tagged with `sid`."""
    try:
        d = runtime_dir(root, "events")
    except StoreError:
        return []
    out = []
    if d.is_dir():
        for p in d.glob("*.jsonl"):
            for e in read_events(p):
                e["sid"] = p.stem
                out.append(e)
    out.sort(key=lambda e: e["t"])
    return out


def sample_files(root: Path) -> list:
    try:
        d = runtime_dir(root, "usage")
    except StoreError:
        return []
    return sorted(p for p in d.glob("*.jsonl") if not p.is_symlink()) if d.is_dir() else []


def project_root(payload_cwd: Optional[str]) -> Path:
    """Project dir: $CLAUDE_PROJECT_DIR (documented), else the payload cwd, else cwd."""
    for cand in (os.environ.get("CLAUDE_PROJECT_DIR"), payload_cwd, os.getcwd()):
        if cand and isinstance(cand, str) and os.path.isdir(cand):
            return Path(cand).resolve()
    return Path(os.getcwd()).resolve()
