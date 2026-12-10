# Mission 14.3.3: Native vs LAST7 ADAPTIVE quota experiment (prepared, NOT run)

Frozen protocol: `protocol.json` (sha256 inside; derived from `mission-14-3-2/calibration.json`: p = 0.571 pts/session, interval 0.286-0.857, excess session CV ~0.35).
Run from a plain terminal with every Claude Code session, desktop app and other device on this account closed; Docker running.

Tier 1 (decides an effect of ~50% or more): 1 warm-up + 5 blocks x 5 sessions per arm = 51 sessions, expected ~$3.6, ~22-29 five-hour points, budget cap $5.00

    cd /Users/fxteam/last7 && python3 -B -m benchmarks.calibrate experiment --attest-account-idle --blocks-per-arm 5 --per-block 5 --budget 5.00 --out benchmarks/evidence/mission-14-3-3/tier1.json

Tier 2 (only if Tier 1 is inconclusive and you still need 30%): 1 + 6 x 9 per arm = 109 sessions, expected ~$7.7, ~53-62 points, budget cap $11.10

    cd /Users/fxteam/last7 && python3 -B -m benchmarks.calibrate experiment --attest-account-idle --blocks-per-arm 6 --per-block 9 --budget 11.10 --out benchmarks/evidence/mission-14-3-3/tier2.json

Per session: 12 turns, 240 s, $0.30 (hard). Order: warm-up A, then A G G A A G G A A G (ABBA repeated). Re-analyse: `python3 -B -m benchmarks.calibrate analyze benchmarks/evidence/mission-14-3-3/tier1.json`
Stops: all sessions done | any invalid evidence (other Claude process, >180 s gap, missing reading, G without gateway marker/exact spill, window reset) | 3 consecutive rejected sessions | budget | warm-up shows < max(50, 0.75*sessions) points of headroom or too little time to the 5-hour reset (nothing else is run: wait for a fresh window).
Verdict per window: SAVINGS_SUPPORTED / HIGHER_CONSUMPTION only if the 95% interval of the block-rate difference excludes 0; otherwise NO_DETECTABLE_DIFFERENCE (inconclusive); UNMEASURABLE when the data cannot support it. Weekly is analysed on its own readings.
