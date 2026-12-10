Mission 14.2: quota intelligence (`last7 quota`, last7/quota.py), offline validation on real readings from this host (19 sessions).
Data availability: statusline rate_limits (interactive) is the supported source LAST7 stores; the benchmark's stream rate_limit_event readings are the only live data seen here: 1-point steps (observed steps 1,2,4,9 pts),
one 5-hour reset (1796943600) and one weekly reset (1797120000) throughout; utilization scale unverified (fraction of 1 read as percent).
Forecast accuracy (5-hour, 136 forecasts): first design (quantization-only interval) covered 14.7% -> rejected; shipped design (idle..highest-rate-seen envelope) covers 68.4%, median width 7.7 pts. Bursts above anything seen earlier in the window are not covered.
Account-wide confound: the 5-hour reading rose 31 pts and weekly 4 pts across 18 benchmark sessions ($1.227) while the operator also used the account: points per session <= 1.72 (5h) and <= 0.22 (weekly) as UPPER bounds, true values unknown.
Savings experiment: UNMEASURABLE at reasonable usage (see validation.json): 10% effect >= 18 sessions/arm/block (>= 72 total with two replicate blocks, true figure higher); 30% effect >= 6/arm/block (24 total, up to ~41 pts of a 5-hour window at the upper bound).
No claim that token reduction saves quota. Nothing was run live.
