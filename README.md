<h1 align="center"><span style="color:#fb923c">[ LAST7 ]</span> Make your AI last longer</h1>
<p align="center"><b>Free. Local-first. MIT. v0.8.3 Experimental Early Access.</b><br>Trims what your coding agent reads, keeps the exact original recoverable, makes no model calls of its own.</p>
<p align="center">
<img alt="MIT" src="https://img.shields.io/badge/license-MIT-fb923c">
<img alt="free forever" src="https://img.shields.io/badge/every%20feature-free-fb923c">
<img alt="zero runtime dependencies" src="https://img.shields.io/badge/runtime%20deps-0-fb923c">
<img alt="no external AI requests" src="https://img.shields.io/badge/external%20AI%20requests-0-fb923c">
</p>

## Install (free, about 20 seconds)

```sh
curl -fsSL https://raw.githubusercontent.com/vasabiiagent/last7/v0.8.3/scripts/install.sh | sh
last7 doctor      # checks Python, PATH and your setup; prints the fix if anything is off
last7 demo        # see it work, offline, no setup
```

**Inspect first, then run:** `curl -fsSLO https://raw.githubusercontent.com/vasabiiagent/last7/v0.8.3/scripts/install.sh && less install.sh && sh install.sh`. The script is short and readable ([scripts/install.sh](scripts/install.sh)): it picks a compatible Python, makes a private environment in `~/.local/share/last7` (your data in `~/.last7` is never touched; a failed upgrade restores the previous install), links `~/.local/bin/last7`, and never uses sudo or weakens TLS. Prefer to do it yourself? `pipx install git+https://github.com/vasabiiagent/last7.git@v0.8.3` or `uv tool install git+https://github.com/vasabiiagent/last7.git@v0.8.3` work when your pipx/uv is healthy.

Then, in a project: `last7 guard install --claude --profile adaptive` · `last7 value` (what LAST7 did here) · `last7 buy` (optional, never required).

**Upgrade:** run the install line again. **Uninstall:** `sh scripts/install.sh --uninstall` (or `pipx uninstall last7`), then `last7 guard uninstall --claude --yes` in any project you enabled it in.

**Needs:** Python 3.10+ (tested on python.org 3.14) and macOS (verified); Linux and Windows run the test suite in CI, but live Claude Code behavior there is unverified. **Known issue (macOS 26):** the Homebrew Pythons observed here (3.13.18 and 3.15.2) report an empty macOS version, so pip 26.2.2 (and therefore pipx) crashes before installing anything (`ValueError: invalid literal for int()` in pip's certificate store). It is not a LAST7 or certificate problem and TLS is never weakened. The install script skips such Pythons and uses another one (for example python.org 3.14); with pipx, point it at a working Python.

**If something fails:** `last7: command not found` → add `~/.local/bin` to PATH (the installer prints the line; `last7 doctor` repeats it) or run `~/.local/share/last7/bin/last7 doctor`. "requires a different Python" → install Python 3.10+ from python.org. `last7 doctor` prints the fix for each problem, including a stale older install.

**Roll back a release:** `LAST7_REF=v0.8.1 sh scripts/install.sh`. **Switch off instantly:** `LAST7_NO_REDUCE=1`, `LAST7_NO_GATEWAY=1`. Every optimizer fails open: when anything is uncertain, your output is delivered unchanged.

## Compatibility (what is verified, and what is not)

| Integration | Status |
|---|---|
| Claude Code 2.1.311 on macOS, Python 3.10+, `Bash` tool: reducer, gateway, quota readings | **Verified** (live sessions; evidence in `benchmarks/evidence`) |
| Unit and harness suites on Linux, macOS and Windows | CI matrix (see `.github/workflows/ci.yml`); live behavior on Linux and Windows **not verified** |
| Other Claude Code versions | **Unverified**: hook behavior may change; features fail open |
| Handoff text for Codex (`last7 continue --for codex`, agent kit files) | **Experimental**: generated text and skills only, not verified in live Codex sessions |
| Cursor, Antigravity | **Planned**, not available. Not claimed to work. |

## Measured economics (one workload family, stated plainly)

Reviewing a 35-54 KB `git diff` with Claude Code, independent grader, 51 sessions (26 native, 25 LAST7), all accepted. Cost is the harness's API-equivalent estimate under subscription authentication.

| | Native Claude | Claude + LAST7 | change |
|---|---|---|---|
| Cost per accepted task | $0.0726 | $0.0540 | -25.6% |
| Completion time | 23.4 s | 15.7 s | -32.9% |
| Provider tokens | 105,689 | 69,087 | -34.6% |
| Tool calls | 12.2 | 5.1 | -58.2% |
| Five-hour quota (account-wide, 1-pt readings) | 14 points | 10 points | -28.6% (audited lower bound ~10%) |

Projection, not measurement: at that consumption the same window fits about 1.40x as many such tasks (1.11x-1.28x at the audited bounds). **Weekly savings are unmeasured.** These results are for the pre-APEX reduce+gateway bundle; **APEX (v0.8.1 precision rules) has no demonstrated advantage yet** (offline only; one live targeted run was inconclusive). Not a universal claim: other workloads may show no engagement or a loss. Full claim ledger, six-arm comparison against RTK and Context Mode (n=2), negative results and reproduction commands: [docs/ECONOMICS.md](docs/ECONOMICS.md), [demo](docs/examples/economics-demo.html). Security model: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

`last7 quota apex` shows the advisory profile and measured / estimated / projected capacity separately. **Help validate weekly savings (unmeasured today):** [independent validation protocol](docs/EARLY-ADOPTERS.md#independent-validation-consenting-users-weekly-quota). The landing page: `python3 -m http.server -d site 8000`, then open http://localhost:8000.

## The problem, and what LAST7 does

AI coding agents run into limits: a usage quota, a full context window, repeated work, and sessions that end mid-task. LAST7 reads only local measurements, labels every number by how it was obtained, and turns them into one next action. It never blocks a tool, bypasses a limit, or calls an AI service.

```sh
last7                    # intelligence status: HEALTHY / CAUTION / CRITICAL / UNKNOWN + next action
last7 preserve --goal "..." --next "..."   # save progress as a local checkpoint (add --snapshot for a Time Machine snapshot)
last7 continue --for codex                 # compact, untrusted-labelled handoff for any agent
last7 share                                # preview a privacy-safe progress receipt; save only with --approve --output FILE
last7 status --demo                        # offline demo, clearly labelled synthetic
```

Quota, context and freshness readings are verified live on Claude Code (interactive session, one maintainer test) and need `last7 init`; without them LAST7 reports UNKNOWN rather than guessing. Codex usage monitoring is unsupported and Cursor has no usage source: they can use `continue` handoffs only. A sample share receipt is in [docs/examples/share-receipt.md](docs/examples/share-receipt.md). Thresholds are configurable with `LAST7_QUOTA_CAUTION`, `LAST7_QUOTA_CRITICAL`, `LAST7_CONTEXT_CAUTION`, `LAST7_CONTEXT_CRITICAL`. Token savings are not measured or claimed. See the [compatibility matrix](docs/COMPATIBILITY.md) and [release notes](docs/RELEASE-0.7.0.md).

## Time Machine

Agents edit fast and sometimes break things. LAST7 records what your project looked like, so you can look back and recover.

- **Record:** `last7 snapshot` for a manual snapshot, or opt in to `last7 record` (Ctrl-C stops it). Content is deduplicated, SHA-256 verified and size-bounded.
- **Timeline:** `last7 timeline` lists real recorded snapshots with times and changed-file counts.
- **Replay:** `last7 replay --open` builds an interactive offline dashboard with a slider, play/pause and added/modified/deleted counts. `last7 replay --share` strips paths, labels and snapshot IDs. See the [synthetic example page](docs/examples/timemachine-replay.html) (download and open locally).
- **Recover safely:** `last7 rewind <id>` previews and verifies a snapshot. `last7 rewind <id> --to ../restored --yes` restores only into a new, empty directory outside your project. It never overwrites the original or runs recovered code, and the browser page cannot restore files.

Real output of `last7 timemachine-demo` (fake project in a temporary directory; **all data is synthetic**):

```text
Make every token count.

SYNTHETIC DEMO: fake project in a temporary directory; no real data.

1. Original state     -> snapshot 2de782162071 (2 files; .env excluded)
2. Modified           -> snapshot 50b8f81148c3 (2 files changed)
3. Recorded timeline:
   ID            TIME                  CHANGED  FILES  KIND
   2de782162071  2026-12-07 21:52:42         2      2  manual  original
   50b8f81148c3  2026-12-07 21:52:42         2      3  manual  after edits
4. Isolated recovery  -> .../recovered
   recovered app.py: print('v1')
   original  app.py: print('v2 - broken') (untouched)
```

Only history recorded *after* your first snapshot is recoverable. `.env`, key and credential files (by name), symlinks, binaries and Git-ignored files are skipped, but file **contents are not scanned**: secrets hardcoded in ordinary source files are stored locally. `.last7/` is self-ignored by Git; keep it private. See [usage](docs/USAGE.md#time-machine-v060).

## Quick start

**Prerequisites:** Python 3.10+ and Git (needed only to install from GitHub). Claude Code is needed only for the usage features below.

```sh
# With pipx (recommended)
pipx install git+https://github.com/vasabiiagent/last7.git@v0.8.3
last7 status --demo           # offline synthetic demo, no setup
last7 init                    # in your project: enable local Claude Code usage observation
last7                         # your intelligence status

# Without pipx: run straight from source
git clone --branch v0.8.3 https://github.com/vasabiiagent/last7.git
cd last7 && python3 -m last7 timemachine-demo
```

In your own project:

```sh
last7 snapshot "before refactor"
last7 record --yes            # optional, opt-in; Ctrl-C to stop
last7 timeline
last7 replay --open           # or: last7 replay --share
last7 rewind <id>             # preview; add --to ../restored --yes to recover
```

Add `.last7/` to your `.gitignore` if you track a custom ignore policy (LAST7 also self-ignores it). Windows: use `py -3 -m last7 ...` for the source route.

## Also in LAST7

- **Context recovery and agent handoffs:** `last7 checkpoint --goal "..." --next "..."`, then `last7 resume` in the next session or agent. Notes are labelled unsigned and untrusted.
- **Claude Code usage insights:** `last7 init`, `last7 live`, `last7 report` show what Claude Code consumed and which operations repeated, with an optional shareable `last7 receipt`. Run `last7 demo` for an offline preview of synthetic data.
- Guard hooks and objectives are opt-in and advisory. Savings are measured on one workload family only; see [the economics](docs/ECONOMICS.md) and [the older evidence](docs/EFFICIENCY.md). Quota readings are account-wide, and detector findings can be heuristic.

### Usage dashboard demo

This excerpt was captured from `last7 demo` in an 80-column terminal. All demo measurements are synthetic.

```text
DEMO DATA / LIVE DASHBOARD
[/7] LAST7  /  Demo live dashboard
Make every token count.  v0.8.3

+------------------------------------+  +------------------------------------+
| ACCOUNT CAPACITY                   |  | SESSION                            |
| 5-hour  [####------] 42% used      |  | Claude Code / Example model        |
|   Reset 2027-01-15T10:00:00Z       |  | Context  32%                       |
| Weekly  [##--------] 18% used      |  | Cost estimate  $0.2100             |
|   Reset 2027-01-18T08:00:00Z       |  |                                    |
| Read 2027-01-15T08:00:00Z          |  |                                    |
+------------------------------------+  +------------------------------------+

+------------------------------------+  +------------------------------------+
| OBSERVED ACTIVITY                  |  | ADVISORIES & RECOVERY              |
| Tool operations  6 / Failed  1     |  | Advisories  1 / Extra repeats*  4  |
| Guard (on disk)  example           |  | Objectives  [#####-----] 1/2       |
| configuration                      |  | Checkpoints  0                     |
+------------------------------------+  +------------------------------------+

* Detector estimate   |   last7 report
```

Run `last7 demo --html report.html --svg receipt.svg` to generate both exports from the bundled fixture. [Open the example report source](docs/examples/report.html).

![LAST7 intelligence receipt generated by the synthetic demo](docs/examples/receipt.svg)

Quota readings are account-wide, and the HTML report labels them as historical. Detector findings can be heuristic. Savings are measured on one workload family only (see docs/ECONOMICS.md); weekly quota savings are unmeasured.

Python 3.10+ and Git are required for the Git-based installation command. Once installed, LAST7 has zero runtime dependencies. Git is optional at runtime. Claude Code is needed for live usage and tool observations. LAST7 makes no external AI requests and sends no telemetry.

## Install, update and remove

If pipx is unavailable, install it with your platform's package manager, such as `brew install pipx` on macOS, or use the [pipx installation guide](https://pipx.pypa.io/stable/installation/). If the shell cannot find a pipx-installed executable, follow pipx's PATH instructions or run the executable using its full path. LAST7 setup makes no system Python or global PATH changes.

To install into a dedicated virtual environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install git+https://github.com/vasabiiagent/last7.git@v0.8.3
.venv/bin/last7 init
```

On Windows use `py -3 -m venv .venv` and the executables in `.venv\Scripts\`, such as `.venv\Scripts\last7.exe`.

Examples pin the v0.8.3 tag. Drop `@v0.8.3` to track the default branch:

```sh
pipx install git+https://github.com/vasabiiagent/last7.git@v0.8.3
```

Update with `pipx install --force git+https://github.com/vasabiiagent/last7.git@<newer-tag>` or the virtual environment's `python -m pip install --upgrade git+https://github.com/vasabiiagent/last7.git@v0.8.1`. After relocating or replacing an environment, rerun `last7 init` to update the launcher path.

Run `last7 uninstall --dry-run` in each configured project, then `last7 uninstall` to approve project integration removal. Run `pipx uninstall last7` to remove the package, or use `python -m pip uninstall last7` inside the installation environment. Checkpoints, reports and locally recorded observations are kept.

## Optimizer (opt-in, advisory)

`last7 guard install --claude --optimize` enables advisory-only guidance. Read reuse requires a successful text response with verified line coverage and a matching bounded file snapshot. Unknown response formats and changed files do not qualify. LAST7 stores fingerprints and coverage, and the hook leaves tool permissions and results alone. Reinstall existing opt-in hooks to record the new coverage evidence.

**Active loop prevention (opt-in, v0.8.0).** `last7 guard intervene --on` makes the pre-tool hook deny, once, a Bash command that already failed 3+ times identically with no edit or other change in between, using Claude Code's documented `permissionDecision: "deny"` with a short reason. Retrying unchanged is then allowed; `last7 guard intervene --allow-once` overrides explicitly and `last7 guard intervene --off` restores advisory-only mode. LAST7 never runs alternatives or grants permissions, and exempts network, service, credential, VCS-recovery and verification commands. Savings are not measured: `last7 guard status --json` reports observed denials, overrides, what the agent did next and hook overhead only.

Claude Code Guard is fixture-tested. Codex has a fixture-tested experimental normalization helper outside the installed hook path. Cursor can use the provider-neutral checkpoint and text handoff workflow. Checkpoints label stored notes as unsigned and untrusted. [Compatibility matrix](docs/COMPATIBILITY.md)

The historical recovery pilot showed lower estimated cost and wall time on average, with one additional completed pair showing worse results. Waste prevention showed no reduction in repeated operations and took longer on average. These exploratory observations do not support general savings claims. [Reconciled evidence and limitations](docs/EFFICIENCY.md) · [Pinned competitor comparison](docs/AUDIT-0.5.0.md#competitors-and-native-recovery)

## v0.8.0 Early Access: active loop prevention (opt-in, experimental)

v0.8.0 adds three **experimental** capabilities on top of the advisory optimizer: an opt-in circuit breaker for repeated identical failures, waste advisories (redundant searches, oversized outputs) and a precision next-action ladder. **Advisory mode stays the default. Active intervention is off until you run `last7 guard intervene --on`.**

```sh
python3 docs/examples/circuit-breaker-demo.py   # about 1 second, offline, real hook code on a synthetic fixture
```

The demo is a controlled demonstration, not a live agent session, and it measures nothing about savings.

**Evidence status, stated plainly.** The benchmark harness is validated; economic benefit is **not** proven. In the four-session A/B run on one task, all sessions passed independent acceptance, and LAST7 produced zero advisories and zero interventions because the task gave it nothing to act on. The first arm-A session had a cold cache (10,140 cache-creation tokens against about 3,950 in the other three), which accounts for its higher estimated cost; the warm sessions cost the same within $0.0004, plus about 0.8 to 0.9 s of hook time for LAST7. There is **no live evidence that the circuit breaker prevents cost**, and no competitor was tested. [Methodology, results and limitations](docs/RELEASE-0.8.0.md)

**Early adopters wanted.** Try it on real work and share privacy-safe evidence (counts, estimated costs and outcomes, never code, prompts or paths): see [how to contribute evidence](docs/RELEASE-0.8.0.md#contribute-evidence). Install the pre-release with `pipx install git+https://github.com/vasabiiagent/last7.git@v0.8.3` (see Quick start).

## v0.8.1 (experimental): faster hooks, clearer breaker guidance

The hook engine is about 54% faster per call (median about 62 ms to about 28 to 30 ms, measured offline), and the circuit breaker's deny message now gives short, class-aware guidance instead of inviting an unchanged retry. **Savings in tokens, cost or quota remain unproven**: every live comparison so far was inconclusive because LAST7 had nothing to act on, and a replay of real local sessions found no repeated failures, redundant reads or oversized outputs. [Release notes and all results](docs/RELEASE-0.8.1.md) · [Opt-in, local-only Early Adopter program](docs/EARLY-ADOPTERS.md)

## Learn more

- [Command reference and measurement details](docs/USAGE.md)
- [Handoff and receipt schemas](docs/SCHEMA.md)
- [Agent Kit](docs/AGENT_KIT.md)
- [Benchmark and live verification protocol](docs/BENCHMARK.md)
- [v0.8.0 release notes, methodology and limitations](docs/RELEASE-0.8.0.md)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT License](LICENSE)

## Optional: pay $5 only if LAST7 earns it

**Every feature is free**, forever, MIT: no account, key, trial, limit or network connection to LAST7 is ever needed, and nothing in installation or execution asks for payment. If it earns its place in your workflow, `last7 buy` opens a page **on your own machine** for one optional payment of **5 USDT**, on **TRON (TRC20, default)** or **BNB Smart Chain (BEP20)**: address, QR code, and a Verify button that makes read-only requests to a public blockchain node only when you press it (no wallet connection, no signatures, no private keys, no telemetry). A confirmed transfer is a public on-chain fact, **not proof of who sent it**; LAST7 keeps a local note and shows a small badge (`last7 believer`); every feature is identical with or without it. Use the network you chose only: funds sent on another network may be unrecoverable. Each network switches on only after its own receiving-wallet confirmation; both receiving addresses are owner-confirmed. No payment has been received or verified end to end yet. Details and limits: [docs/PURCHASE.md](docs/PURCHASE.md).

Feedback and bugs: [open an issue](https://github.com/vasabiiagent/last7/issues/new/choose) or see [Contributing](CONTRIBUTING.md).
