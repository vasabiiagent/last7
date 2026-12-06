# METRICS

**Audience:** maintainer. **Requirements:** `gh` authenticated with push access to read traffic. **Repository:** https://github.com/vasabiiagent/last7

Run `python launch/metrics.py` daily; it appends to `launch/traffic.jsonl` (git-ignored). GitHub retains 14 days only.

Funnel: impressions -> views -> unique visitors -> install intent -> installs (not observable) -> voluntary active reports -> funding page visits (not measured; the page has no analytics) -> confirmed contributions -> repeat supporters.

Rules: views are not people; clones are not installs; stars are not revenue. Unavailable metrics are `unknown`; invent no conversion rates.

| Campaign row | URL | Platform | Date | Impressions | Views | Uniques | Clones | Stars | Issues | Confirmed support |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| (fill from real data) | | | | unknown | | | | | | unknown |

## Funding scenarios (arithmetic only, gross, not forecasts)
Monthly support requires repeat voluntary payment; one-time payments are not recurring revenue.

| Target / month | Community ($15 avg) | Organizations ($249 avg) |
| --- | --- | --- |
| $5,000 | 334 supporters, or | 21 orgs, or any mix |
| $10,000 | 667 | 41 |
| $15,000 | 1,000 | 61 |
| $20,000 | 1,334 | 81 |
