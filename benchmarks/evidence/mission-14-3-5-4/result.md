# Mission 14.3.5.4 — pin-triage live proof: STOPPED after 2 of 8 sessions (INCONCLUSIVE; preserved as is)
Frozen order Rx Rp Rp Rx Rp Rx Rx Rp (ABBA BAAB; Rx = APEX hooks, Rp = pre-APEX hooks from the b01a3fc tree). All offline gates passed (preflight.json). Spend $0.5428 of $2.40; 0 further sessions run, no retry, stop rule not relaxed after seeing the outcome.
Stop cause: session 2 (Rp) finished with CLI exit code 1 -> harness status `provider_failure` although all provider checks were true and the independent grader accepted the fix (7/7). The cause of exit 1 is not recorded (raw streams are not persisted); a 12-turn limit is plausible (20 tool calls) but UNCONFIRMED. The runner treats any non-complete status as invalid evidence and stops.

| session | arm | status | accepted | cost | tokens total / uncached | tool calls (bash) | recovery reads | wall s | APEX/hook engagement |
|---|---|---|---|---|---|---|---|---|---|
| 01 | Rx APEX | complete | yes | $0.286 | 252k / 64.2k | 10 (5) | 0 | 23.3 | build.py reduced to 2,155 B with all 3 needles; inventory.py delivered unchanged; spill identical (sha) |
| 02 | Rp pre-APEX | provider_failure (exit 1) | yes | $0.256 | 444k / 48.4k | 20 (6) | 4 | 45.9 | 4 reduced results incl. inventory.py previewed (needles not visible); spills identical (sha) |

n=1 per arm, one of them not a clean session: NO comparative or incremental-value claim is supported. Descriptively only: the pre-APEX session needed 4 recovery reads and 2x the tool calls and wall time, the direction the mechanism predicts; APEX session cost was not lower ($0.286 vs $0.256, and its uncached tokens higher), consistent with the offline note that delivering the dense inventory unchanged costs input tokens. Quota not inferred. Weekly savings UNMEASURED.
Remaining 6 sessions need a decision: (a) continue with `provider_failure` counted as a failed attempt (changes the frozen stop rule), or (b) stop here. Not done without your approval.
