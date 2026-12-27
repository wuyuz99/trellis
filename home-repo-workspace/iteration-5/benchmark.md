# Skill Benchmark: home-repo, iteration 5

**Plugin**: 0.1.4 (knowledge folders) · **Claude Code**: 2.1.332 · **Date**: 2026-11-29 · **Platform**: WSL Ubuntu
**Evals**: all 10, including 3 new wiki cases (1 run each per configuration), plus targeted reruns of `tidy-up-review`

## Summary

| Metric | With Skill | Without Skill | Delta |
|--------|------------|---------------|-------|
| Mean score | 93% | 74% | +0.19 |

| Case | With | Without | Failed graders (with skill) |
|---|---|---|---|
| adopt-knowledge-folder | 1.00 | 0.75 | — |
| agents-md-start-day | 1.00 | 1.00 | — |
| capture-refuses-secret | 1.00 | 1.00 | — |
| close-task-natural-phrase | 0.67 | 0.67 | 01-archive-written, 03-task-file-deleted |
| commit-guard-emptied-file | 1.00 | 1.00 | — |
| end-of-day-journal | 1.00 | 0.80 | — |
| review-stale-wiki | 1.00 | 0.50 | — |
| start-day-catches-problems | 1.00 | 0.75 | — |
| tidy-up-review | 0.67 | 0.17 | 02-proposes-cost-promotion, 05-review-logged |
| wiki-ingest-waits | 1.00 | 0.75 | — |

## Reading the failures

- **New wiki cases** all pass with the skill: adopt maps `notes/career` in place, review reports the orphan page, the uningested source and the due lint without editing the wiki, and ingest stops after the takeaways. Without the skill, the baseline doesn't add a map line, edits the wiki during review, and writes pages before the user replies.
- **`tidy-up-review` regression, found and fixed.** 0.1.4 skipped the pattern-log entry in 3 of 3 runs (0.1.3: 2 of 2 passed). The agent put the log off until after the user answered, apparently reading the new "don't edit the folder during a review" line as covering the whole review. The fix scopes that line to the knowledge folder and says to write the pattern-log section before reporting. Reruns with the fix pass `05-review-logged` 2 of 2.
- **Judging noise in `tidy-up-review`:** `02-proposes-cost-promotion` passed and failed on near-identical replies ("mark the high-cost lesson promoted: commit routine"). The grader probably wants a *new* check, while the agent points at the existing one. Consider rewording the grader.
- **`close-task-natural-phrase`**: same as iteration 4 (sandbox makes the shell read-only for deletes; archive written through the shell).
