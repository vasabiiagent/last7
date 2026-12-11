<h1 align="center"><span style="color:#fb923c">[ LAST7 ]</span></h1>
<h2 align="center">Make every token count.</h2>
<p align="center"><b>Same model. Less waste.</b><br><sub>Limited Usage. Unlimited Ambition.</sub></p>

**LAST7 is a free, local-first tool that trims the large command output your coding agent reads, keeps the exact original recoverable, and makes no AI calls of its own.** MIT, no signup, no telemetry. v0.8.4 *Experimental Early Access*.

| Controlled workload (51 Claude Code sessions, pre-APEX bundle) | Native | + LAST7 | Change |
|---|---|---|---|
| Provider tokens | 105,689 | 69,087 | **-34.6%** |
| API-equivalent est. cost per task | $0.0726 | $0.0540 | **-25.6%** |
| Completion time | 23.4 s | 15.7 s | **-32.9%** |
| Tool calls | 12.2 | 5.1 | **-58.2%** |
| Observed five-hour quota (1-pt readings) | 14 pts | 10 pts | **-28.6%** |

Measured on one workload (reviewing a 35-54 KB `git diff`); about **1.40x** task capacity is a *projection*, not a measurement. **Weekly quota savings are unmeasured**, APEX's added value is unproven, and other workloads may see no benefit. Not a universal claim. Details and negative results: [docs/ECONOMICS.md](docs/ECONOMICS.md).

**Think we're wrong? [Beat our benchmarks in the Public Arena](https://github.com/vasabiiagent/last7/discussions/10)** ([protocol and scoreboard](docs/PUBLIC-ARENA.md)). Wins and losses welcome.

## Install (free, about 20 seconds; needs Python 3.10+)

```sh
curl -fsSL https://raw.githubusercontent.com/vasabiiagent/last7/v0.8.4/scripts/install.sh | sh
```

Prefer to read it first: `curl -fsSLO https://raw.githubusercontent.com/vasabiiagent/last7/v0.8.4/scripts/install.sh && less install.sh && sh install.sh`. No sudo, TLS never weakened, your `~/.last7` data is never touched, a failed upgrade restores the previous install. If `last7: command not found`, add `~/.local/bin` to your PATH (the installer prints the line).

## Quickstart

```sh
last7 doctor     # 1. checks Python, PATH and setup; prints the fix for anything off
last7 demo       # 2. offline, synthetic, no setup
last7 guard install --claude --profile adaptive   # 3. in your project: wire the Claude Code hooks
```

### Installed is not engaged

1. **Installed:** `last7 doctor` is green.
2. **Observing:** the guard hooks are registered in the project; LAST7 reads local measurements.
3. **Gateway engaged:** only when the project's `.claude/settings.local.json` *visibly allows* both an exact read-only command and its LAST7 wrapper. LAST7 never grants permissions and stands down otherwise. `last7 doctor` prints the exact two rules for your project; example shape (copy yours from doctor):

```json
{"permissions": {"allow": ["Bash(git diff HEAD~3 HEAD)", "Bash(<launcher printed by doctor> git diff HEAD~3 HEAD)"]}}
```

Exact commands only: never wildcards, never broad `Bash`, no sandbox changes. Only git diff/log and pytest output of 8,000+ characters is reduced; everything else is delivered unchanged, and any uncertainty fails open. Confirm with `last7 status` and `last7 value`.

**Verified live (v0.8.4, one Mac):** Gateway engaged, original SHA-256 matched the retained spill, 7/7 recoveries, 35,088 -> 27,665 characters (-21.16%), 0 AI requests, 0 new malformed inputs. This is character reduction, *not* measured token savings. [Sanitized evidence](docs/EVIDENCE-0.8.4.md).

## Commands

| Command | Does |
|---|---|
| `last7 doctor` | Diagnose install, PATH, Gateway gates |
| `last7 demo` | Offline synthetic demo |
| `last7 status` | Intelligence status and next action |
| `last7 quota` | Quota readings: measured / estimated / projected, kept separate |
| `last7 value` | What LAST7 did in this project (measured values only) |
| `last7 guard install --claude --profile adaptive` | Enable hooks in this project |
| `last7 buy` | Optional one-time payment page (local) |

More: [docs/USAGE.md](docs/USAGE.md) (checkpoints, Time Machine, handoffs, optimizer).

## Compatibility

| Integration | Status |
|---|---|
| Claude Code 2.1.311 on macOS, Python 3.10+ | **Verified** live |
| Linux / Windows | Test suite in CI; live behavior **unverified** |
| Other Claude Code versions | Unverified; features fail open |
| Codex handoff text | **Experimental**, not verified live |
| Cursor, Antigravity | **Planned**, not available |

## Reproduce

Offline tests: `python3 -m unittest discover -s tests`. Benchmark protocol, six-arm RTK / Context Mode comparison (n=2, including unfavorable and inconclusive results) and commands: [docs/ECONOMICS.md](docs/ECONOMICS.md), [docs/BENCHMARK.md](docs/BENCHMARK.md), raw evidence in `benchmarks/evidence`.

## Security, privacy, rollback

Zero runtime dependencies, zero external AI requests, no telemetry. Originals are saved byte-exact (owner-only, size-capped, 7-day) for recovery. Switch off instantly: `LAST7_NO_REDUCE=1`, `LAST7_NO_GATEWAY=1`; remove per project: `last7 guard uninstall --claude --yes`. Roll back: `LAST7_REF=v0.8.1 sh scripts/install.sh`. Uninstall: `sh scripts/install.sh --uninstall` (or `pipx uninstall last7`), then `last7 guard uninstall --claude --yes` per project.

**Older releases:** upgrade or uninstall with the v0.8.2 installer could use `~/.last7` (LAST7's data folder) as its install folder, so `--uninstall` could delete data. Back up `~/.last7` before upgrading from v0.8.2 or earlier; v0.8.3+ installs to `~/.local/share/last7`. **Known issue:** on macOS 26 the Homebrew Pythons observed (3.13.18, 3.15.2) crash pip/pipx; the installer skips them and picks e.g. python.org 3.14. Details: [SECURITY.md](SECURITY.md), [CHANGELOG.md](CHANGELOG.md).

## Optional: pay $5 only if LAST7 earns it

**Every feature is free. Pay $5 only if LAST7 earns it.** MIT, no signup, no subscription, no paywall, no license key, no artificial limits; payment unlocks nothing; nothing in installation or execution asks for payment, and it never appears in model-facing output. A confirmed on-chain transfer is not proof of who sent it. `last7 buy` opens a local page for one optional 5 USDT payment on **TRC20 (primary)** or **BEP20**. No payment to LAST7 has been verified end to end yet. [docs/PURCHASE.md](docs/PURCHASE.md)

## Early adopters

Try it on real work and share privacy-safe evidence (counts and outcomes, never code, prompts or paths): [docs/EARLY-ADOPTERS.md](docs/EARLY-ADOPTERS.md) · weekly-quota validation protocol included. [Issues](https://github.com/vasabiiagent/last7/issues/new/choose) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)
