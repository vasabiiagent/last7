Mission 14.1.2b (offline only, no live session): pre-execution gateway (`guard hook --gateway` + `guard exec`), arm G prepared against RTK D1.
Live compatibility of the rewritten command (host permission check, sandbox exec, spill write inside the sandbox) is UNPROVEN.
Failure path: pytest only, wrapper keeps the exit status; stdout/stderr ordering is not interleaved as natively.
Offline numbers: offline.json (bytes, exit status, wall time, exact recovery, preservation) and preflight.json (live-arm readiness gates).
