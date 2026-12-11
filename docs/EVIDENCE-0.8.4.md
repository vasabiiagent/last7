# v0.8.4 real-world Gateway activation (sanitized)

One live Claude Code session on macOS with LAST7 v0.8.4, `--profile adaptive`, and the exact project-local allow rules printed by `last7 doctor`. Only counts and hashes are published: no transcript, local path, session identifier or credential.

| Check | Result |
|---|---|
| Gateway marker | true |
| Host persistence reference | false |
| Execution error | false |
| Original output SHA-256 | exact match with the retained spill file |
| Gateway results in project stats | 6 -> 7 |
| Recovery integrity | 7/7 |
| Original view | 35,088 characters |
| Reduced view | 27,665 characters |
| Character reduction | 21.16% |
| Additional LAST7 AI requests | 0 |
| New malformed inputs | 0 |
| Offline regression tests (before the session) | 459/459 passed |

**What this shows:** after the 0.8.4 fix, the Gateway engaged in a real session and the original output stayed byte-recoverable.

**What it does not show:** character reduction is not measured token or subscription savings. It is one session, one Mac, one command. An independent second-machine test was not run for this release. Economic figures remain those of the controlled pre-APEX series in [ECONOMICS.md](ECONOMICS.md).
