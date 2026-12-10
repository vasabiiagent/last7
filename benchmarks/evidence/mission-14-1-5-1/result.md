Mission 14.1.5.1: diff-review-c (diff-review-b + explicit conversion-rate contract in the prompt; fixture/grader byte-identical), order D1-G-G-D1, all four sessions valid and ACCEPTED 6/6. Spend $0.2307 of $1.20.
Means (G / D1): cost per accepted task $0.0546 / $0.0607 (-10%); wall 15.4 s / 17.4 s (-11%); total tokens 67,626 / 78,017 (-13%); uncached 9,945 / 10,968 (-9%); tool calls 5 / 5.5; delivered diff 5,498 B / 5,298 B.
Per session: D1 $0.0646, $0.0569; G $0.0564, $0.0529 (ranges do not overlap on cost here, but n=2/arm).
Searches: all four sessions searched once after the diff (renamed/removed names: opened, short, move_all, last; D1 also grepped defect lines, and one D1 session ran a rejected multi-grep pipeline and a rejected `cat fixtures/rates.json` compound). Recovery reads of the spill: 0.
Previous workloads stay separate: diff-review (35.6 KB) pair $0.0587 G vs $0.0729 D1; diff-review-b (uncorrected) 0/4 accepted both arms.
Not supported: universal superiority, the 30-50% targets, subscription-quota savings.
