"""Command-line interface for LAST7."""
import argparse
import os
import sys
from pathlib import Path
from typing import Optional

from . import TAGLINE, __version__, git, handoff, scanner

EXIT_OK, EXIT_EXISTS, EXIT_BAD_PATH, EXIT_WRITE = 0, 1, 2, 3


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="last7",
        description=f"{TAGLINE} Generate LAST7.md, a handoff for the next AI coding agent.",
    )
    p.add_argument("--version", action="version", version=f"LAST7 v{__version__}")
    p.add_argument("--path", default=".", help="project directory (default: current)")
    p.add_argument("--output", help="output file (default: <path>/LAST7.md)")
    p.add_argument("--goal", help="current objective")
    p.add_argument("--note", action="append", default=[], help="important context (repeatable)")
    p.add_argument("--next", action="append", default=[], dest="next_steps",
                   help="next action (repeatable)")
    p.add_argument("--dry-run", action="store_true", help="print the handoff; write nothing")
    p.add_argument("--force", action="store_true", help="overwrite an existing handoff")
    return p


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.path).expanduser()
    if not root.is_dir():
        print(f"error: not a directory: {args.path}", file=sys.stderr)
        return EXIT_BAD_PATH
    root = root.resolve()
    out_path = Path(args.output).expanduser() if args.output else root / "LAST7.md"

    if not args.dry_run and os.path.lexists(out_path):
        if out_path.is_symlink():
            print(f"error: refusing to write through symlink: {out_path}", file=sys.stderr)
            return EXIT_EXISTS
        if not args.force:
            print(f"error: {out_path} already exists. Use --force to overwrite.", file=sys.stderr)
            return EXIT_EXISTS

    print(f"LAST7 v{__version__}\n{TAGLINE}\n")
    scan = scanner.scan(root, skip=[out_path])
    print("[OK] Project structure scanned")
    git_info = git.collect(root)
    print("[OK] Git state collected" if git_info else "[--] Git not available (skipped)")
    print("[OK] Task locations identified")
    text = handoff.render(scan, git_info, args.goal, args.note, args.next_steps)
    print("[OK] Privacy filters applied")

    if args.dry_run:
        print("[OK] Handoff generated (dry run)\n")
        print(text)
        print("Dry run: nothing was written.")
        return EXIT_OK
    try:
        out_path.write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"error: could not write {out_path}: {exc}", file=sys.stderr)
        return EXIT_WRITE
    print("[OK] Handoff generated")
    print(f"\nSaved: {out_path}")
    print("Review it before sharing: secret detection is not perfect.")
    print("\nNew agent. Same mission.")
    return EXIT_OK
