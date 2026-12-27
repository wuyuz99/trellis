# Example home repo

A small, fictional home repo (a backend developer, "Sam", with two code repos) showing what Trellis keeps once it has been in use for a while. Nothing here is real data. It's adapted from the eval fixtures in `trellis/evals/`, which contain deliberate problems for the routines to catch; this copy is the healthy version.

| File | What it shows |
|---|---|
| `AGENTS.md` | The map: under 40 lines, read first by every routine. It points to everything else instead of containing it. |
| `CLAUDE.md` | One line importing `AGENTS.md`, so Claude Code loads the same map. Only needed if you use Claude Code. |
| `tasks/active.md`, `tasks/backlog.md` | One line per task. No PR or CI status: that gets looked up, because copies go stale. |
| `tasks/export-timeout.md` | A task file: why, decisions (dated, with the reason), gotchas, next step. The SessionStart hook points a session at it when you work in the `export-timeout` worktree. |
| `tasks/archive/billing-report.md` | What closing a task leaves behind: outcome, decisions, and a journal digest, written before the raw journal expires. |
| `journal/` | Append-only, one file per day, `## <task> HH:MM` headings. Written by the routines, not by hand. |
| `references/lessons.md` | One line per lesson with its history: which repo, how often it came up (`seen`), when, and where from. A lesson seen often enough gets proposed as a rule, check or skill (`promoted:`), and expensive ones carry `cost:`. |
| `references/style.md`, `references/environment.md` | Facts about you and your tools, used across projects. |
| `meta/pattern-log.md` | Notes on how the system itself is working, which reviews and usage reports draw on. `meta/` also gets `pending.md` (sessions that ended without a journal entry) and `teardown.md` (workspaces still to remove) when there is something to list. |

To look around with Trellis itself, copy this folder somewhere outside the checkout and run `git init` in it (routines commit their changes). Then start `HOME_REPO=/path/to/copy claude` and ask "what's on today?". The code repos and PRs don't exist, so lookups of live status will come back empty.
