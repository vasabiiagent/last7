Mission 14.1.5: diff-review-b (54 KB diff), G-D1-D1-G, all four sessions VALID (optimizer engaged, trusted-hash recovery for G, no fail-open, no host persistence). Spend $0.2194 of $1.20.
ACCEPTANCE: 0/4 in BOTH arms (each failed exactly 1 of 6 tests). Every session reported the same 4 of 5 planted defects and missed `ledger/rates.py:17` (conversion formula).
That defect is not decidable from the diff alone (the rates table has no stated direction), so the workload's ground truth is questionable: a grader/workload-design flaw, not an optimizer difference. Not re-graded post hoc.
Means (G / D1): cost $0.0529 / $0.0568; wall 15.8 s / 15.8 s; total tokens 67,061 / 77,001; uncached 9,698 / 10,418; tool calls 5 / 5.5; delivered diff 5,498 B / 5,298 B.
Searches after the diff: every session ran 1-2 searches; G's patterns hunted usages of renamed/removed names (short, move_all, opened, last), D1's hunted the defect lines and the same renamed names.
These are cross-reference checks, NOT line-number lookups, so the 14.1.4.1 line-number explanation does not transfer to this workload.
Cost per accepted task is undefined (no accepted session). n=2 per arm: no superiority or causal claim.
