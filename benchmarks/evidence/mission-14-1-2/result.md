Mission 14.1.2: STOPPED ON INVALID EVIDENCE after 2 of 4 sessions ($0.1698 of $1.20).
- D1 (RTK) engaged for real: model received an 8.6 KB view of the 35.6 KB diff, review accepted 7/7, $0.0761, 22 s, 6 tool calls, 1 read after the diff.
- R (LAST7) did NOT engage: Claude Code 2.1.311 persisted the 35.6 KB Bash result natively (2.3 KB preview + file path), and the LAST7 hook skips results that carry persistedOutputPath. The session was also flagged protocol_mismatch (provider workspace check). Accepted 7/7, $0.0937, 31 s, 9 tool calls, 4 recovery reads. It measures native persistence, not LAST7, and is not a valid R observation.
- Harness notes: the first D1 stop was a detector bug (RTK output has no "diff --git" text), fixed outside the frozen sources; one R launch failed before any model call (missing LAST7_GRADER_IMAGE) and its empty reservation marker was removed.
- No cost-per-accepted comparison is claimed.
