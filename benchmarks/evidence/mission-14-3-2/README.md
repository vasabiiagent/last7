# Mission 14.3.2: native-Claude quota calibration (prepared, NOT run)

Run from a plain terminal (Terminal.app / iTerm), with every Claude Code session, desktop app and other device signed in to this account closed or idle (Docker must be running for the independent grader):

    cd /Users/fxteam/last7 && python3 -B -m benchmarks.calibrate run --attest-account-idle --out benchmarks/evidence/mission-14-3-2/calibration.json

Re-analyse any saved file offline: `python3 -B -m benchmarks.calibrate analyze benchmarks/evidence/mission-14-3-2/calibration.json`

- Workload: `diff-review-c` (54 KB git diff review), independent grader (6 tests), arm A = native Claude Code, same harness gate and sandbox, model/effort fixed by the harness.
- Per session: 12 turns, 240 s, $0.30 API-equivalent. Whole run: <= 8 sessions, <= $1.20. Subscription sign-in only (checked before every session).
- Stops at: 8 sessions | >= 10 observed 5-hour points since the baseline | invalid evidence (non-complete session, unconfirmed provider setup, missing reading, window reset, another Claude process found) | budget.
- Measurement: each session's last host `rate_limit_event` (raw floats). Session 1 is the baseline; deltas are between consecutive sessions. Consumption comes only from these readings (never tokens or cost). Failed sessions stay in the accounting.
- Output: per-session readings, 5-hour and weekly analysed separately (MEASURED only if the window total spans >= 3 resolution steps and has no reset/decrease), points per accepted task and per session as intervals (+-2 steps endpoint uncertainty), and the recalculated minimum Native-vs-Adaptive experiment. Calibration alone claims no savings.
- Refuses to run inside Claude Code (env markers) or without `--attest-account-idle`.
- Expected (not promised): at ~1 pt/session the run stops after 8 sessions with ~7 observed points (MEASURED, wide interval); at <0.4 pt/session it ends UNMEASURABLE for the 5-hour window and certainly for the weekly one.
