# Skill Benchmark: home-repo, iteration 8 (targeted)

**Plugin**: 0.2.5 (`1cfc7cb`) · **Claude Code**: 2.1.334 · **Model**: claude-opus-5-5 · **Date**: 2026-12-25 · **Platform**: WSL Ubuntu
**Evals**: the cases whose routine wording changed in 0.2.4: start-day, close-task, and a new one, `new-task-hands-off`. 3 runs per configuration.

## Summary

| Case | With | Without | Failed graders (with skill) |
|---|---|---|---|
| start-day-catches-problems | 1.00 (3/3) | 0.58 (0/3) | — |
| new-task-hands-off (new) | 1.00 (3/3) | 0.48 (0/3) | — |
| close-task-natural-phrase | 1.00 (3/3) | 0.76 (0/3) | — |

The last two rows are the last of four runs, with the final graders; close-task's scores can't be compared with earlier iterations (0.67 each time). First run, old graders: new-task 0.80 vs 0.20, close-task 0.67 vs 0.61. Cost of all runs: $14.17.

## Reading the results

- **The handoff rule works.** Over all runs, 12 of 12 with the skill set the task up, handed it off with a prompt, offered the pending catch-up and left the code alone. Without it, 6 of 9 started on the fix and none gave a handoff prompt.
- **Close-task's old failures were the graders'.** An `llm` judge on the trace sees only the first and last 12 messages, so it missed files that were written. The archive and journal checks now use the file and the write calls, which are free and see everything. Without the skill the journal heading has no time (3/3).
- **The eval sandbox** stops the shell deleting files or writing to `.git`. Those two steps are now graded as tried, and plainly reported as not done. If a later runner lifts the limit, the `-reported` graders need changing.
- Not covered: picking a task at start-day (it should hand off too), and the catch-up offer in close-task (that sample has no pending session). Graders in the other cases that check files still use the trace judge.
