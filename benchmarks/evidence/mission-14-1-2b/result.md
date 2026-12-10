Mission 14.1.2b (offline only, no live session): pre-execution gateway (`guard hook --gateway` + `guard exec`), arm G prepared against RTK D1.
Live compatibility of the rewritten command (host permission check, sandbox exec, spill write inside the sandbox) is UNPROVEN.
Failure path: pytest only, wrapper keeps the exit status; stdout/stderr ordering is not interleaved as natively.
Offline numbers: offline.json (bytes, exit status, wall time, exact recovery, preservation) and preflight.json (live-arm readiness gates).

Mission 14.1.2.1: offline improvements (offline2.json, preflight2.json), then ONE live gateway canary (canary.json): VALIDATION FAILED, no further sessions.
The model's `git diff` call returned a 97-byte error twice (rewritten command did not deliver output); no LAST7 marker, no spill, 2 harness rejections after fallback to Read.
Probable cause (not confirmed from the stream, which stores no error text): the harness sandbox denies reads of /Users/fxteam/last7, the PYTHONPATH the wrapper needs outside site-packages.
Accepted 7/7 through native Reads; cost $0.113. This is NOT evidence for or against the gateway's value.
