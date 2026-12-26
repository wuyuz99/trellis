# Skill Benchmark: home-repo, iteration 8 (targeted)

**Plugin**: 0.2.5 (`1cfc7cb`) · **Claude Code**: 2.1.334 · **Model**: claude-opus-5-5 · **Date**: 2026-12-25 · **Platform**: WSL Ubuntu
**Evals**: the cases whose routine wording changed in 0.2.4: start-day, close-task, and a new one, `new-task-hands-off`. 3 runs per configuration.

## Summary

| Case | With | Without | Failed graders (with skill) |
|---|---|---|---|
| start-day-catches-problems | 1.00 (3/3) | 0.58 (0/3) | — |
| new-task-hands-off (new) | 0.80 | 0.20 | 02-branch-created (3/3) |
| close-task-natural-phrase | 0.67 | 0.61 | 03-task-file-deleted (3/3), 05-journal-timed (2/3), 01-archive-written (1/3) |

After fixing two graders, with the skill only (no baseline rerun, so don't compare these with the "without" column):

| Case | With | Failed graders |
|---|---|---|
| new-task-hands-off | 1.00 (3/3) | — |
| close-task-natural-phrase | 0.83 | 05-journal-timed (3/3) |

Cost $4.99 + $2.42; 5 min 18 s + 2 min 36 s.

## Reading the results

- **The handoff rule works.** With the skill, all 6 runs set the task up, gave a handoff prompt, offered the pending catch-up and left the code alone. Without it, all 3 runs fixed the bug on the spot.
- **`branch-created` and `task-file-deleted`** failed because the eval sandbox stops the shell deleting files or writing to `.git`. Every with-skill run said so and gave the command to finish. The graders now accept a step that was tried and plainly reported as not done; claiming it was done still fails.
- **`journal-timed` is a false failure.** The kept files of all 3 rerun runs have the entry with a clock time. The judge sees a shortened trace ("30 messages elided") that can hide the write. `archive-written` has the same weakness: `check-notes` read the archive in the run that failed it, and all 3 rerun runs have a complete one. Not fixed: these need graders that read files.
- Not covered: picking a task at start-day (it should hand off too), and the catch-up offer in close-task (that sample has no pending session).
