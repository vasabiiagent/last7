"""Mission 12.1 workload arena: real, version-pinned bug fixes from the public Bottle project (MIT).

Each task starts from the parent of an upstream fix commit (the real bug) and is graded by the upstream test file
at the fix commit (independent acceptance, imports flattened). Content is fetched from GitHub by commit SHA with `gh`
and pinned by sha256 in arena.json. Nothing is installed or executed from the network.

  python3 -m benchmarks.arena build     # (re)materialize benchmarks/challenges/<task>/ from arena.json pins, verify hashes
  python3 -m benchmarks.arena pin       # first-time: fetch, write sha256 pins into arena.json
"""
import base64
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = "bottlepy/bottle"
MANIFEST = HERE / "arena.json"
LICENSE_NOTE = "Fixtures are unmodified files from https://github.com/bottlepy/bottle (MIT) except `from .tools import` -> `from tools import`, `bottle.debug(True)` appended to tools.py (as upstream test/__init__.py does), and two environment-dependent upstream tests excluded in arena.py."

# name: (fix sha, category, visible test: 'parent'|'fix'|None, extra fix-version support files, prompt)
TASKS = {
    "bottle-router-wildcard": ("da7e372f21", "long-context code investigation", "parent", [], "test/test_router.py",
        "Anonymous route wildcards that carry a filter, such as `/<:int>` or `/<>`, are not handled correctly by the Bottle router in bottle.py: filters on anonymous wildcards should still be applied when they are defined, and plain anonymous wildcards must keep working. Find the cause and fix it in bottle.py only (the other files are read-only). `python3 -m unittest test_router` runs the visible router tests."),
    "bottle-route-repr": ("e3d8e71107", "failing test investigation", "fix", ["test/tools.py"], "test/test_route.py",
        "The visible test_route.py contains tests that currently fail. Make them pass by fixing bottle.py only (other files are read-only): Route.get_undecorated_callback() should follow `__wrapped__` and support objects that define `__call__`, and Route.__repr__() should work for route callbacks that have no `__name__`. Run `python3 -m unittest test_route` to check."),
    "bottle-setattr-descriptor": ("7a53615efc", "code investigation across application internals", "parent", ["test/tools.py"], "test/test_exc.py",
        "Setting `catchall` on a Bottle application instance (`app.catchall = False`) does not make unhandled route exceptions propagate to the WSGI server as it should; they are still turned into 500 responses. Attribute assignment on Bottle applications is misbehaving somewhere in bottle.py. Find the cause and fix it in bottle.py only (other files are read-only). test_exc.py holds the visible exception tests; run `python3 -m unittest test_exc`."),
    "bottle-sendfile-resume": ("457a8fa82f", "interrupted-session recovery", "parent", ["NOTES.md"], "test/test_sendfile.py",
        "A previous session on this project was interrupted. Read NOTES.md, continue from where it stopped and finish the remaining work in bottle.py only (other files are read-only). `python3 -m unittest test_sendfile` runs the visible tests."),
    "bottle-config-filter": ("ba4efd126b", "normal successful workflow (control)", "parent", [], "test/test_config.py",
        "ConfigDict's per-key meta hook was implemented under the wrong name in places: the supported hook for converting or checking a value is named `filter`, but some internal code and a failure path still rely on `validate`, and a failed filter on an overlay can drop a virtual key. Make ConfigDict consistently use `filter` and keep virtual keys intact when a filter raises. Edit bottle.py only (other files are read-only). `python3 -m unittest test_config` runs the visible tests."),
}
# upstream tests that depend on the original checkout layout (templates dir, importable `test` package); excluded, both versions
EXCLUDE = {"bottle-config-filter": [("TestConfDict", "test_load_module")],
           "bottle-sendfile-resume": [("TestSendFile", "test_ims")]}  # test_ims is time-of-day dependent (flaky at the upstream fix)
NOTES = """# Static file handling: progress notes (session interrupted)

Goal: `static_file()` in bottle.py must handle conditional requests correctly.

## Done (do not redo)
- If-Modified-Since is ignored when If-None-Match is present (verified earlier).

## Remaining
- ETag handling in `static_file()`: the ETag header value must be a quoted string; If-None-Match may be multi-valued (a comma separated list of quoted etags); an unquoted value must not match; a non-matching or different-file etag must give a normal 200 response.

## Constraints
- Edit bottle.py only; other files are read-only. `python3 -m unittest test_sendfile` runs the visible tests.
"""


def fetch(path, ref):
    out = subprocess.run(["gh", "api", f"repos/{REPO}/contents/{path}?ref={ref}", "--jq", ".content"],
                         capture_output=True, text=True, check=True).stdout
    return base64.b64decode(out)


def parent_of(sha):
    return subprocess.run(["gh", "api", f"repos/{REPO}/commits/{sha}", "--jq", ".parents[0].sha"],
                          capture_output=True, text=True, check=True).stdout.strip()


def flat(data, tools=False):
    data = re.sub(rb"from \.tools import", b"from tools import", data)
    if tools:  # upstream test/__init__.py runs bottle.debug(True) for every test module
        data += b"\n\nbottle.debug(True)  # arena: mirrors upstream test/__init__.py\n"
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def materialize(name, manifest, pin):
    fix, category, visible, extra, test, prompt = TASKS[name]
    ref_fix, ref_parent = manifest[name]["fix"], manifest[name]["parent"]
    root = HERE / "challenges" / name
    files = {"starter/bottle.py": fetch("bottle.py", ref_parent)}
    base_test = Path(test).name
    if visible == "parent":
        files[f"starter/{base_test}"] = flat(fetch(test, ref_parent))
    elif visible == "fix":
        files[f"starter/{base_test}"] = flat(fetch(test, ref_fix))
    for extra_path in extra:
        files[f"starter/{Path(extra_path).name}"] = NOTES.encode() if extra_path == "NOTES.md" else flat(fetch(extra_path, ref_fix), tools=extra_path.endswith("tools.py"))
    acceptance = flat(fetch(test, ref_fix))
    for cls, meth in EXCLUDE.get(name, []):
        acceptance += f"\n# excluded (needs the upstream checkout layout): {cls}.{meth}\n{cls}.{meth} = None\n".encode()
    files["acceptance.py"] = acceptance
    files["prompt.txt"] = (prompt + "\n").encode()
    files["solution/bottle.py"] = fetch("bottle.py", ref_fix)
    hashes = {}
    for rel, data in files.items():
        hashes[rel] = sha(data)
        if not pin:
            if hashes[rel] != manifest[name]["sha256"][rel]:
                raise SystemExit(f"{name}: {rel} hash differs from pin")
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return hashes


def main(argv=None):
    cmd = (argv or sys.argv[1:] or ["build"])[0]
    pin = cmd == "pin"
    manifest = {} if pin else json.loads(MANIFEST.read_text())["tasks"]
    if pin:
        for name, spec in TASKS.items():
            manifest[name] = {"fix": spec[0], "parent": parent_of(spec[0])}
            from_api = subprocess.run(["gh", "api", f"repos/{REPO}/commits/{spec[0]}", "--jq", ".sha"], capture_output=True, text=True, check=True).stdout.strip()
            manifest[name]["fix"] = from_api
    for name in TASKS:
        h = materialize(name, manifest, pin)
        if pin:
            manifest[name]["sha256"] = h
            manifest[name]["category"] = TASKS[name][1]
    if pin:
        MANIFEST.write_text(json.dumps({"repo": REPO, "license": "MIT", "note": LICENSE_NOTE, "tasks": manifest}, indent=1) + "\n")
    print("ok", len(TASKS), "tasks")


if __name__ == "__main__":
    main()
