"""Verified missions: explicit objectives, evidence-labeled results.

Progress is computed only from objectives the developer defined and their
verification results. Nothing is inferred from file existence alone or from
a clean Git tree, and test commands run only with explicit authorization
and only if the mission file is signed by this user (see trust.py).
"""
import json
import os
import re
import secrets
import shlex
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from . import git, store, trust, usage
from .handoff import clean

TYPES = ("file", "test", "git_commit", "git_changed", "manual")
TEST_TIMEOUT_S = 600
MAX_OBJECTIVES = 20
ID_RE = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")


class MissionError(Exception):
    pass


def _dir(root: Path, create: bool = False) -> Path:
    try:
        return store._safe_dir(root, "missions", create=create)
    except store.StoreError as exc:
        raise MissionError(str(exc))


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sig_body(m: dict) -> dict:
    return {"id": m["id"], "objectives": [[o["type"], o["spec"]] for o in m["objectives"]]}


def rel_inside(root: Path, rel: str) -> Optional[Path]:
    """Resolve a project-relative path; None if absolute, escaping, or symlink-escaping."""
    if not rel or os.path.isabs(rel) or ".." in Path(rel.replace("\\", "/")).parts:
        return None
    p = root / rel
    try:
        p.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return None
    return p


def active(root: Path) -> Optional[dict]:
    m = store.read_json(_dir(root) / "active.json")
    return m if _valid(m) else None


def _valid(m) -> bool:
    return (isinstance(m, dict) and m.get("schema") == "last7.mission"
            and isinstance(m.get("id"), str) and ID_RE.match(m["id"])
            and isinstance(m.get("objectives"), list) and isinstance(m.get("started_t"), (int, float))
            and all(isinstance(o, dict) and o.get("type") in TYPES and isinstance(o.get("spec"), str)
                    for o in m["objectives"]))


def latest_finished(root: Path) -> Optional[dict]:
    d = _dir(root)
    best = None
    for p in (sorted(d.glob("*.json")) if d.is_dir() else []):
        if p.name == "active.json" or p.is_symlink():
            continue
        m = store.read_json(p)
        if _valid(m) and m.get("finished_at"):
            best = m
    return best


def _snapshot(root: Path, now: float) -> Optional[dict]:
    s = usage.latest(root)
    if not s:
        return None
    return {**s, "fresh": now - s["t"] <= usage.STALE_AFTER_S}


def start(root: Path, title: str, objectives: list, now: Optional[float] = None) -> dict:
    """objectives: [(type, spec)]. Validates every objective before writing anything."""
    now = time.time() if now is None else now
    if active(root):
        raise MissionError("a mission is already active; run `last7 mission finish` first")
    title = clean(title, 100)
    if not title:
        raise MissionError("mission title is empty")
    if len(objectives) > MAX_OBJECTIVES:
        raise MissionError(f"at most {MAX_OBJECTIVES} objectives")
    objs = []
    for i, (typ, spec) in enumerate(objectives, 1):
        spec = spec.strip() if isinstance(spec, str) else ""
        if typ not in TYPES or (typ != "git_commit" and not spec):
            raise MissionError(f"objective {i}: invalid {typ!r}")
        o = {"id": i, "type": typ, "spec": spec if typ != "manual" else clean(spec, 200), "result": None}
        if typ in ("file", "git_changed"):
            p = rel_inside(root, spec)
            if p is None:
                raise MissionError(f"objective {i}: path must be relative and inside the project")
            if typ == "file":
                o["existed_at_start"] = p.exists()
        if typ == "test":
            try:
                if not split_command(spec):
                    raise ValueError
            except ValueError:
                raise MissionError(f"objective {i}: unparsable test command")
        objs.append(o)
    head = git.collect(root)
    mission = {
        "schema": "last7.mission", "schema_version": "1.0",
        "id": f"{datetime.fromtimestamp(now, timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}",
        "title": title, "started_t": now, "started_at": _iso(now), "finished_at": None,
        "git_start": head["commit"] if head else None, "objectives": objs,
        "usage_start": _snapshot(root, now),
    }
    mission["sig"] = trust.sign(_sig_body(mission))
    d = _dir(root, create=True)
    store.atomic_write(d / "active.json", json.dumps(mission, indent=2) + "\n")
    return mission


def confirm(root: Path, n: int, now: Optional[float] = None) -> dict:
    m = active(root)
    if not m:
        raise MissionError("no active mission")
    for o in m["objectives"]:
        if o["id"] == n:
            if o["type"] != "manual":
                raise MissionError(f"objective {n} is automatic ({o['type']}); only manual objectives can be confirmed")
            o["result"] = {"status": "verified", "evidence": "manual",
                           "checked_at": _iso(time.time() if now is None else now),
                           "detail": "confirmed by the developer; not independently verified"}
            _save_active(root, m)
            return m
    raise MissionError(f"no objective {n}")


def _save_active(root: Path, m: dict) -> None:
    store.atomic_write(_dir(root, create=True) / "active.json", json.dumps(m, indent=2) + "\n")


def _res(status: str, evidence: str, detail: str, now: float, **extra) -> dict:
    return {"status": status, "evidence": evidence, "checked_at": _iso(now), "detail": detail, **extra}


def split_command(spec: str) -> list:
    """Split a test command into argv (never a shell). Windows keeps backslashes, so strip quotes by hand."""
    parts = shlex.split(spec, posix=(os.name != "nt"))
    if os.name == "nt":
        parts = [p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    return parts


def run_test(root: Path, spec: str) -> tuple:
    """Run an authorized test command: no shell, output discarded. -> (exit_code|None, secs, err)."""
    t0 = time.monotonic()
    try:
        argv = split_command(spec)
        proc = subprocess.run(argv, cwd=root, shell=False, capture_output=True, timeout=TEST_TIMEOUT_S,
                              env={**os.environ, "LAST7_GUARD_ACTIVE": "1"})
        return proc.returncode, time.monotonic() - t0, None
    except subprocess.TimeoutExpired:
        return None, time.monotonic() - t0, f"timed out after {TEST_TIMEOUT_S}s"
    except (OSError, ValueError) as exc:
        return None, time.monotonic() - t0, type(exc).__name__


def evaluate(root: Path, m: dict, run_tests: bool = False, now: Optional[float] = None) -> dict:
    """Update each objective's `result` in place. Tests run only if `run_tests` (caller authorizes)."""
    now = time.time() if now is None else now
    trusted = trust.verify(_sig_body(m), m.get("sig"))
    for o in m["objectives"]:
        typ, spec = o["type"], o["spec"]
        if typ == "manual":
            o["result"] = o["result"] or _res("unverified", "manual", "awaiting developer confirmation", now)
        elif typ == "file":
            p = rel_inside(root, spec)
            if p is None or not p.is_file():
                o["result"] = _res("failed", "automatic", "required file does not exist", now)
            elif o.get("existed_at_start") and p.stat().st_mtime < m["started_t"]:
                o["result"] = _res("unverified", "automatic",
                                   "file already existed and is unchanged since mission start; "
                                   "existence is not evidence of progress", now)
            else:
                o["result"] = _res("verified", "automatic",
                                   "file exists and was created/modified during the mission "
                                   "(existence only; correctness not checked)", now)
        elif typ == "git_commit":
            n = _count_commits(root, m.get("git_start"))
            o["result"] = (_res("unverified", "automatic", "git history unavailable", now) if n is None else
                           _res("verified", "automatic", f"{n} commit(s) since mission start", now) if n else
                           _res("failed", "automatic", "no commit since mission start", now))
        elif typ == "git_changed":
            ch = _changed(root, m.get("git_start"), spec)
            o["result"] = (_res("unverified", "automatic", "git unavailable", now) if ch is None else
                           _res("verified", "automatic", "path changed since mission start", now) if ch else
                           _res("failed", "automatic", "no change to the path since mission start", now))
        elif typ == "test":
            if run_tests:
                if not trusted:
                    o["result"] = _res("unverified", "automatic",
                                       "refused: mission file is not signed by this user on this machine", now)
                    continue
                rc, secs, err = run_test(root, spec)
                if err:
                    o["result"] = _res("failed", "automatic", f"could not run test command ({err})", now)
                else:
                    o["result"] = _res("verified" if rc == 0 else "failed", "automatic",
                                       f"test command exited {rc} in {secs:.1f}s", now,
                                       exit_code=rc, duration_s=round(secs, 2))
            elif not o["result"]:
                o["result"] = _res("unverified", "automatic",
                                   "not run (tests run only with --run-tests)", now)
    return m


def _count_commits(root: Path, start: Optional[str]) -> Optional[int]:
    if not start:
        return None
    out = git.run(root, "rev-list", "--count", f"{start}..HEAD")
    return int(out.strip()) if out and out.strip().isdigit() else None


def _changed(root: Path, start: Optional[str], rel: str) -> Optional[bool]:
    if rel_inside(root, rel) is None or not git.collect(root):
        return None
    pat = rel.replace("\\", "/").strip("/")
    names = set()
    if start:
        out = git.run(root, "diff", "--name-only", "-z", start, "--", pat)
        names |= {n for n in (out or "").split("\0") if n}
    st = git.run(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", pat)
    names |= {e[3:] for e in (st or "").split("\0") if len(e) > 3}
    return bool(names)


def progress(m: dict) -> dict:
    objs = m["objectives"]
    res = [(o.get("result") or {}) for o in objs]
    verified = [r for r in res if r.get("status") == "verified"]
    return {
        "total": len(objs), "verified": len(verified),
        "automatic": sum(1 for r in verified if r.get("evidence") == "automatic"),
        "manual": sum(1 for r in verified if r.get("evidence") == "manual"),
        "failed": sum(1 for r in res if r.get("status") == "failed"),
        "unverified": sum(1 for r in res if r.get("status") not in ("verified", "failed")),
        "percent": round(100 * len(verified) / len(objs)) if objs else None,
    }


def finish(root: Path, run_tests: bool = False, now: Optional[float] = None) -> dict:
    from . import checkpoint
    now = time.time() if now is None else now
    m = active(root)
    if not m:
        raise MissionError("no active mission")
    evaluate(root, m, run_tests, now)
    m["finished_t"], m["finished_at"] = now, _iso(now)
    m["usage_end"] = _snapshot(root, now)
    try:
        good, _ = checkpoint.list_all(root)
    except checkpoint.CheckpointError:
        good = []
    m["checkpoints"] = sorted(c["id"] for c in good if c["created_at"] >= _iso(m["started_t"]))[:20]
    d = _dir(root, create=True)
    store.atomic_write(d / f"{m['id']}.json", json.dumps(m, indent=2) + "\n")
    (d / "active.json").unlink()
    return m
