#!/bin/sh
# LAST7 installer: private virtual environment + one symlink. Read it first; it is short. No sudo, no telemetry, TLS verification untouched.
#   sh scripts/install.sh               install or upgrade (replaces only a venv this script created)
#   sh scripts/install.sh --uninstall   remove it
# Overrides: LAST7_REF (git tag/branch, default v0.8.2), LAST7_SRC (any pip requirement or local path), LAST7_HOME (~/.last7), LAST7_BIN (~/.local/bin)
set -eu
REF="${LAST7_REF:-v0.8.2}"
SRC="${LAST7_SRC:-git+https://github.com/vasabiiagent/last7.git@$REF}"
DEST="${LAST7_HOME:-$HOME/.last7}"
BIN="${LAST7_BIN:-$HOME/.local/bin}"
say() { printf '%s\n' "$*"; }
die() { say "last7 install: $*" >&2; exit 1; }

if [ "${1:-}" = "--uninstall" ]; then
  [ -L "$BIN/last7" ] && case "$(readlink "$BIN/last7")" in "$DEST"/*) rm -f "$BIN/last7";; esac
  [ -f "$DEST/.last7-venv" ] && rm -rf "$DEST"
  say "LAST7 removed (your projects' .last7 folders are untouched)."; exit 0
fi

usable() {   # Python 3.10+, and on macOS one that reports its macOS version (builds that report "" break pip's certificate store; seen in Homebrew 3.13.18 and 3.15.2 on macOS 26)
  "$1" - >/dev/null 2>&1 <<'PY'
import sys, platform
sys.exit(0 if sys.version_info >= (3, 10) and (sys.platform != "darwin" or platform.mac_ver()[0]) else 1)
PY
}
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3 python3.15 /Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 /usr/local/bin/python3.14 /usr/local/bin/python3.13; do
  if command -v "$c" >/dev/null 2>&1 && usable "$c"; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
  say "Note: some Homebrew Pythons on macOS 26 (seen: 3.13.18, 3.15.2) report an empty macOS version, which makes pip crash before installing anything."
  die "no usable Python 3.10+ found. macOS: install Python 3.14 from https://www.python.org/downloads/macos/ and run this again"
fi
if [ -e "$DEST" ] && [ ! -f "$DEST/.last7-venv" ]; then die "$DEST exists and was not created by this script; set LAST7_HOME to another folder"; fi
rm -rf "$DEST"
"$PY" -m venv "$DEST" || die "could not create a virtual environment with $PY"
: > "$DEST/.last7-venv"
"$DEST/bin/python" -m pip install --quiet --disable-pip-version-check "$SRC" || die "pip could not install $SRC (check your network); nothing else was changed"
mkdir -p "$BIN" && ln -sf "$DEST/bin/last7" "$BIN/last7"
say "LAST7 $("$DEST/bin/last7" --version | sed 's/^LAST7 //') installed (Python $("$PY" -c 'import sys;print("%d.%d" % sys.version_info[:2])'))."
case ":$PATH:" in *":$BIN:"*) ;; *) say "Add to your shell profile:  export PATH=\"$BIN:\$PATH\"";; esac
"$DEST/bin/last7" doctor | tail -1
