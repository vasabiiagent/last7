"""Local time machine: bounded, deduplicated snapshots and isolated recovery.

Storage: <project>/.last7/timeline/{objects,snaps,events.jsonl}. Only reads the
project; never touches the Git index or history. Recovery writes only into a
new directory outside the project and never executes anything.
"""
import hashlib
import html
import json
import os
import stat
import sys
import time
from pathlib import Path
from typing import Optional

from . import git, privacy, ui

MAX_FILE_BYTES = 512 * 1024
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
_HEX = set("0123456789abcdef")
MAX_FILES = 2000
MAX_SNAPSHOTS = 200
MAX_STORE_BYTES = 100 * 1024 * 1024
SKIP_NAMES = {".env", ".envrc", ".DS_Store"}
SKIP_DIRS = privacy.EXCLUDED_DIRS | {".cache", ".gradle", ".eggs", "coverage", ".nyc_output", ".ruff_cache"}


class TimeError(Exception):
    pass


def _tl(root: Path, create: bool = False) -> Path:
    cur = root
    for part in (".last7", "timeline"):
        cur = cur / part
        if create:
            cur.mkdir(mode=0o700, exist_ok=True)
        if cur.is_symlink():
            raise TimeError(f"unsafe directory: {cur}")
    if create:
        for sub in ("objects", "snaps"):
            (cur / sub).mkdir(mode=0o700, exist_ok=True)
        for g in (root / ".last7" / ".gitignore", cur / ".gitignore"):
            if not g.exists() and not g.is_symlink():
                g.write_text("*\n", encoding="utf-8")  # keep snapshots out of Git
    for sub in ("objects", "snaps"):
        if (cur / sub).is_symlink():
            raise TimeError(f"unsafe directory: {cur / sub}")
    return cur


def _skip(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    name = parts[-1]
    if name in SKIP_NAMES or name.startswith(".env") or ".." in parts or parts[0] == "":
        return True
    if any(p in SKIP_DIRS for p in parts[:-1]):
        return True
    return privacy.is_sensitive_path(rel) or Path(name).suffix.lower() in privacy.BINARY_SUFFIXES


def _candidates(root: Path) -> list:
    files = git.list_files(root)
    if files is not None:
        return files
    out = []
    for dp, dns, fns in os.walk(root, followlinks=False):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            out.append(os.path.relpath(os.path.join(dp, fn), root))
    return sorted(out)


def scan(root: Path) -> dict:
    """Return {rel: bytes} for recordable files; exclusions applied."""
    found = {}
    for rel in _candidates(root):
        if _skip(rel) or len(found) >= MAX_FILES:
            continue
        p = root / rel
        try:
            if (root / p.parent).resolve() != p.parent.resolve() or root.resolve() not in p.resolve().parents:
                continue
            data = _read_bounded(p, MAX_FILE_BYTES)
        except OSError:
            continue
        if b"\0" in data[:4096]:
            continue
        found[rel] = data
    return found


def _read_bounded(path: Path, limit: int) -> bytes:
    """Read a regular file without following symlinks, at most limit bytes."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        with os.fdopen(fd, "rb", closefd=False) as fh:
            data = fh.read(limit + 1)
    finally:
        os.close(fd)
    if len(data) > limit:
        raise OSError("file too large")
    return data


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _store_size(tl: Path) -> int:
    return sum(f.stat().st_size for f in (tl / "objects").iterdir() if f.is_file())


def _manifest_id(files: dict, parent: Optional[str], t: int) -> str:
    return _sha(json.dumps([files, parent, t], sort_keys=True).encode())[:12]


def _valid(snap) -> bool:
    try:
        return (isinstance(snap["files"], dict) and set(snap["id"]) <= _HEX and isinstance(snap["t"], int)
                and all(isinstance(m["sha"], str) and len(m["sha"]) == 64 and set(m["sha"]) <= _HEX
                        and isinstance(m["size"], int) and 0 <= m["size"] <= MAX_FILE_BYTES
                        for m in snap["files"].values()))
    except (KeyError, TypeError):
        return False


def list_snapshots(root: Path) -> list:
    d = root / ".last7" / "timeline" / "snaps"
    out = []
    if d.is_dir():
        for f in d.glob("*.json"):
            try:
                snap = json.loads(_read_bounded(f, MAX_MANIFEST_BYTES).decode("utf-8"))
                if _valid(snap):
                    out.append(snap)
            except (OSError, ValueError):
                continue
    return sorted(out, key=lambda s: (s.get("seq", 0), s["t"]))


def snapshot(root: Path, label: str = "", auto: bool = False) -> Optional[dict]:
    """Take a snapshot. Returns None when auto and nothing changed."""
    tl = _tl(root, create=True)
    data = scan(root)
    files = {rel: {"sha": _sha(b), "size": len(b)} for rel, b in data.items()}
    snaps = list_snapshots(root)
    prev = snaps[-1] if snaps else None
    old = prev["files"] if prev else {}
    added = sorted(set(files) - set(old))
    deleted = sorted(set(old) - set(files))
    modified = sorted(r for r in files if r in old and files[r]["sha"] != old[r]["sha"])
    if prev and not (added or deleted or modified):
        if auto:
            return None
    if len(snaps) >= MAX_SNAPSHOTS:
        raise TimeError(f"snapshot limit reached ({MAX_SNAPSHOTS}); stop recording or delete .last7/timeline")
    new_bytes = 0
    pending = {}
    for rel, b in data.items():
        h = files[rel]["sha"]
        if not (tl / "objects" / h).exists() and h not in pending:
            pending[h] = b
            new_bytes += len(b)
    if _store_size(tl) + new_bytes > MAX_STORE_BYTES:
        raise TimeError("storage limit reached (100 MB); no snapshot taken")
    for h, b in pending.items():
        tmp = tl / "objects" / f".{h}.tmp"
        tmp.write_bytes(b)
        os.chmod(tmp, 0o600)
        os.replace(tmp, tl / "objects" / h)
    t = int(time.time())
    sid = _manifest_id(files, prev["id"] if prev else None, t)
    snap = {"id": sid, "t": t, "parent": prev["id"] if prev else None, "seq": len(snaps), "label": label[:80],
            "auto": auto, "files": files, "added": added, "modified": modified,
            "deleted": deleted, "changed": len(added) + len(modified) + len(deleted),
            "new_bytes": new_bytes}
    (tl / "snaps" / f"{sid}.json").write_text(json.dumps(snap, sort_keys=True), encoding="utf-8")
    with open(tl / "events.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": t, "ev": "auto" if auto else "snapshot", "id": sid,
                             "changed": snap["changed"]}) + "\n")
    return snap


def find(root: Path, sid: str) -> dict:
    sid = sid.lower() if set(sid.lower()) <= _HEX else ""
    hits = [s for s in list_snapshots(root) if s["id"].startswith(sid)] if sid else []
    if len(hits) != 1:
        raise TimeError(f"snapshot not found or ambiguous: {sid!r}")
    return hits[0]


def _safe_rel(rel: str) -> bool:
    p = Path(rel)
    return bool(rel) and not p.is_absolute() and ".." not in p.parts and "\0" not in rel \
        and "\\" not in rel and not (len(rel) > 1 and rel[1] == ":")


def verify(root: Path, snap: dict) -> list:
    """Return a list of integrity problems (empty means intact)."""
    problems = []
    if _manifest_id(snap["files"], snap["parent"], snap["t"]) != snap["id"]:
        problems.append("manifest hash mismatch")
    obj = root / ".last7" / "timeline" / "objects"
    for rel, meta in snap["files"].items():
        if not _safe_rel(rel):
            problems.append(f"unsafe path: {rel!r}")
            continue
        try:
            if _sha(_read_bounded(obj / meta["sha"], MAX_FILE_BYTES)) != meta["sha"]:
                problems.append(f"corrupt object: {rel}")
        except OSError:
            problems.append(f"missing or unsafe object: {rel}")
    return problems


def check_dest(root: Path, dest: Path) -> Path:
    dest = dest.expanduser()
    if dest.is_symlink():
        raise TimeError("destination must not be a symlink")
    d = dest.resolve()
    if d.parent.is_symlink():
        raise TimeError("destination parent must not be a symlink")
    r = root.resolve()
    if d == r or r in d.parents or d in r.parents:
        raise TimeError("destination must be outside the original project and not contain it")
    if d.exists() and (not d.is_dir() or any(d.iterdir())):
        raise TimeError("destination must be a new or empty directory")
    return d


def restore(root: Path, snap: dict, dest: Path) -> int:
    if not _valid(snap):
        raise TimeError("invalid snapshot manifest")
    problems = verify(root, snap)
    if problems:
        raise TimeError("integrity check failed: " + "; ".join(problems[:3]))
    d = check_dest(root, dest)
    d.mkdir(parents=True, exist_ok=True, mode=0o755)
    obj = root / ".last7" / "timeline" / "objects"
    n = 0
    for rel, meta in snap["files"].items():
        target = d / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.parent.resolve() != target.parent or d not in target.parents:
            raise TimeError(f"path escapes destination: {rel!r}")
        content = _read_bounded(obj / meta["sha"], MAX_FILE_BYTES)
        if _sha(content) != meta["sha"]:
            raise TimeError(f"object changed during restore: {rel}")
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
        with os.fdopen(fd, "wb") as fh:  # exclusive create: never overwrite or follow links
            fh.write(content)
        n += 1
    return n


def when(t: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def timeline_lines(root: Path) -> list:
    snaps = list_snapshots(root)
    if not snaps:
        return ["No snapshots recorded. Run `last7 snapshot`; history before that is not recoverable."]
    lines = [f"{'ID':<14}{'TIME':<21}{'CHANGED':>8}  FILES  KIND"]
    for s in snaps:
        kind = "auto" if s.get("auto") else "manual"
        lab = f"  {s['label']}" if s.get("label") else ""
        lines.append(f"{s['id']:<14}{when(s['t']):<21}{s['changed']:>8}  {len(s['files']):>5}  {kind}{lab}")
    return lines


def replay_html(root: Path, synthetic: bool = False) -> str:
    rows = []
    for s in list_snapshots(root):
        det = "".join(f"<li class='{c}'>{html.escape(p)}</li>"
                      for c, k in (("a", "added"), ("m", "modified"), ("d", "deleted")) for p in s[k][:20])
        rows.append(f"<section><h3>{html.escape(s['id'])} <small>{when(s['t'])} · "
                    f"{s['changed']} changed · {len(s['files'])} files</small></h3>"
                    f"<ul>{det}</ul></section>")
    banner = "<p class='syn'>SYNTHETIC DEMO DATA</p>" if synthetic else ""
    return ("<!doctype html><meta charset=utf-8><title>LAST7 replay</title><style>"
            "body{font:14px system-ui;background:#111;color:#eee;max-width:760px;margin:2em auto;padding:0 1em}"
            "section{border-left:3px solid #fb923c;padding:.2em 1em;margin:1em 0}small{color:#999}"
            "li.a{color:#4ade80}li.m{color:#eab308}li.d{color:#f87171}.syn{color:#fb923c;font-weight:bold}"
            "</style><h1>[ LAST7 ] Project replay</h1>" + banner
            + "<p>Only recorded snapshots are shown. Local file; contains paths only, no file contents.</p>"
            + ("".join(rows) or "<p>No snapshots.</p>"))


def _root(path: str) -> Optional[Path]:
    r = Path(path).expanduser()
    if not r.is_dir():
        print(f"error: not a directory: {path}", file=sys.stderr)
        return None
    return r.resolve()


def _preview(root: Path, snap: dict) -> None:
    print(f"Snapshot {snap['id']} · {when(snap['t'])} · {len(snap['files'])} files · "
          f"{snap['changed']} changed vs previous")
    for rel in sorted(snap["files"])[:15]:
        print(f"  {rel}  ({snap['files'][rel]['size']} B)")
    if len(snap["files"]) > 15:
        print(f"  ... and {len(snap['files']) - 15} more")


def run(cmd: str, argv: list) -> int:
    import argparse
    p = argparse.ArgumentParser(prog=f"last7 {cmd}")
    p.add_argument("--path", default=".")
    if cmd == "snapshot":
        p.add_argument("label", nargs="?", default="")
    elif cmd == "record":
        p.add_argument("--interval", type=float, default=10.0, help="seconds between checks (min 2)")
        p.add_argument("--yes", action="store_true", help="skip the opt-in prompt")
    elif cmd == "rewind":
        p.add_argument("id", nargs="?", default="")
        p.add_argument("--to", dest="dest", help="new directory to restore into")
        p.add_argument("--yes", action="store_true", help="approve restoring into --to")
    elif cmd == "replay":
        p.add_argument("--out", help="HTML output file (default: .last7/replay.html)")
    elif cmd == "timemachine-demo":
        p.add_argument("--keep", help="directory to keep the demo in (default: temporary)")
    a = p.parse_args(argv)
    root = _root(a.path)
    if root is None:
        return 2
    try:
        if cmd == "snapshot":
            s = snapshot(root, a.label)
            print(f"Snapshot {s['id']}: {len(s['files'])} files, {s['changed']} changed, "
                  f"{s['new_bytes']} new bytes stored (unchanged content deduplicated).")
            print("Stored locally in .last7/timeline/. Excluded by name/type: .env, key/credential files, symlinks, binaries, ignored files.")
            print("Note: file CONTENTS are not scanned; secrets hardcoded in ordinary source files ARE stored locally. .last7/ is self-ignored by Git; keep it private.")
            return 0
        if cmd == "timeline":
            print("\n".join(timeline_lines(root)))
            return 0
        if cmd == "record":
            if not a.yes:
                if not sys.stdin.isatty():
                    print("error: recording is opt-in; pass --yes to confirm", file=sys.stderr)
                    return 2
                if input("Record file snapshots of this project locally while this runs? [y/N] ").strip().lower() != "y":
                    return 0
            print(f"Recording {root.name} every {max(a.interval, 2):g}s. Press Ctrl-C to stop.")
            try:
                while True:
                    s = snapshot(root, auto=True)
                    if s:
                        print(f"{when(s['t'])}  {s['id']}  {s['changed']} changed")
                    time.sleep(max(a.interval, 2))
            except KeyboardInterrupt:
                print("\nRecording stopped.")
                return 0
        if cmd == "rewind":
            if not a.id:
                print("\n".join(timeline_lines(root)))
                print("\nPick one: last7 rewind <id> [--to NEW_DIR --yes]")
                return 0
            s = find(root, a.id)
            _preview(root, s)
            problems = verify(root, s)
            print("Integrity: " + ("verified" if not problems else "FAILED - " + "; ".join(problems[:3])))
            if problems:
                return 3
            if not a.dest:
                print("Preview only. Re-run with --to NEW_DIR --yes to restore. The original project is never modified.")
                return 0
            d = check_dest(root, Path(a.dest))
            if not a.yes:
                if not sys.stdin.isatty() or input(f"Restore into {d}? [y/N] ").strip().lower() != "y":
                    print("Not approved; nothing written.")
                    return 1
            n = restore(root, s, d)
            print(f"Restored {n} files into {d}. Nothing was executed; review before use.")
            return 0
        if cmd == "replay":
            out = Path(a.out) if a.out else root / ".last7" / "replay.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            if out.exists():
                print(f"error: {out} exists", file=sys.stderr)
                return 1
            out.write_text(replay_html(root), encoding="utf-8")
            print(f"Wrote {out} (private, local, no external assets).")
            return 0
        if cmd == "timemachine-demo":
            return demo(a.keep)
    except TimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    return 0


def demo(keep: Optional[str] = None) -> int:
    import tempfile
    print(ui.banner())
    print("SYNTHETIC DEMO: fake project in a temporary directory; no real data.\n")
    if keep:
        kp = Path(keep).expanduser()
        if kp.exists() or kp.is_symlink() or kp.parent.is_symlink():
            print(f"error: demo destination already exists or is unsafe: {kp}", file=sys.stderr)
            return 3
        base = kp.resolve()
        base.mkdir(parents=True)
    else:
        base = Path(tempfile.mkdtemp(prefix="last7-demo-"))
    proj = base / "project"
    proj.mkdir()
    (proj / "app.py").write_text("print('v1')\n")
    (proj / "notes.md").write_text("# demo\n")
    (proj / ".env").write_text("TOKEN=synthetic\n")
    s1 = snapshot(proj, "original")
    print(f"1. Original state     -> snapshot {s1['id']} ({len(s1['files'])} files; .env excluded)")
    (proj / "app.py").write_text("print('v2 - broken')\n")
    (proj / "extra.py").write_text("x = 1\n")
    s2 = snapshot(proj, "after edits")
    print(f"2. Modified           -> snapshot {s2['id']} ({s2['changed']} files changed)")
    print("3. Recorded timeline:")
    print("\n".join("   " + line for line in timeline_lines(proj)))
    rec = base / "recovered"
    restore(proj, s1, rec)
    print(f"4. Isolated recovery  -> {rec}")
    print(f"   recovered app.py: {(rec / 'app.py').read_text().strip()}")
    print(f"   original  app.py: {(proj / 'app.py').read_text().strip()} (untouched)")
    return 0
