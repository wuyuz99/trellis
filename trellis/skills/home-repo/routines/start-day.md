# Start day / resume

Goal: in under a minute, the user knows what's on, and the agent has loaded the context for the one task they pick.

1. Run `home_repo.py status`. It reports active tasks, pending unjournaled sessions, open review proposals, uncommitted changes, `CLAUDE.md` size, and files that are suspiciously empty.
2. **Handle problems first, briefly:**
   - Pending sessions in `meta/pending.md`: offer to catch them up now (see `end-session.md`, "Catching up"), and settle every entry: draft it or drop it. In past use start-day only read the list in 2 of 3 runs, and it grew from 1 to 14 entries in 4 days.
   - Open review proposals (`status` counts the `Open (review):` lines in `meta/pattern-log.md`): say how many, and offer to settle them one group at a time (`review.md` step 11) or leave them for later. Don't ask about all of them unprompted.
   - Pending teardowns in `meta/teardown.md` (closes that ran inside their own workspace): the user already approved those closes, so run them now, one at a time, each from its `run from` directory (never from the home repo; see `close-task.md` step 5). Before each, re-check the workspace for work added since the close (uncommitted changes, unpushed commits); if there is any, stop and ask. After each, verify as in `close-task.md` step 6 (backend no longer lists it, directories gone; for `workspace -`, the branch is gone), then drop the line. A line whose workspace is already gone (`status` says so) only needs the verify. Leave a line in place, with the reason, if its teardown fails.
   - Uncommitted changes from an earlier day: offer to commit them through `commit.md`.
   - Task files storing status (`status` names the lines): offer to rewrite each as how to check it (`PR: gh pr view 12`), and look the status up now instead.
   - Empty or truncated files: say so before anything else. In past use this caught a commit that had emptied a planning file.
3. Read `tasks/active.md` and the **latest** journal file only. Don't read older journals unless asked.
4. If the backend has live state (open PRs, the worktree tool's task list), look it up now rather than trusting anything stored.
5. Reply with: active tasks with the next step for each (from each task file's `## Next`), anything blocked, and one suggested focus. Keep it short. If the repo's map sets a format for this reply (such as a closing "Today's one thing:" line), follow it exactly: a line the owner wants at the end stays the last line, so put any question ("which one do you want to pick up?") before it, or leave the question out.
6. When the user picks a task, read **that task file** first. This is the main point: context should load at the start of work, not at the end.
7. Append a journal line: `## start-of-day HH:MM` and a bullet listing the chosen focus.
8. **Then hand it off.** In a session running in the home repo, follow `handoff.md` for the task's workspace instead of starting the work, unless the user asks to work here or the task has no workspace (notes only).
