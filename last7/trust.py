"""User-level HMAC so repo-supplied files cannot smuggle in commands.

A key lives outside any project (``$LAST7_HOME`` or ``~/.last7/key``), so a
cloned repository cannot ship a file that verifies. Used to sign mission
test commands and the installer's previous-statusline record before LAST7
will ever run or restore them.
"""
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path


def _key_path() -> Path:
    base = os.environ.get("LAST7_HOME")
    return (Path(base) if base else Path.home() / ".last7") / "key"


def _key() -> bytes:
    path = _key_path()
    try:
        data = path.read_bytes()
        if len(data) >= 32:
            return data
    except OSError:
        pass
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    return data


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign(obj) -> str:
    return hmac.new(_key(), _canon(obj), hashlib.sha256).hexdigest()


def verify(obj, sig) -> bool:
    if not isinstance(sig, str):
        return False
    try:
        return hmac.compare_digest(sign(obj), sig)
    except OSError:
        return False
