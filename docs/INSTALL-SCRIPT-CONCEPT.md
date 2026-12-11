# Install script concept (NOT published; no hosting is set up)

Goal: a one-liner that is as safe as reading the script. It would be a plain file in this repository, never fetched-and-piped by default; the recommended path stays `pipx install git+https://github.com/vasabiiagent/last7.git`.

```sh
#!/bin/sh
# install.sh: installs LAST7 with the first available tool, then runs `last7 doctor`. Reads nothing from your system beyond tool names.
set -eu
REPO="git+https://github.com/vasabiiagent/last7.git"
say() { printf '%s\n' "$*"; }
command -v python3 >/dev/null 2>&1 || { say "LAST7 needs Python 3.10+. macOS: brew install python"; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' || { say "Python 3.10+ required (found $(python3 -V)). macOS: brew install python"; exit 1; }
if command -v pipx >/dev/null 2>&1; then pipx install --force "$REPO"
elif command -v uv >/dev/null 2>&1; then uv tool install --force "$REPO"
else python3 -m venv "$HOME/.last7" && "$HOME/.last7/bin/pip" install --quiet "$REPO" && say "Installed. Add $HOME/.last7/bin to your PATH."; fi
last7 doctor 2>/dev/null || python3 -m last7 doctor || "$HOME/.last7/bin/last7" doctor
```

Rules if it is ever published: print every command before running it; no `sudo`; no network calls except the package fetch; no telemetry; a checksum of `install.sh` listed in the release notes; users can always read it first. Nothing here changes the free, MIT, zero-dependency product.
