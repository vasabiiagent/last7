# Arena submission template (privacy-safe)

Copy into a reply in [Discussion #10](https://github.com/vasabiiagent/last7/discussions/10). Write `not measured` for anything you did not measure. Never include code, prompts, file paths, repository names, credentials, account details or session content.

```
Path: Quick Explorer | Independent Tester | Research Contributor
Result: win | loss | tie | failed attempt | inconclusive
Affiliated with LAST7 or a compared tool: yes | no

Setup
- LAST7 version / other tool versions:
- Agent, model, effort:
- OS:
- Workload (generic description only, e.g. "review of a ~40 KB diff"):
- Starting state identical across arms: yes | no (how checked)
- Gateway engaged (`last7 doctor`): yes | no | not checked

Correctness
- Independent test/check and who wrote it:
- Native pass/fail per trial:
- LAST7 pass/fail per trial:

Measurements (per arm, per trial or totals with trial count)
- Pairs run (including failed/aborted):
- Provider tokens (input / output / cache read / cache write):
- Cost: actual | estimated (price table used):
- Completion time:
- Tool calls / repeated operations:
- Recovery reads / output integrity:

Confounders (cache state, shared account activity, retries, anything else):

Negative results and failed attempts (required, write "none" only if true):

I removed private code, paths, credentials and personal data: yes
```

Status labels (Submitted, Reproducible, Independently replicated) are defined in [PUBLIC-ARENA.md](PUBLIC-ARENA.md).
