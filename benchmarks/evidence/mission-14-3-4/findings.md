# Mission 14.3.4 — offline audit of Tier 1 (tier1.json), no live sessions

## 5-hour verdict (SAVINGS_SUPPORTED, 28.6%): survives, with limits
- Session audit: 51/51 complete+accepted. A (26 incl. warm-up): no_optimizer_acted, host-persisted output. G (25): gateway marker with trusted sha, spill==sha, no fail-open, not host-persisted, delivered below host limit. Identical plugin inventory both arms. One 5h window (reset constant), 16.8 min span, max gap 26.5 s, 4.4 h before reset.
- Quantization: readings are 1-pt steps. Shared block boundaries telescope: total 24 pts (+-1). A=14, G=10.
  - Distribution-free worst case (all boundary phases adversarial): A-G in [-3, 11]; zero (even reversal) is NOT excluded by arithmetic alone.
  - Independent-phase model (6 boundary terms): SD(A-G error)~1.35 pts, 95% half-width ~2.65 -> A-G in [1.35, 6.65] of 14 => reduction ~10%..47%.
  - Block Welch t (df 4): -48.4%..-8.7% (delta method). Adjacent-pair differences 1,1,1,0,1 (A-G).
  - Constant-rate-per-arm fit to all 51 readings (floor model, unknown phase): feasible only for native 0.535-0.571, adaptive 0.375-0.415 pts/session => reduction 22-34%. Valid only if session-to-session CV is small: model is feasible in 53%/20%/1.7%/0% of simulated runs at CV 0.05/0.1/0.2/0.35, so the data themselves imply CV <~0.15.
  - Null simulation (no effect, CV 0.35/0.6): block-t false "savings" 1.2-1.7%. Test not anti-conservative. Power at the true 28% effect under CV 0.35 is only 39% (CV 0: 100%).
- Conservative statement: ~10% lower bound (probabilistic), ~22% under the constant-rate model; point 28.6%.
- Confounders (not removable offline): single workload (diff-review-c, 35-54 KB diff); native persists large output to host and makes 12.2 vs 5.1 tool calls, so the saving is tied to that mechanism and not general; single 5h window; arm = whole LAST7 reduce+gateway bundle. cost_usd differs by -25.6%/session (corroborates direction, not used for quota); tokens never converted.

## Weekly: UNMEASURABLE stands
Weekly readings 0.51->0.53 (rises at sessions 17 [A] and 42 [A]). Zero displayed movement in G blocks is not zero consumption. Constant-rate feasibility region (grid) includes g>=a (98 of 279 cells; g/a 0..38) => data cannot exclude weekly increase, equality or a large saving. Native weekly rate ~0.02-0.07 pt/session (total 2+-1 over 50).

## Minimum standalone weekly experiment
- Design: ABBA, 4 contiguous runs (2 A, 2 G, equal sessions per run), identical protocol/guards. Weekly boundary readings only (5 readings), account idle, weekly reset not crossed.
- Error: A-G quantization SD ~1.0 pt under null; hard worst case +-5. Decision rule: A-G > 2 pts (>=3).
- Size: 80%+ power for 25% weekly reduction needs ~15 weekly pts in native arm (sim: 11 pts -> 54%, 17 pts -> ~100%); 15% effect needs >25 native pts (60% at 17). Total weekly consumption ~26 pts (A15 + G11) at 25% effect; independent of workload.
- Sessions (rate-dependent, unknowable now): at 0.047 pt/session native ~320/arm (640 total); range 215-650/arm for rate 0.07-0.023. Calibrate A run length by native weekly points (stop first A run at ~+7-8 pts, repeat the same session count for every run) so the length uses control readings only.
- 5h cost: ~0.98 pt/session pair => ~310 5h points (~3 windows, waits between), session wall ~4.6 h at 23/16 s. USD-equivalent cost ~ $40 reported by harness (informational; subscription).
- Passive alternative: zero extra cost, log arm + weekly reading at start/end of ordinary sessions, but task mix confounds, and no daily-weekly-variance data exist to size it; use only as a pilot to estimate native weekly pts/day, not as a verdict.
- Do not run unless a ~26-pt weekly spend is acceptable.
