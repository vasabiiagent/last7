"""Pre-execution gateway (experimental, opt-in): optimize large output of a few strictly recognized read-only commands BEFORE the host persists it.

A PreToolUse hook rewrites one recognized, authorized Bash command to `<launcher> guard exec -- <original tokens>`. The host then runs that
wrapper inside its own sandbox and permission system. The wrapper re-validates the tokens, runs the original argv exactly once (no shell),
forwards signals, keeps the exit status, spills the exact stdout to the owner-only spill store and prints a reduced view. Anything else is
left unchanged: unsupported syntax, uncertain permissions, other rewriting hooks, kill switch, background or unsandboxed requests.
"""
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import reduce, store

KILL_ENV, KILL_FILE, ACTIVE_ENV = "LAST7_NO_GATEWAY", "gateway.off", "LAST7_GATEWAY_ACTIVE"
MAX_CAPTURE = 64 * 1024 * 1024   # beyond this the stream is passed through raw (nothing is dropped)
_CMD = re.compile(r"[A-Za-z0-9_./:@=+,^~ -]{1,400}")
_TOKEN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./:@=+,^~-]*")
_DOTDOT = re.compile(r"(^|/)\.\.(/|$)")
_GIT_OPTS = {"diff": {"--stat", "--name-only", "--name-status", "--cached", "--staged", "--shortstat", "--numstat", "--no-color", "--no-renames", "--patch", "-p", "--minimal"},
             "log": {"--stat", "--oneline", "--name-only", "--name-status", "--no-color", "--shortstat", "--numstat", "--patch", "-p"}}
_GIT_NUM = {"diff": re.compile(r"-U\d{1,3}|--unified=\d{1,3}"), "log": re.compile(r"-\d{1,4}|--max-count=\d{1,4}")}
_PYTEST_OPTS = {"-v", "-vv", "-q", "-x", "--no-header", "-s"}
_PYTEST_TB = re.compile(r"--tb=(?:short|long|line|no|auto|native)")


def parse(command):
    """argv list for a strictly recognized command, else None. No quoting, no shell syntax, single spaces only."""
    if not isinstance(command, str) or not _CMD.fullmatch(command):
        return None
    t = command.split(" ")
    if "" in t:
        return None
    if t[0] == "git" and len(t) > 1 and t[1] in _GIT_OPTS:
        sub, rest, paths = t[1], t[2:], False
        for tok in rest:
            if paths or (not tok.startswith("-")):
                if tok == "--" and not paths:
                    paths = True
                    continue
                if not _TOKEN.fullmatch(tok) or _DOTDOT.search(tok):
                    return None
            elif tok == "--":
                paths = True
            elif tok not in _GIT_OPTS[sub] and not _GIT_NUM[sub].fullmatch(tok):
                return None
        return t
    head = t[:3] if t[:3] == ["python3", "-m", "pytest"] else t[:1] if t[0] == "pytest" else None
    if head:
        for tok in t[len(head):]:
            if tok.startswith("-"):
                if tok not in _PYTEST_OPTS and not _PYTEST_TB.fullmatch(tok):
                    return None
            elif not _TOKEN.fullmatch(tok) or _DOTDOT.search(tok):
                return None
        return t
    return None


def launcher():
    f = Path(__file__).resolve().parent.parent
    pre = "" if "-packages" in str(f) else f"env PYTHONPATH={shlex.quote(str(f))} "
    return f"{pre}{shlex.quote(sys.executable)} -m last7 guard exec --"


def _bash_rules(data, key):
    perms = data.get("permissions") if isinstance(data, dict) else None
    rules = perms.get(key, []) if isinstance(perms, dict) else []
    return [r for r in rules if isinstance(r, str) and (r == "Bash" or r.startswith("Bash("))] if isinstance(rules, list) else None


def _match(rule, command, *, conservative):
    if rule == "Bash":
        return True
    p = rule[5:-1] if rule.endswith(")") else rule[5:]
    if p.endswith((":*", " *")):
        base = p[:-2]
        return command == base or command.startswith(base + " ")
    if "*" in p:
        return conservative and p.split(" ")[0] == command.split(" ")[0]
    return p == command


def _permissions(root, command):
    """True only when an allow rule for the ORIGINAL command is visible, no deny/ask rule could match it, and every settings file was readable."""
    files = (Path(os.path.expanduser("~")) / ".claude" / "settings.json", root / ".claude" / "settings.json", root / ".claude" / "settings.local.json")
    allowed = False
    for f in files:
        try:
            data = json.loads(f.read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            return False
        allow, deny, ask = (_bash_rules(data, k) for k in ("allow", "deny", "ask"))
        if allow is None or deny is None or ask is None:
            return False
        if any(_match(r, command, conservative=True) for r in (*deny, *ask)):
            return False
        allowed = allowed or any(_match(r, command, conservative=False) for r in allow)
    return allowed


def _foreign_pre_hook(root):
    from .guard import OWNED_RE
    for f in (Path(os.path.expanduser("~")) / ".claude" / "settings.json", root / ".claude" / "settings.json", root / ".claude" / "settings.local.json"):
        try:
            data = json.loads(f.read_text())
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            return True
        groups = (data.get("hooks") or {}).get("PreToolUse", []) if isinstance(data, dict) else []
        if not isinstance(groups, list):
            return True
        for g in groups:
            if not isinstance(g, dict):
                return True
            if g.get("matcher", "*") not in ("", "*") and "Bash" not in str(g.get("matcher")):
                continue
            for h in g.get("hooks", []) or []:
                if not (isinstance(h, dict) and isinstance(h.get("command"), str) and OWNED_RE.fullmatch(h["command"])):
                    return True
    return False


def disabled(root):
    return bool(os.environ.get(KILL_ENV) or os.environ.get(ACTIVE_ENV) or store.runtime_dir(root, KILL_FILE).exists())


def rewrite(payload, root):
    """PreToolUse output dict with updatedInput, or None (leave the command unchanged). Grants no permission."""
    try:
        ti = payload.get("tool_input")
        if payload.get("tool_name") != "Bash" or not isinstance(ti, dict) or not isinstance(ti.get("command"), str) or disabled(root):
            return None
        if ti.get("run_in_background") or ti.get("dangerouslyDisableSandbox") or payload.get("permission_mode") in ("bypassPermissions", "dontAsk"):
            return None
        if not parse(ti["command"]) or not _permissions(root, ti["command"]) or _foreign_pre_hook(root) or reduce._foreign_rewriter_possible(root):
            return None
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": {**ti, "command": f"{launcher()} {ti['command']}"}}}
    except Exception:  # noqa: BLE001 - fail open: the original command runs unchanged
        return None


def _pump(fd, out, buf, st):
    while True:
        chunk = os.read(fd, 65536)
        if not chunk:
            return
        if st["over"]:
            out.write(chunk)
            out.flush()
            continue
        buf.append(chunk)
        st["n"] += len(chunk)
        if st["n"] > MAX_CAPTURE:
            st["over"] = True
            out.write(b"".join(buf))
            out.flush()
            buf.clear()


def run(tokens, out=None, err=None, cwd=None):
    """Execute the recognized original exactly once; return its exit status. Output is reduced only when that is safe."""
    out, err = out or sys.stdout.buffer, err or sys.stderr.buffer
    command = " ".join(tokens)
    argv = parse(command)
    if not argv:
        err.write(b"last7 exec: command not recognized; nothing was run\n")
        return 2
    root = store.project_root(cwd)
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env={**os.environ, ACTIVE_ENV: "1"},
                                start_new_session=True)   # own process group: a forwarded signal reaches the whole original command
    except OSError as exc:
        err.write(f"last7 exec: {argv[0]}: {exc.strerror}\n".encode())
        return 127 if isinstance(exc, FileNotFoundError) else 126
    stop = []

    def forward(sig, _frame):
        stop.append(sig)
        try:
            os.killpg(proc.pid, sig)
        except OSError:
            pass
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, forward)
    bufs, sts = ([], []), ({"n": 0, "over": False}, {"n": 0, "over": False})
    threads = [threading.Thread(target=_pump, args=(p.fileno(), o, b, s), daemon=True) for p, o, b, s in zip((proc.stdout, proc.stderr), (out, err), bufs, sts)]
    for t in threads:
        t.start()
    rc = proc.wait()
    if stop:   # cancelled: stragglers of the original command must not keep the pipes (and the host) waiting
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    for t in threads:
        t.join()
    proc.stdout.close()
    proc.stderr.close()
    stdout, stderr = b"".join(bufs[0]), b"".join(bufs[1])
    code = 128 - rc if rc < 0 else rc
    view = None if sts[0]["over"] else _view(root, stdout, rc)
    out.write(view if view is not None else stdout)
    err.write(stderr)
    out.flush()
    err.flush()
    return code


def _view(root, raw, rc):
    """Reduced stdout bytes, or None to deliver the exact original."""
    try:
        if store.runtime_dir(root, KILL_FILE).exists() or os.environ.get(KILL_ENV):
            return None
        text = raw.decode("utf-8", "surrogateescape")
        if len(text) < reduce.MIN_CHARS or sum(c < " " and c not in "\n\r\t\x1b" for c in text[:2000]) > 20 or reduce._structured(text):
            return None
        ls = text.split("\n")
        probe = (lambda ref: reduce.reduce(text, ref, 0)) if rc == 0 else (lambda ref: reduce._structured_view(text, ls, ref) or None)
        if not probe(""):
            return None
        path = reduce._spill(root, text, time.time())
        view = path and probe(str(path))
        if not view or path.read_bytes() != raw:
            return None
        if rc:
            view = view.replace("reduced successful output", "reduced output of a command that exited %d" % rc, 1)
        return (view + ("" if view.endswith("\n") else "\n")).encode("utf-8", "surrogateescape")
    except Exception:  # noqa: BLE001 - storage or reducer failure: deliver the original
        return None


def main(argv):
    toks = argv[1:] if argv[:1] == ["--"] else argv
    return run(toks, cwd=os.getcwd())
