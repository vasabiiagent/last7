Mission 14.1.2.2: gateway activation.
Root cause 1 (confirmed): the previous canary's wrapper failed with "No module named last7": the harness sandbox denies reads of the source tree that PYTHONPATH named.
  Reproduced locally in sandbox-exec; the 97-byte error length matches "Exit code 1\n<python>: No module named last7". Fixed with a read-only runtime (35 files, manifest + source identity verified, hook re-verifies it).
Live canary 2 (ONE session, $0.0925): the wrapper no longer failed, but the diff was still persisted natively (2,301-byte host preview, no LAST7 marker, no spill dir).
Root cause 2 (reproduced offline, not observed inside the host): the host merges Edit(...) deny rules into sandbox denyWrite, so Edit(.last7) made .last7/runtime/spill unwritable; the wrapper then fails open to the raw output, which the host persists.
  The earlier preflight.json passed only because my simulation ignored this mapping and a prior unsandboxed run had pre-created the spill: a false positive (kept as a negative result).
  preflight_repro.json shows the faithful simulation failing; preflight_fixed.json shows it passing after the G arm denies only .last7/runtime/{events,state,salt,gateway.json}.
No further live session was run: the single authorized canary is spent and failed. The fix is validated only by local simulation.
