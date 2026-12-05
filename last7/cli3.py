"""v0.3 commands: guard, live, mission, report, receipt, bench."""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import guard, mission, receipt, store, ui, usage, waste
from .handoff import clean

EXIT_OK, EXIT_BAD_PATH, EXIT_WRITE, EXIT_AUTH, EXIT_EXISTS = 0, 2, 3, 5, 1
COMMANDS = {"guard", "live", "mission", "report", "receipt", "bench"}


def build(cmd: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=f"last7 {cmd}")
    p.add_argument("--path", default=".", help="project directory (default: current)")
    if cmd == "guard":
        p.add_argument("action", choices=["install", "status", "uninstall", "hook", "statusline"])
        p.add_argument("--claude", action="store_true", help="install for Claude Code")
        p.add_argument("--shared", action="store_true",
                       help="write .claude/settings.json (committable) instead of settings.local.json")
        p.add_argument("--replace-statusline", action="store_true",
                       help="approve replacing an existing statusLine (this project only)")
        p.add_argument("--checkpoint-at", type=float, metavar="PCT",
                       help="create one local checkpoint when measured usage reaches PCT percent")
        p.add_argument("--inject-context", action="store_true",
                       help="also add each (deduplicated) alert to the model's context; default: user-visible only")
        p.add_argument("--yes", action="store_true", help="apply without the confirmation prompt")
        p.add_argument("--dry-run", action="store_true", help="show the planned change only")
        p.add_argument("--purge-runtime", action="store_true", help="uninstall: also delete .last7/runtime")
    elif cmd == "live":
        p.add_argument("--watch", action="store_true", help="refresh until interrupted")
        p.add_argument("--interval", type=float, default=2.0)
    elif cmd == "mission":
        p.add_argument("action", choices=["start", "status", "finish", "confirm", "verify"])
        p.add_argument("arg", nargs="?", help="start: mission title; confirm: objective number")
        p.add_argument("--file", action="append", default=[], help="objective: file must exist (created/changed during the mission)")
        p.add_argument("--test", action="append", default=[], help="objective: command must exit 0 (runs only with --run-tests)")
        p.add_argument("--git-commit", action="store_true", help="objective: at least one new commit")
        p.add_argument("--git-changed", action="append", default=[], help="objective: path changed since start")
        p.add_argument("--manual", action="append", default=[], help="objective you confirm yourself")
        p.add_argument("--run-tests", action="store_true", help="authorize running test objectives (no shell)")
        p.add_argument("--yes", action="store_true", help="skip the run confirmation prompt")
    elif cmd in ("report", "receipt"):
        p.add_argument("--format", choices=["markdown", "json"], default="markdown")
        p.add_argument("--all-events", action="store_true", help="ignore missions; summarize all stored events")
        if cmd == "receipt":
            p.add_argument("--output", help="write the receipt to this file (explicit action; nothing is auto-shared)")
            p.add_argument("--svg", help="write a self-contained SVG receipt to this file")
            p.add_argument("--force", action="store_true")
    elif cmd == "bench":
        p.add_argument("--iterations", type=int, default=200)
        p.add_argument("--json", action="store_true")
    return p


def _root(path: str):
    r = Path(path).expanduser()
    if not r.is_dir():
        print(f"error: not a directory: {path}", file=sys.stderr)
        return None
    return r.resolve()


def _read_stdin() -> str:
    try:
        return sys.stdin.read(guard.MAX_STDIN)
    except (OSError, ValueError, UnicodeError):
        return ""


def _confirm(prompt: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        return input(f"{prompt} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _guard(a, root: Path) -> int:
    if a.action == "hook":
        out = guard.handle_hook(_read_stdin(), inject=a.inject_context)
        if out:
            print(out)
        return 0
    if a.action == "statusline":
        print(sanitize_line(guard.handle_statusline(_read_stdin(), a.checkpoint_at)))
        return 0
    if a.action == "status":
        print(ui.banner())
        res = guard.status(root)
        for lvl, msg in res:
            print(ui.status(lvl, msg))
        return 0
    if a.action == "uninstall":
        for lvl, msg in guard.uninstall(root, a.purge_runtime):
            print(ui.status(lvl, msg))
        print("Only LAST7-owned entries were touched. Global Claude settings are never modified.")
        return 0
    if not a.claude:
        print("error: specify the provider: `last7 guard install --claude`", file=sys.stderr)
        return 2
    try:
        plan = guard.plan_install(root, a.shared, a.replace_statusline, a.checkpoint_at, a.inject_context)
    except ValueError as exc:
        print(f"error: {clean(str(exc), 200)}", file=sys.stderr)
        return EXIT_WRITE
    rel = plan["path"].relative_to(root).as_posix()
    print(ui.banner())
    exe, ver = guard.claude_version()
    for lvl, msg in guard.status(root)[:1]:
        print(ui.status(lvl, msg))
    for lvl, msg in plan["notes"]:
        print(ui.status(lvl, msg))
    d = guard.diff_text(plan, root)
    if not d:
        print(ui.status("ok", f"{rel} already up to date; nothing to change"))
        return 0
    print(f"Planned change to {rel} (project-local; global settings untouched):\n")
    print(d)
    if a.dry_run:
        print("Dry run: nothing was written.")
        return 0
    if not (a.yes or _confirm("Apply this change?")):
        print("Not applied (re-run with --yes to apply non-interactively).")
        return 0
    try:
        backup = guard.apply_install(root, plan)
    except (OSError, ValueError, store.StoreError) as exc:
        print(f"error: could not write settings: {clean(str(exc), 200)}", file=sys.stderr)
        return EXIT_WRITE
    print(ui.status("ok", f"Installed: {rel}"))
    if backup:
        print(ui.status("ok", f"Backup: {backup.relative_to(root).as_posix()}"))
    print("Advisory only: LAST7 never kills processes or blocks tools. Remove with `last7 guard uninstall`.")
    print("Add `.last7/` and `.claude/settings.local.json` to your .gitignore (LAST7 does not edit it).")
    print("Restart Claude Code (or open /hooks) so the new configuration is loaded.")
    return 0


def sanitize_line(text: str) -> str:
    return " ".join(str(text).split())


def _live(a, root: Path) -> int:
    def frame() -> list:
        now = time.time()
        L = [ui.banner()]
        s = usage.latest(root)
        if s is None:
            L.append("Usage:   no readings (statusline not installed, or rate_limits absent).")
        else:
            age = int(now - s["t"])
            L.append(f"Usage:   {usage.statusline_text(s, now)[6:]}  (measured {age}s ago"
                     + (", STALE)" if age > usage.STALE_AFTER_S else ")"))
            L.append("         5h/7d are account-wide; context/cost belong to the measured session.")
        ev = store.all_events(root)
        by = {}
        for e in ev:
            by.setdefault(e["sid"], []).append(e)
        fs = [f for evs in by.values() for f in waste.analyze(evs)]
        t = waste.totals(ev)
        L.append(f"Ops:     {t['tool_calls']} tool calls, {t['failed_calls']} failed, "
                 f"{t['subagent_starts']} subagent starts ({len(by)} session(s) recorded)")
        for f in fs[:5]:
            L.append(f"  - {f['level']}: {waste.describe(f)}")
        try:
            m = mission.active(root)
        except mission.MissionError:
            m = None
        if m:
            mission.evaluate(root, m)
            pr = mission.progress(m)
            L.append(f"Mission: {m['title']} - " + (f"{pr['verified']}/{pr['total']} objectives verified"
                                                     if pr["total"] else "no objectives defined"))
        else:
            L.append("Mission: none (start one: last7 mission start \"title\" --file ...)")
        return L
    try:
        while True:
            lines = frame()
            if a.watch and sys.stdout.isatty():
                print("\x1b[2J\x1b[H", end="")
            print("\n".join(lines))
            if not a.watch:
                return 0
            time.sleep(max(0.5, a.interval))
    except KeyboardInterrupt:
        return 0


def _print_mission(m: dict, root: Path) -> None:
    pr = mission.progress(m)
    print(f"Mission: {m['title']}  [{'finished' if m.get('finished_at') else 'active'}]  id {m['id']}")
    for o in m["objectives"]:
        r = o.get("result") or {}
        st = r.get("status", "unverified")
        kind = {"verified": "ok", "failed": "fail"}.get(st, "skip")
        label = o["spec"] if o["type"] in ("file", "git_changed", "manual") else (
            "tests: " + o["spec"] if o["type"] == "test" else "new commit")
        print(ui.status(kind, f"#{o['id']} {o['type']}: {clean(label, 80)} -> {st} "
                              f"[{r.get('evidence', 'none')}] {clean(r.get('detail', ''), 100)}"))
    if pr["total"]:
        print(f"Progress: {pr['verified']}/{pr['total']} verified ({pr['automatic']} automatic, "
              f"{pr['manual']} manual); {pr['failed']} failed, {pr['unverified']} unverified")
    else:
        print("Progress: not calculable (no objectives defined)")


def _authorize_tests(m: dict, a) -> bool:
    cmds = [o["spec"] for o in m["objectives"] if o["type"] == "test"]
    if not cmds:
        return True
    print("Test objectives to run (no shell; output is discarded; exit code 0 = pass):")
    for c in cmds:
        print(f"  $ {clean(c, 200)}")
    if a.yes or _confirm("Run these commands?"):
        return True
    print("error: running tests requires explicit authorization (--yes, or answer y on a terminal).",
          file=sys.stderr)
    return False


def _mission(a, root: Path) -> int:
    try:
        if a.action == "start":
            objs = ([("file", f) for f in a.file] + [("test", t) for t in a.test]
                    + ([("git_commit", "")] if a.git_commit else [])
                    + [("git_changed", g) for g in a.git_changed] + [("manual", x) for x in a.manual])
            m = mission.start(root, a.arg or "", objs)
            print(ui.status("ok", f"Mission started: {m['title']}"))
            print(f"  {len(objs)} objective(s) defined" if objs else
                  "  No objectives: progress will be reported as not calculable.")
            if m["usage_start"] is None:
                print(ui.status("skip", "no usage reading at start (usage deltas unavailable)"))
            print("Track with `last7 mission status`; close with `last7 mission finish`.")
            return 0
        if a.action == "confirm":
            if not (a.arg or "").isdigit():
                print("error: usage: last7 mission confirm <objective number>", file=sys.stderr)
                return 2
            m = mission.confirm(root, int(a.arg))
            print(ui.status("ok", f"Objective {a.arg} confirmed manually (recorded as manual evidence)."))
            return 0
        m = mission.active(root)
        if a.action == "status":
            m = m or mission.latest_finished(root)
            if not m:
                print("No mission. Start one with `last7 mission start \"title\" --file path`.")
                return 0
            if not m.get("finished_at"):
                mission.evaluate(root, m)
            _print_mission(m, root)
            return 0
        if not m:
            print("error: no active mission", file=sys.stderr)
            return 1
        if a.run_tests and not _authorize_tests(m, a):
            return EXIT_AUTH
        if a.action == "verify":
            mission.evaluate(root, m, a.run_tests)
            mission._save_active(root, m)
            _print_mission(m, root)
            return 0
        m = mission.finish(root, a.run_tests)
        _print_mission(m, root)
        print("\nGenerate the receipt: `last7 receipt` (printed only; nothing is shared automatically).")
        return 0
    except mission.MissionError as exc:
        print(f"error: {clean(str(exc), 200)}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {clean(str(exc), 200)}", file=sys.stderr)
        return EXIT_WRITE


def _data(a, root: Path) -> dict:
    m = None
    if not a.all_events:
        m = mission.active(root) or mission.latest_finished(root)
        if m and not m.get("finished_at"):
            mission.evaluate(root, m)
    return receipt.collect(root, m)


def _write_explicit(path_s: str, text: str, force: bool) -> int:
    p = Path(path_s).expanduser()
    if p.is_symlink() or (p.exists() and not force):
        print(f"error: {p} exists (or is a symlink). Use --force to overwrite a regular file.", file=sys.stderr)
        return EXIT_EXISTS
    if p.is_symlink():
        return EXIT_EXISTS
    try:
        p.write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"error: could not write {p}: {clean(str(exc), 150)}", file=sys.stderr)
        return EXIT_WRITE
    print(f"Wrote {p}. Review before sharing; LAST7 never uploads anything.", file=sys.stderr)
    return 0


def _report(a, root: Path, is_receipt: bool) -> int:
    d = _data(a, root)
    text = receipt.to_json(d) if a.format == "json" else receipt.to_markdown(d, detailed=not is_receipt)
    if is_receipt and (a.output or a.svg):
        rc = 0
        if a.output:
            rc = _write_explicit(a.output, text, a.force)
        if a.svg and not rc:
            rc = _write_explicit(a.svg, receipt.to_svg(d), a.force)
        return rc
    print(text, end="")
    return 0


def main(cmd: str, argv: list) -> int:
    a = build(cmd).parse_args(argv)
    if cmd == "bench":
        from . import bench
        return bench.run_cli(a)
    root = _root(a.path)
    if root is None:
        return EXIT_BAD_PATH
    try:
        if cmd == "guard":
            return _guard(a, root)
        if cmd == "live":
            return _live(a, root)
        if cmd == "mission":
            return _mission(a, root)
        return _report(a, root, cmd == "receipt")
    except (store.StoreError, mission.MissionError) as exc:
        print(f"error: {clean(str(exc), 200)}", file=sys.stderr)
        return EXIT_WRITE
