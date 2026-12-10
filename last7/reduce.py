"""Reversible reduction of large successful Bash output (experimental, opt-in).

A bounded preview, never lossless compression: the caller must keep the full text recoverable.
"""
import re

HEAD, TAIL = 900, 700
_DIAG = re.compile(
    r"error|fail|fatal|panic|traceback|exception|assert|warn|denied|forbidden|refused|timed? ?out|"
    r"deprecat|vulnerab|secret|token|passed|skipped|\bexit\b|\d+ (?:tests?|errors?|files?)|^\s*(?:E|F)\s", re.I)


def reduce(text, ref, limit=4000):
    """Return the model-facing view of `text`, or None to leave it untouched."""
    if len(text) <= limit or "\x00" in text[:4096]:
        return None
    ls = text.split("\n")
    n, keep, used = len(ls), set(), 0
    for rng in (range(n), range(n - 1, -1, -1)):
        used = 0
        for i in rng:
            used += len(ls[i]) + 1
            if used > (HEAD if rng[0] == 0 else TAIL) and i not in keep:
                break
            keep.add(i)
    keep.update([i for i in range(n) if ls[i].strip()][-3:])  # the final summary lines, whatever their length
    for i, l in enumerate(ls):
        if i not in keep and _DIAG.search(l):
            keep.add(i)
    out, prev = [], -1
    for i in sorted(keep):
        if i != prev + 1:
            out.append("[... %d lines omitted ...]" % (i - prev - 1))
        out.append(ls[i])
        prev = i
    if prev != n - 1:
        out.append("[... %d lines omitted ...]" % (n - 1 - prev))
    if sum(len(x) for x in out) > len(text) // 2:
        return None  # not worth hiding anything
    out.append("[LAST7 reduced successful output: %d of %d chars shown, %d of %d lines. Full output: %s]"
               % (sum(len(x) for x in out), len(text), len(keep), n, ref))
    return "\n".join(out)


# ---- PostToolUse hook entry (experimental, opt-in via `guard install --reduce`) ----
import hashlib
import json
import os
import time
from pathlib import Path

from . import store

KILL_ENV, KILL_FILE = "LAST7_NO_REDUCE", "reduce.off"  # env var, or an empty file in .last7/runtime/
MIN_CHARS = 8000              # adaptive floor: never touch output the model can cheaply hold
MAX_SPILL_FILE = 5 * 1024 * 1024
MAX_SPILL_DIR = 20 * 1024 * 1024
SPILL_TTL_S = 7 * 86400
_SCHEMA = {"stdout", "stderr", "interrupted", "isImage", "noOutputExpected", "returnCodeInterpretation",
           "backgroundTaskId", "persistedOutputPath", "persistedOutputSize", "dangerouslyDisableSandbox",
           "backgroundedByUser", "assistantAutoBackgrounded"}


def _foreign_rewriter_possible(root):
    """True when any non-LAST7 PostToolUse hook could apply to Bash: we cannot prove it won't rewrite output."""
    from .guard import OWNED_RE
    home = Path(os.path.expanduser("~")) / ".claude"
    for f in (home / "settings.json", root / ".claude" / "settings.json", root / ".claude" / "settings.local.json"):
        try:
            data = json.loads(f.read_text())
        except OSError:
            continue
        except ValueError:
            return True  # unreadable configuration: uncertain
        groups = (data.get("hooks") or {}).get("PostToolUse", []) if isinstance(data, dict) else []
        if not isinstance(groups, list):
            return True
        for g in groups:
            if not isinstance(g, dict):
                return True
            m = g.get("matcher", "*")
            if m not in ("", "*") and "Bash" not in str(m):
                continue
            for h in g.get("hooks", []) or []:
                if not (isinstance(h, dict) and isinstance(h.get("command"), str) and OWNED_RE.fullmatch(h["command"])):
                    return True
    return False


def _structured(text):
    s = text.lstrip()
    if s[:1] in ("{", "["):
        try:
            json.loads(s)
            return True
        except ValueError:
            pass
    return False


def _spill(root, text, now):
    d = store._make(root, "spill")
    data = text.encode("utf-8", "surrogateescape")
    if len(data) > MAX_SPILL_FILE:
        return None
    total = 0
    for f in d.iterdir():
        try:
            st = f.stat()
        except OSError:
            continue
        if now - st.st_mtime > SPILL_TTL_S:
            f.unlink(missing_ok=True)
        else:
            total += st.st_size
    if total + len(data) > MAX_SPILL_DIR:
        return None
    path = d / (hashlib.sha256(data).hexdigest()[:24] + ".txt")
    if not path.exists() or path.stat().st_size != len(data):
        store.atomic_write(path, text, 0o600)
    return path if path.stat().st_size == len(data) else None


def post(payload, root, now=None):
    """Hook output dict rewriting a large, successful, plain-text Bash result, or None (fail open)."""
    try:
        if os.environ.get(KILL_ENV) or store.runtime_dir(root, KILL_FILE).exists():
            return None
        resp = payload.get("tool_response")
        if payload.get("tool_name") != "Bash" or not isinstance(resp, dict) or not set(resp) <= _SCHEMA:
            return None
        text = resp.get("stdout")
        if (not isinstance(text, str) or len(text) < MIN_CHARS or resp.get("interrupted") or resp.get("isImage")
                or resp.get("persistedOutputPath") or _structured(text)):
            return None
        if sum(c < " " and c not in "\n\r\t\x1b" for c in text[:2000]) > 20:
            return None  # binary-like
        if _foreign_rewriter_possible(root):
            return None
        if reduce(text, "", 0) is None:
            return None
        path = _spill(root, text, time.time() if now is None else now)
        view = path and reduce(text, str(path), 0)
        if not view:
            return None
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": {**resp, "stdout": view}}}
    except Exception:  # noqa: BLE001 - fail open
        return None
