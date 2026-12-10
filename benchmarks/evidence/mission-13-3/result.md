# Mission 13.3 (offline only, no live sessions)
Change: numeric extreme-value retention (3 IQR fence, <=2% of rows per column) in the structured table view; single-class output
is structured only when such a value exists. Frozen corpus (6 reports): outputs unchanged (offline.json differs only by timing).
Synthetic 400-row single-class report with one extreme value: before 1690 B, extreme row lost (needs recovery); after 310 B, row kept.
reduce() latency 4.9 ms on 19 KB. Tests: 327 + 17 harness OK.
Rejected: no change on the corpus, so no corpus-level gain; live comparison (N, R, RTK, Context Mode) not run, needs approval.
