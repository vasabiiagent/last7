"""Claude Code integration: opt-in project-local hooks + statusline.

Uses only documented surfaces: command hooks (stdin JSON, exit 0, optional
JSON stdout) and the statusLine command (stdin JSON, one line of stdout).
Hook and statusline handlers never raise, never run subprocesses, never
touch the network, and exit 0 so Claude Code is never blocked.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from . import __version__, store, trust, usage, waste
from .privacy import sanitize

OWNED_RE = re.compile(r"(?:^|[\s/\\\"'])last7(?:\.exe)?[\"']?\s+guard\s+(?:hook|statusline)\b")
# (event, matcher or None). Matcher "*" matches every tool.
HOOK_EVENTS = (("PostToolUse", "*"), ("PostToolUseFailure", "*"), ("SubagentStart", None),
               ("SessionStart", None), ("PostCompact", None))
MIN_TESTED = (2, 1, 0)
MAX_STDIN = 1024 * 1024
ALERT_COOLDOWN_S = 60
MAX_ALERTS_PER_SESSION = 5
CHECKPOINT_COOLDOWN_S = 3600
ALERT_EVENTS = {"PostToolUse", "PostToolUseFailure", "SubagentStart"}


def is_owned(command: object) -> bool:
    return isinstance(command, str) and bool(OWNED_RE.search(command))


# ---------------------------------------------------------------- runtime

def _bump_malformed(root: Path) -> None:
    try:
        path = store._make(root) / "stats.json"
        stats = store.read_json(path, {})
        n = stats.get("malformed_inputs")
        stats["malformed_inputs"] = (n if isinstance(n, int) else 0) + 1
        store.atomic_write(path, json.dumps(stats))
    except (OSError, store.StoreError):
        pass


def _norm_path(root: Path, p: str) -> str:
    try:
        q = Path(p)
        if q.is_absolute():
            try:
                return q.resolve().relative_to(root).as_posix()
            except (ValueError, OSError):
                return os.path.normpath(p)
        return os.path.normpath(p).replace("\\", "/")
    except (ValueError, OSError):
        return p


def build_event(payload: dict, root: Path, salt: str, now: float) -> Optional[dict]:
    """Reduce a hook payload to a minimal event. Content is hashed, never stored."""
    name = payload.get("hook_event_name")
    if name in ("SessionStart", "PostCompact"):
        return {"t": now, "ev": "reset", "src": sanitize(str(payload.get("source") or name))[:20]}
    if name == "SubagentStart":
        agent = sanitize(str(payload.get("agent_type") or ""))[:30]
        return {"t": now, "ev": "agent", "tool": agent, "scope": ""}
    if name not in ("PostToolUse", "PostToolUseFailure"):
        return None
    tool = payload.get("tool_name")
    if not isinstance(tool, str) or not tool:
        return None
    if name == "PostToolUseFailure" and payload.get("is_interrupt") is True:
        return None  # an abort, not a tool failure
    tin = payload.get("tool_input")
    tin = tin if isinstance(tin, dict) else {}
    agent = payload.get("agent_id")
    ev = {"t": now, "ev": "fail" if name == "PostToolUseFailure" else "tool",
          "tool": sanitize(tool)[:40], "kind": waste.kind_of(tool),
          "scope": store.sid_key(agent) if isinstance(agent, str) and agent else ""}
    kind = ev["kind"]
    if kind in ("read", "write"):
        raw = tin.get("file_path") or tin.get("notebook_path") or tin.get("path")
        if isinstance(raw, str) and raw:
            norm = _norm_path(root, raw)
            ev["tgt"] = store.fingerprint(salt, "path", norm)
            if kind == "read":
                ev["fp"] = store.fingerprint(salt, "read", norm, tin.get("offset"), tin.get("limit"))
                try:
                    st = os.stat(raw if os.path.isabs(raw) else root / raw)
                    ev["ver"] = f"{st.st_mtime_ns}:{st.st_size}"
                except OSError:
                    pass
            else:
                ev["fp"] = ev["tgt"]
        else:
            ev["kind"] = kind = "other"
    if kind == "exec":
        cmd = tin.get("command")
        ev["fp"] = store.fingerprint(salt, "exec", " ".join(cmd.split()) if isinstance(cmd, str) else "")
    elif kind in ("search", "other"):
        try:
            blob = json.dumps(tin, sort_keys=True, default=str)[:2000]
        except (TypeError, ValueError):
            blob = ""
        ev["fp"] = store.fingerprint(salt, tool, blob)
    return ev


def _alert(root: Path, sid: str, findings: list, now: float) -> Optional[str]:
    """Pick at most one new finding, honoring dedupe, cooldown and a per-session cap."""
    path = store._make(root, "state") / f"{store.sid_key(sid)}.json"
    state = store.read_json(path, {})
    seen = state.get("alerted") if isinstance(state.get("alerted"), dict) else {}
    last = state.get("last_alert_t") if isinstance(state.get("last_alert_t"), (int, float)) else 0
    if len(seen) >= MAX_ALERTS_PER_SESSION or now - last < ALERT_COOLDOWN_S:
        return None
    for f in findings:
        if f["key"] in seen:
            continue
        seen[f["key"]] = now
        store.atomic_write(path, json.dumps({"alerted": seen, "last_alert_t": now}))
        return (f"LAST7 advisory ({f['level']}): {waste.describe(f)}. "
                "Consider changing approach. Heuristic only; LAST7 takes no action.")
    return None


def handle_hook(raw: str, inject: bool = False, now: Optional[float] = None) -> str:
    """Process one hook payload. Returns stdout text ('' for none). Never raises."""
    try:
        return _handle_hook(raw, inject, time.time() if now is None else now)
    except Exception:  # noqa: BLE001 - a hook must never break the agent
        return ""


def _handle_hook(raw: str, inject: bool, now: float) -> str:
    if os.environ.get("LAST7_GUARD_ACTIVE"):
        return ""  # recursion guard
    try:
        payload = json.loads(raw[:MAX_STDIN])
    except ValueError:
        payload = None
    if not (isinstance(payload, dict) and isinstance(payload.get("session_id"), str)
            and isinstance(payload.get("hook_event_name"), str)):
        _bump_malformed(store.project_root(None))
        return ""
    cwd = payload.get("cwd")
    root = store.project_root(cwd if isinstance(cwd, str) else None)
    ev = build_event(payload, root, store.salt(root), now)
    if ev is None:
        return ""
    sid = payload["session_id"]
    store.append_event(root, sid, ev)
    if payload["hook_event_name"] not in ALERT_EVENTS:
        return ""
    msg = _alert(root, sid, waste.analyze(store.session_events(root, sid)), now)
    if not msg:
        return ""
    out = {"systemMessage": msg}
    if inject:
        out["hookSpecificOutput"] = {"hookEventName": payload["hook_event_name"],
                                     "additionalContext": msg}
    return json.dumps(out)


def handle_statusline(raw: str, checkpoint_at: Optional[float] = None,
                      now: Optional[float] = None) -> str:
    try:
        return _handle_statusline(raw, checkpoint_at, time.time() if now is None else now)
    except Exception:  # noqa: BLE001
        return "LAST7 (unavailable)"


def _handle_statusline(raw: str, checkpoint_at: Optional[float], now: float) -> str:
    try:
        payload = json.loads(raw[:MAX_STDIN])
    except ValueError:
        payload = None
    m = usage.parse_statusline(payload, now)
    if m is None:
        _bump_malformed(store.project_root(None))
        return "LAST7 (no data)"
    ws = payload.get("workspace") if isinstance(payload.get("workspace"), dict) else {}
    root = store.project_root(ws.get("project_dir") or payload.get("cwd"))
    usage.record(root, m)
    if checkpoint_at is not None:
        maybe_checkpoint(root, m, checkpoint_at, now)
    return usage.statusline_text(m, now)


def maybe_checkpoint(root: Path, m: dict, threshold: float, now: float) -> Optional[str]:
    """One local checkpoint per (window, reset, threshold); cooldown applies. Metadata only."""
    from . import checkpoint, git, scanner  # local import keeps the hook path light
    path = store._make(root) / "autockpt.json"
    state = store.read_json(path, {})
    done = state.get("done") if isinstance(state.get("done"), dict) else {}
    last = state.get("last_t") if isinstance(state.get("last_t"), (int, float)) else 0
    if now - last < CHECKPOINT_COOLDOWN_S:
        return None
    for name in ("five_hour", "seven_day"):
        w = m.get(name)
        if usage.window_state(w, m["t"], now) != "fresh" or w["used_pct"] < threshold:
            continue
        key = f"{name}:{w['resets_at']}:{threshold:g}"
        if key in done:
            continue
        done[key] = now  # mark first so a failure can never loop
        store.atomic_write(path, json.dumps({"done": dict(list(done.items())[-20:]), "last_t": now}))
        label = "5-hour" if name == "five_hour" else "7-day"
        cp = checkpoint.create(
            root, scanner.scan(root), git.collect(root),
            goal=f"Automatic checkpoint: measured {label} usage reached {w['used_pct']:.0f}% "
                 f"(threshold {threshold:g}%)",
            nexts=["Run `last7 resume` in the next session; verify git status first."])
        return cp.stem
    return None


# ---------------------------------------------------------------- install

def claude_version() -> tuple:
    """(path or None, version tuple or None) from the documented `claude --version`."""
    exe = shutil.which("claude")
    if not exe:
        return None, None
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return exe, None
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", out or "")
    return exe, tuple(int(x) for x in m.groups()) if m else None


def _command(sub: str, extra: str = "") -> str:
    base = "last7" if shutil.which("last7") else f'"{sys.executable.replace(chr(92), "/")}" -m last7'
    return f"{base} guard {sub}{(' ' + extra) if extra else ''}"


def settings_path(root: Path, shared: bool) -> Path:
    return root / ".claude" / ("settings.json" if shared else "settings.local.json")


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    if path.is_symlink():
        raise ValueError(f"refusing symlinked settings file: {path.name}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot parse {path.name} as JSON ({type(exc).__name__}); not modifying it")
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} is not a JSON object; not modifying it")
    return data


def find_statuslines(root: Path) -> list:
    """Read-only look at every settings scope: [(scope, value, owned)]."""
    out = []
    for scope, p in (("user", Path.home() / ".claude" / "settings.json"),
                     ("project", root / ".claude" / "settings.json"),
                     ("local", root / ".claude" / "settings.local.json")):
        try:
            data = _load(p)
        except (ValueError, RuntimeError):
            continue
        sl = data.get("statusLine")
        if sl:
            out.append((scope, sl, is_owned(sl.get("command") if isinstance(sl, dict) else None)))
    return out


def strip_owned(settings: dict, drop_empty: bool = True) -> int:
    """Remove LAST7-owned hook handlers (and groups they leave empty). Returns count.

    drop_empty=False keeps now-empty event lists so a re-plan preserves key order.
    """
    removed = 0
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return 0
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        keep = []
        for g in groups:
            hs = g.get("hooks") if isinstance(g, dict) else None
            if not isinstance(hs, list):
                keep.append(g)
                continue
            mine = [h for h in hs if isinstance(h, dict) and is_owned(h.get("command"))]
            removed += len(mine)
            rest = [h for h in hs if h not in mine]
            if rest or not mine:
                g = dict(g, hooks=rest) if mine else g
                keep.append(g)
        if keep or not drop_empty:
            hooks[event] = keep
        else:
            del hooks[event]
    if drop_empty and not hooks:
        del settings["hooks"]
    return removed


def plan_install(root: Path, shared: bool = False, replace_statusline: bool = False,
                 checkpoint_at: Optional[float] = None, inject: bool = False) -> dict:
    path = settings_path(root, shared)
    if (root / ".claude").is_symlink():
        raise ValueError("refusing symlinked .claude directory")
    old = _load(path)
    new = json.loads(json.dumps(old))
    strip_owned(new, drop_empty=False)
    hooks = new.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("existing 'hooks' is not an object; not modifying it")
    for event, matcher in HOOK_EVENTS:
        handler = {"type": "command", "command": _command("hook", "--inject-context" if inject else ""),
                   "timeout": 10}
        group = {"hooks": [handler]}
        if matcher:
            group = {"matcher": matcher, **group}
        hooks.setdefault(event, []).append(group)

    notes, action = [], "install"
    others = [(s, v) for s, v, owned in find_statuslines(root) if not owned]
    here = old.get("statusLine")
    here_owned = isinstance(here, dict) and is_owned(here.get("command"))
    prev = None
    if others and not here_owned:
        scopes = ", ".join(s for s, _ in others)
        if replace_statusline:
            action = "replace"
            if isinstance(here, dict):
                prev = here
            notes.append(("warn", f"replacing existing statusLine ({scopes} scope) for this project only; "
                                  "global settings are not modified"))
        else:
            action = "skip-conflict"
            notes.append(("warn", f"existing statusLine found ({scopes} scope); left untouched. "
                                  "Usage readings need the statusline: re-run with --replace-statusline "
                                  "to approve replacement"))
    if shared and not shutil.which("last7"):
        notes.append(("warn", "`last7` is not on PATH, so the hook command embeds this machine's Python path; "
                              "install LAST7 (pip) before committing a shared settings file"))
    if action != "skip-conflict":
        extra = f"--checkpoint-at {checkpoint_at:g}" if checkpoint_at is not None else ""
        new["statusLine"] = {"type": "command", "command": _command("statusline", extra)}
    cur = f"{json.dumps(old, indent=2)}\n" if old else ""
    return {"path": path, "old_text": cur, "new_text": json.dumps(new, indent=2) + "\n",
            "created": not path.exists(), "action": action, "notes": notes, "previous_statusline": prev}


def diff_text(plan: dict, root: Path) -> str:
    rel = plan["path"].relative_to(root).as_posix()
    return "".join(difflib.unified_diff(
        plan["old_text"].splitlines(True), plan["new_text"].splitlines(True),
        fromfile=f"a/{rel}", tofile=f"b/{rel}"))


def apply_install(root: Path, plan: dict) -> Optional[Path]:
    """Back up, write atomically, and record a manifest. Returns the backup path (or None)."""
    path = plan["path"]
    backup = None
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        bdir = store._safe_dir(root, "backups", create=True)
        backup = bdir / f"{path.name}.{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.bak"
        shutil.copy2(path, backup)
        os.chmod(backup, 0o600)
    store.atomic_write(path, plan["new_text"], mode=0o644)
    rec = {"settings_file": path.relative_to(root).as_posix(),
           "previous_statusline": plan.get("previous_statusline")}
    manifest = {"schema": "last7.guard", "version": __version__, "created_file": plan["created"],
                "installed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                **rec, "sig": trust.sign(rec)}
    store.atomic_write(store._safe_dir(root, create=True) / "guard.json",
                       json.dumps(manifest, indent=2) + "\n")
    return backup


def uninstall(root: Path, purge_runtime: bool = False) -> list:
    """Remove only LAST7-owned entries. Returns [(level, message)]."""
    msgs = []
    mpath = root / ".last7" / "guard.json"
    manifest = store.read_json(mpath, {})
    candidates = []
    for shared in (False, True):
        p = settings_path(root, shared)
        if p.exists():
            candidates.append(p)
    changed = False
    for p in candidates:
        try:
            data = _load(p)
        except ValueError as exc:
            msgs.append(("warn", str(exc)))
            continue
        n = strip_owned(data)
        sl = data.get("statusLine")
        if isinstance(sl, dict) and is_owned(sl.get("command")):
            del data["statusLine"]
            n += 1
            prev = manifest.get("previous_statusline")
            rec = {"settings_file": manifest.get("settings_file"), "previous_statusline": prev}
            if (prev and manifest.get("settings_file") == p.relative_to(root).as_posix()
                    and trust.verify(rec, manifest.get("sig"))):
                data["statusLine"] = prev
                msgs.append(("ok", "restored your previous statusLine (signature verified)"))
            elif prev:
                msgs.append(("warn", "previous statusLine not restored: record is not signed by this "
                                     "user; see .last7/backups/ for the original file"))
        if n:
            changed = True
            if not data and manifest.get("created_file") and \
                    manifest.get("settings_file") == p.relative_to(root).as_posix():
                p.unlink()
                msgs.append(("ok", f"removed {n} LAST7 entr{'y' if n == 1 else 'ies'} and the file LAST7 created: "
                                   f"{p.relative_to(root).as_posix()}"))
            else:
                store.atomic_write(p, json.dumps(data, indent=2) + "\n", mode=0o644)
                msgs.append(("ok", f"removed {n} LAST7 entr{'y' if n == 1 else 'ies'} from "
                                   f"{p.relative_to(root).as_posix()}"))
    if not changed:
        msgs.append(("skip", "no LAST7-owned entries found; nothing changed"))
    if mpath.exists() and not mpath.is_symlink():
        mpath.unlink()
    if purge_runtime:
        rt = root / ".last7" / "runtime"
        if rt.is_dir() and not rt.is_symlink():
            shutil.rmtree(rt)
            msgs.append(("ok", "deleted local runtime data (.last7/runtime)"))
    return msgs


def status(root: Path) -> list:
    """Report installation + runtime state. [(level, message)]."""
    out = []
    exe, ver = claude_version()
    if not exe:
        out.append(("warn", "Claude Code not found on PATH; config is inert until it is installed"))
    elif ver is None:
        out.append(("warn", "could not determine the Claude Code version"))
    elif ver < MIN_TESTED:
        out.append(("warn", f"Claude Code {'.'.join(map(str, ver))} is older than the tested "
                            f"{'.'.join(map(str, MIN_TESTED))}: some hook events or statusline fields "
                            "may be missing; LAST7 treats missing data as unknown"))
    else:
        out.append(("ok", f"Claude Code {'.'.join(map(str, ver))}"))
    found = {}
    for shared in (False, True):
        p = settings_path(root, shared)
        try:
            data = _load(p)
        except ValueError as exc:
            out.append(("warn", str(exc)))
            continue
        for event, groups in (data.get("hooks") or {}).items() if isinstance(data.get("hooks"), dict) else []:
            for g in groups if isinstance(groups, list) else []:
                for h in (g.get("hooks") or []) if isinstance(g, dict) and isinstance(g.get("hooks"), list) else []:
                    if isinstance(h, dict) and is_owned(h.get("command")):
                        found[event] = p.name
    if found:
        missing = [e for e, _ in HOOK_EVENTS if e not in found]
        out.append(("ok" if not missing else "warn",
                    f"hooks installed: {', '.join(sorted(found))}" + (f" (missing: {', '.join(missing)})" if missing else "")))
    else:
        out.append(("skip", "hooks not installed (run `last7 guard install --claude`)"))
    sls = find_statuslines(root)
    mine = [s for s in sls if s[2]]
    theirs = [s for s in sls if not s[2]]
    if mine:
        out.append(("ok", f"LAST7 statusline active ({mine[0][0]} scope)"))
    if theirs:
        out.append(("warn" if not mine else "ok",
                    f"another statusLine exists ({', '.join(s[0] for s in theirs)} scope); "
                    + ("LAST7 shows no live usage until you approve --replace-statusline" if not mine
                       else "project-local LAST7 statusline overrides it here")))
    if not sls:
        out.append(("skip", "no statusLine configured; live usage readings are unavailable"))
    try:
        ev_dir = store.runtime_dir(root, "events")
        files = list(ev_dir.glob("*.jsonl")) if ev_dir.is_dir() else []
        n = sum(len(store.read_events(f)) for f in files)
        out.append(("ok", f"runtime events: {n} across {len(files)} session file(s) (bounded)"))
        s = usage.latest(root)
        if s:
            age = int(time.time() - s["t"])
            out.append(("ok" if age <= usage.STALE_AFTER_S else "warn",
                        f"last usage reading {age}s ago" + ("" if age <= usage.STALE_AFTER_S else " (stale)")))
        else:
            out.append(("skip", "no usage readings recorded yet"))
        bad = (store.read_json(store.runtime_dir(root) / "stats.json", {}) or {}).get("malformed_inputs", 0)
        if bad:
            out.append(("warn", f"{bad} malformed hook/statusline input(s) were ignored"))
    except store.StoreError as exc:
        out.append(("warn", str(exc)))
    return out
