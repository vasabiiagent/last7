# LAST7 v0.8.2: installation integrity

An installation-only release. No engine, benchmark, payment or licensing changes; everything free and MIT.

## Fixed
- **Reliable install:** `curl -fsSL https://raw.githubusercontent.com/vasabiiagent/last7/v0.8.2/scripts/install.sh | sh` installs into a private environment with a compatible Python (3.10+, skipping affected builds), links `last7` into `~/.local/bin`, and runs `last7 doctor`. To read it before running it: `curl -fsSLO <same URL> && less install.sh && sh install.sh`. Upgrade = run it again; roll back = `LAST7_REF=v0.8.1`; remove = `--uninstall`. No sudo; TLS verification is never weakened.
- **Diagnosed failure:** on macOS 26 the Homebrew Pythons observed (3.13.18 and 3.15.2) return an empty `platform.mac_ver()`; pip 26.2.2's bundled truststore crashes on `int('')` before any network access, and pipx fails for every target because it bootstraps pip with its own Python (here 3.15). python.org 3.14 works. The install script skips affected Pythons automatically.
- **`last7 doctor`** reports install state, PATH, stale installs, platform and this failure, each with a one-line fix.

## Unchanged and still true
Weekly quota savings are UNMEASURED; APEX's incremental benefit is not established; no payment to LAST7 has been verified end to end; compatibility is verified only on Claude Code 2.1.311, macOS. See [RELEASE-0.8.1.md](RELEASE-0.8.1.md) and [ECONOMICS.md](ECONOMICS.md).
