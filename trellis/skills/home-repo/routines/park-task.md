# Park or resume a task

*Kept on judgment; this wasn't needed in the first use cycle.* Real work gets blocked, deprioritized or interrupted. Without a park step, `active.md` fills with stale entries, or the context is lost when the task is dropped.

## Park ("park this", "put X on hold", "blocked on Y")

1. Update the task file's `## Next` with exactly where things stand, and add `Parked <date>: <reason / what it's waiting on>`.
2. Leave the task file and the backend workspace in place. Parking isn't closing.
3. Move the line from `tasks/active.md` to the top of `tasks/backlog.md` with `home_repo.py backlog-add [--area <area>] "- **<task>** [parked]: <why parked>. File: tasks/<task>.md"`. It inserts below the title and any Format comment; in past use a hand edit put the line inside the Format header.
4. Journal: `## <task> HH:MM` with "parked; <reason>".
5. Run `home_repo.py check-notes <files you wrote>` (task file, backlog, journal) and remove what it flags (`capture.md`).

## Resume ("pick X back up", "unpark X")

1. Read the task file. Check the backend's live state, since the base branch may have moved on and PRs may have changed.
2. Move the line back: **first** add it to `tasks/active.md`, **then** remove it from `tasks/backlog.md`, and remove the `Parked` note or mark it as resumed. Run `home_repo.py status` afterwards: it lists task files that are in neither list. In past use a resume removed the backlog line without adding the active one, and the task dropped out of sight until a review.
3. Summarize for the user: why the task exists, decisions so far, and the next step.
