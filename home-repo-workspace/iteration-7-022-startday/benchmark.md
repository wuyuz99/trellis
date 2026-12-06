# Skill Benchmark: home-repo, iteration 7 (targeted)

**Plugin**: 0.2.2 (branch `trellis-0.2.2`, PR #21) · **Claude Code**: 2.1.334 · **Date**: 2026-12-05 · **Platform**: WSL Ubuntu
**Evals**: `start-day-catches-problems` only, 3 runs per configuration. 0.2.2 rewrote start-day's pending-sessions step (settle every entry), and this is the one case with a `meta/pending.md`. The other changes are script logic covered by `tests/smoke.sh`.

## Summary

| Case | With | Without | Failed graders (with skill) |
|---|---|---|---|
| start-day-catches-problems | 1.00 (3/3) | 0.58 (0/3) | — |

Previous: 1.00 with skill in iterations 3, 4 and 5. Without the skill, the runs missed the emptied backlog (3/3) and put problems after the task list (2/3); all 6 runs flagged the pending session. Cost $1.20, 66 s.
