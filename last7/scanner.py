"""Bounded, privacy-aware project scan. Does not copy file contents."""
import os
import re
import stat
import time
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator, Optional

from . import git, privacy

MAX_FILES = 5000
TIME_LIMIT = 10.0
MAX_TEXT_BYTES = 512 * 1024
MAX_TODOS = 100

LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin",
    ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++", ".cs": "C#", ".rb": "Ruby",
    ".php": "PHP", ".swift": "Swift", ".sh": "Shell", ".html": "HTML", ".css": "CSS",
    ".md": "Markdown", ".sql": "SQL", ".lua": "Lua", ".dart": "Dart",
}
CONFIG_NAMES = {
    "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "package.json",
    "tsconfig.json", "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "Gemfile",
    "composer.json", "Makefile", "Dockerfile", "docker-compose.yml", "tox.ini",
    ".gitignore", ".editorconfig", "CLAUDE.md", "AGENTS.md",
}
_TODO = re.compile(r"\b(TODO|FIXME)\b")
_LEADING_TAG = re.compile(r"^[\s\W]*(TODO|FIXME)\b")
_HASH = {".py", ".sh", ".rb", ".toml", ".yml", ".yaml", ".cfg", ".ini"}
_HASH_NAMES = {"Makefile", "Dockerfile", "Gemfile"}
_SLASH = {".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".c", ".h", ".cpp",
          ".hpp", ".cs", ".swift", ".php", ".dart"}
_DASH = {".sql", ".lua"}
_DOCS = {".md", ".rst", ".txt"}
_OUTPUT_NAMES = {"LAST7.md", "LAST7.json"}


def _comment_text(line: str, style: str) -> Optional[str]:
    """Text of the first comment on a line (quote-aware), or None.

    Heuristic: it does not parse multi-line strings, docstrings or block
    comments, so those cases are missed rather than guessed.
    """
    marker = {"hash": "#", "slash": "//", "dash": "--"}[style]
    quote = ""
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif line.startswith(marker, i):
            return line[i + len(marker):]
        elif style == "slash" and line.startswith("/*", i):
            return line[i + 2:]
        i += 1
    if style == "slash" and line.lstrip().startswith("*"):
        return line.lstrip()[1:]
    return None


def _style(rel: str) -> Optional[str]:
    name = rel.rsplit("/", 1)[-1]
    suffix = Path(name).suffix.lower()
    if suffix in _HASH or name in _HASH_NAMES:
        return "hash"
    if suffix in _SLASH:
        return "slash"
    if suffix in _DASH:
        return "dash"
    return None


def _is_test_path(rel: str) -> bool:
    parts = rel.lower().split("/")
    name = parts[-1]
    return (any(p in ("tests", "test", "__tests__", "fixtures", "testdata") for p in parts[:-1])
            or name.startswith("test_") or ".test." in name or ".spec." in name
            or name.endswith("_test.py") or name.endswith("_test.go"))


def classify_task(rel: str, line: str) -> Optional[tuple]:
    """Return (tag, confidence) for a task marker on this line, else None.

    high: marker leads a code comment in a non-test file.
    low:  marker elsewhere in a comment, or in docs/test files (may be a
          documentation example or fixture).
    None: a plain mention outside any comment (strings, regexes, code).
    """
    if not _TODO.search(line):
        return None
    style = _style(rel)
    if style is None:
        if Path(rel).suffix.lower() in _DOCS:
            m = _TODO.search(line)
            return (m.group(1), "low")
        return None
    comment = _comment_text(line, style)
    if comment is None:
        return None
    m = _TODO.search(comment)
    if not m:
        return None
    lead = _LEADING_TAG.match(comment)
    return (m.group(1), "high" if lead and not _is_test_path(rel) else "low")


def _walk(root: Path) -> Iterator[str]:
    """Fallback file listing for non-Git projects; never follows symlinks."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames
            if d.lower() not in privacy.EXCLUDED_DIRS
            and not os.path.islink(os.path.join(dirpath, d))
        )
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        for name in sorted(filenames):
            yield name if rel_dir == "." else f"{rel_dir}/{name}"


def _is_binary(path: Path, size: int) -> bool:
    if size == 0:
        return False
    try:
        with open(path, "rb") as fh:
            return b"\0" in fh.read(1024)
    except OSError:
        return True


def scan(
    root: Path,
    max_files: int = MAX_FILES,
    time_limit: float = TIME_LIMIT,
    skip: Iterable[Path] = (),
) -> dict:
    """Scan a project directory and return a metadata summary."""
    start = time.monotonic()
    skip_set = {Path(p).resolve() for p in skip}
    listed: Optional[list] = git.list_files(root)
    candidates = listed if listed is not None else _walk(root)

    skipped: Counter = Counter()
    languages: Counter = Counter()
    configs: set = set()
    files: list = []
    todos: list = []
    todo_total = total_bytes = ignored = 0
    truncated = False

    for rel in candidates:
        if time.monotonic() - start > time_limit:
            truncated = True
            break
        parts = rel.split("/")
        if any(p.lower() in privacy.EXCLUDED_DIRS or p.endswith(".egg-info") for p in parts[:-1]):
            skipped["excluded"] += 1
            continue
        if privacy.is_sensitive_path(rel):
            skipped["sensitive"] += 1
            continue
        full = root / rel
        try:
            st = os.lstat(full)
        except OSError:
            continue
        if stat.S_ISLNK(st.st_mode):
            skipped["symlink"] += 1
            continue
        if not stat.S_ISREG(st.st_mode) or full.resolve() in skip_set or rel in _OUTPUT_NAMES:
            continue
        if full.suffix.lower() in privacy.BINARY_SUFFIXES or _is_binary(full, st.st_size):
            skipped["binary"] += 1
            continue
        if len(files) >= max_files:
            truncated = True
            break

        files.append(rel)
        total_bytes += st.st_size
        lang = LANGUAGES.get(full.suffix.lower())
        if lang:
            languages[lang] += 1
        if parts[-1] in CONFIG_NAMES:
            configs.add(rel)
        if st.st_size > MAX_TEXT_BYTES:
            skipped["large (not scanned for TODOs)"] += 1
            continue
        try:
            with open(full, encoding="utf-8", errors="replace") as fh:
                for lineno, line in enumerate(fh, 1):
                    if not _TODO.search(line):
                        continue
                    hit = classify_task(rel, line)
                    if hit is None:
                        ignored += 1
                        continue
                    todo_total += 1
                    if len(todos) < MAX_TODOS:
                        todos.append((rel, lineno, hit[0], hit[1]))
        except OSError:
            skipped["unreadable"] += 1

    return {
        "name": root.name or str(root),
        "files": files,
        "total_files": len(files),
        "total_bytes": total_bytes,
        "languages": dict(languages.most_common()),
        "configs": sorted(configs)[:20],
        "structure": _structure(files),
        "todos": todos,
        "todo_total": todo_total,
        "ignored_mentions": ignored,
        "skipped": dict(skipped),
        "truncated": truncated,
        "used_gitignore": listed is not None,
    }


def _structure(files: list, limit: int = 60) -> list:
    """Directory outline (two levels) plus top-level file names."""
    top_files, level1, level2 = [], Counter(), Counter()
    for rel in files:
        parts = rel.split("/")
        if len(parts) == 1:
            top_files.append(rel)
            continue
        level1[parts[0]] += 1
        if len(parts) > 2:
            level2[f"{parts[0]}/{parts[1]}"] += 1
    lines = []
    for d in sorted(level1):
        lines.append(f"{d}/ ({level1[d]} files)")
        lines += [f"  {s}/ ({n} files)" for s, n in sorted(level2.items()) if s.startswith(d + "/")]
    lines += sorted(top_files)
    if len(lines) > limit:
        lines = lines[:limit] + [f"... ({len(lines) - limit} more entries)"]
    return lines
