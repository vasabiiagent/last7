# Benchmark arena (Mission 12.1)

Real, version-pinned bug fixes from the public [Bottle](https://github.com/bottlepy/bottle) project (MIT). Each task starts from the parent of an upstream fix commit and is graded by the upstream test file at the fix commit, in the digest-pinned Docker grader. Pins and sha256 hashes: `benchmarks/arena.json`. Rebuild and verify: `python3 -m benchmarks.arena build` (needs the `gh` CLI; fetches by commit SHA).

| Task | Upstream fix | Category |
|---|---|---|
| bottle-router-wildcard | da7e372f21 | long-context code investigation (`bottle.py` is about 4,000 lines) |
| bottle-route-repr | e3d8e71107 | failing-test investigation (visible failing tests) |
| bottle-setattr-descriptor | 7a53615efc | code investigation across application internals |
| bottle-sendfile-resume | 457a8fa82f | interrupted-session recovery (NOTES.md progress file) |
| bottle-config-filter | ba4efd126b | normal successful workflow (control) |

Modifications to upstream files: `from .tools import` becomes `from tools import`; `bottle.debug(True)` is appended to `tools.py` (upstream `test/__init__.py` does this); two environment-dependent upstream tests are excluded (`test_load_module`, a time-of-day dependent `test_ims`). Each task was validated three times in Docker: the starter fails acceptance, the upstream fix passes.

**Not covered by real workloads:** large terminal output and multi-file project layouts. The harness handles single-file deliverables with flat read-only references, and none of the selected fixes naturally produces large output. Do not describe the arena as covering them.

## Execution plan (needs approval; nothing here has been run live)

Limits proposed for the arena (larger than earlier runs because of file size): model `claude-sonnet-5-5`, low effort, 20 turns, 400 s, $0.80 estimated cap per session, subscription only, sandbox and Docker grader unchanged.

1. **Screening, 4 sessions, worst case $3.20.** Two matched pairs, A (native) and C (LAST7 active): router-wildcard A then C, route-repr C then A.
2. **Replicated benchmark, 20 sessions, worst case $16.00, only after screening and approval.** 5 tasks x {A, C} x 2 replicates, order alternating. Can be extended with arm V (published v0.8.0) and, only after review and approval, RTK or Context Mode.

```sh
export LAST7_GRADER_IMAGE=python@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612
python3 -c "from benchmarks import competitive as c; print(c.prepare_arena('OUT','screening')['plan_root'])"   # or 'replicated'
python3 -m benchmarks.run run ROOT <trial-id> --execute-subscription        # one trial at a time, in plan order
python3 -c "from benchmarks import competitive as c; import json; print(json.dumps(c.token_reduction('ROOT'), indent=1))"
```

## Measurement protocol

- Tokens: provider-reported `result.usage` (input, output, cache read, cache write). Input and cache counts equal the per-message sums in the stream; per-message output counts are streamed partials, so only `result.usage` is used. Total processed = input + output + cache read + cache write; uncached = input + output + cache write. Cost is the CLI's `total_cost_usd` estimate.
- Target: a 30% lower total-processed-token count is supported only if every valid pair (both arms accepted) is at least 30% lower, and even then it is preliminary until independently replicated. Avoided bytes, denials and estimates never count.
- Quota: recorded per session from the stream's `rate_limit_event` and, for interactive runs, the statusline fields `rate_limits.five_hour` / `seven_day` (project-local collector `benchmarks/quota.py`). A delta counts only if both observations are present, the window did not reset, it spans at least three resolution steps and no other account activity occurred. Today it is **UNMEASURABLE**: the observed resolution is 0.01 while a session moves it by well under that, and this orchestrating session shares the account.
