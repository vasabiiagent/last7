"""Deterministic, evidence-based project detection. Never executes project code.

Only a few small manifests are parsed, and only names (dependency names,
script names) are kept, never file contents.
"""
import json
import re
from pathlib import Path
from typing import Optional

MAX_MANIFEST_BYTES = 256 * 1024

AGENT_FILES = {
    "CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".windsurfrules",
    ".github/copilot-instructions.md",
}
AGENT_PREFIXES = (
    ".claude/agents/", ".claude/skills/", ".claude/commands/", ".codex/", ".agents/",
    ".cursor/rules/",
)
PY_FRAMEWORKS = {"django": "Django", "flask": "Flask", "fastapi": "FastAPI",
                 "pytest": "pytest", "click": "Click", "typer": "Typer"}
JS_FRAMEWORKS = {"react": "React", "next": "Next.js", "vue": "Vue", "svelte": "Svelte",
                 "express": "Express", "vite": "Vite", "jest": "Jest", "vitest": "Vitest",
                 "typescript": "TypeScript", "@angular/core": "Angular"}
TEST_CONFIGS = ("pytest.ini", "tox.ini", "conftest.py", "jest.config.", "vitest.config.",
                "playwright.config.", ".mocharc")
ENTRY_NAMES = {"main.py", "app.py", "manage.py", "__main__.py", "wsgi.py", "asgi.py",
               "index.js", "index.ts", "index.tsx", "main.ts", "main.js", "server.js",
               "server.ts", "main.go", "main.rs", "lib.rs"}


def _read(root: Path, rel: str) -> Optional[str]:
    path = root / rel
    try:
        if path.is_symlink() or path.stat().st_size > MAX_MANIFEST_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _names(text: str) -> set:
    """Package names from requirements-style lines or quoted dependency entries."""
    found = set()
    for m in re.finditer(r"""^\s*["']?([A-Za-z][A-Za-z0-9_.-]*)\s*(?:[<>=!~\[;"',]|$)""", text, re.M):
        found.add(m.group(1).lower().replace("_", "-"))
    return found


def _py_dep_names(root: Path, files: set) -> set:
    names = set()
    text = _read(root, "pyproject.toml") if "pyproject.toml" in files else None
    if text:
        for block in re.findall(r"dependencies\s*=\s*\[(.*?)\]", text, re.S):
            names |= _names(block)
    for req in ("requirements.txt", "requirements-dev.txt"):
        text = _read(root, req) if req in files else None
        if text:
            names |= _names(text)
    return names


def detect(root: Path, files: list) -> dict:
    """Summarize stacks, frameworks, manifests, tests, entry points, agent files."""
    fset = set(files)
    top = {f for f in files if "/" not in f}
    stacks: dict = {}
    frameworks: dict = {}
    manifests, tests, entries, agents = [], [], [], []

    def stack(name: str, evidence: str) -> None:
        stacks.setdefault(name, []).append(evidence)

    def framework(name: str, evidence: str) -> None:
        frameworks.setdefault(name, []).append(evidence)

    # Python
    for m in ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Pipfile"):
        if m in top:
            stack("Python", m)
            manifests.append(m)
    if "Python" not in stacks and any(f.endswith(".py") for f in files):
        stack("Python", ".py files")
    for dep in sorted(_py_dep_names(root, fset)):
        if dep in PY_FRAMEWORKS:
            framework(PY_FRAMEWORKS[dep], "listed as a Python dependency")
    text = _read(root, "pyproject.toml") if "pyproject.toml" in top else None
    if text:
        if "[project.scripts]" in text or "[tool.poetry.scripts]" in text:
            entries.append("pyproject.toml (console scripts declared)")
        if "[tool.pytest" in text:
            tests.append("pyproject.toml ([tool.pytest])")

    # JavaScript / TypeScript / React
    if "package.json" in top:
        manifests.append("package.json")
        stack("JavaScript", "package.json")
        raw = _read(root, "package.json")
        try:
            pkg = json.loads(raw) if raw else {}
        except ValueError:
            pkg = {}
        if isinstance(pkg, dict):
            deps = {}
            for key in ("dependencies", "devDependencies", "peerDependencies"):
                if isinstance(pkg.get(key), dict):
                    deps.update(pkg[key])
            for dep, label in JS_FRAMEWORKS.items():
                if dep in deps:
                    if label == "TypeScript":
                        stack("TypeScript", "typescript dependency")
                    else:
                        framework(label, "package.json dependency")
            scripts = pkg.get("scripts")
            if isinstance(scripts, dict):
                known = [k for k in ("start", "dev", "build", "test", "lint") if k in scripts]
                if known:
                    entries.append("package.json scripts: " + ", ".join(known))
            for key in ("main", "module"):
                if isinstance(pkg.get(key), str):
                    entries.append(f"package.json {key}: {pkg[key][:80]}")
    if "tsconfig.json" in top:
        stack("TypeScript", "tsconfig.json")
        manifests.append("tsconfig.json")
    elif "package.json" not in top and any(f.endswith((".ts", ".tsx")) for f in files):
        stack("TypeScript", ".ts files")

    # Rust
    if "Cargo.toml" in top:
        stack("Rust", "Cargo.toml")
        manifests.append("Cargo.toml")
        text = _read(root, "Cargo.toml") or ""
        if "[workspace]" in text:
            entries.append("Cargo.toml (workspace)")
    # Go
    if "go.mod" in top:
        stack("Go", "go.mod")
        manifests.append("go.mod")
    for other in ("pom.xml", "build.gradle", "Gemfile", "composer.json"):
        if other in top:
            manifests.append(other)

    for f in sorted(files):
        name = f.rsplit("/", 1)[-1]
        depth = f.count("/")
        if name in ENTRY_NAMES and depth <= 2:
            entries.append(f)
        if f.startswith("cmd/") and name == "main.go":
            entries.append(f)
        if any(name.startswith(t) for t in TEST_CONFIGS) and depth <= 1:
            tests.append(f)
        if f in AGENT_FILES or f.startswith(AGENT_PREFIXES):
            agents.append(f)
    for d in ("tests/", "test/", "__tests__/", "spec/"):
        if any(f.startswith(d) for f in files):
            tests.append(d)

    def uniq(xs: list, cap: int = 12) -> list:
        return list(dict.fromkeys(xs))[:cap]

    return {
        "stacks": [{"name": k, "evidence": uniq(v, 3)} for k, v in sorted(stacks.items())],
        "frameworks": [{"name": k, "evidence": uniq(v, 2)} for k, v in sorted(frameworks.items())],
        "manifests": uniq(manifests),
        "test_config": uniq(tests),
        "entry_points": uniq(entries),
        "agent_files": uniq(agents, 20),
    }
