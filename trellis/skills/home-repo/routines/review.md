# Review (tidy up)

Goal: bring the repo back in line with reality and keep it small. There's no schedule; run it whenever the user asks ("review", "tidy up the home repo", "weekly review"), or suggest it when `status` shows drift (untracked backend tasks, pending sessions, `CLAUDE.md` over budget, an inbox with items in it). It's cheap, so running it often is fine.

Work through these steps and report a short summary at the end. If the user asks for just one part ("just reconcile tasks"), do only that part.

**Carried-over proposals first.** `status` counts `- Open (review):` lines in `meta/pattern-log.md`: proposals an earlier review made that nobody answered. Start with them: re-check that each still applies. One that reality has settled (a task that has since been closed) becomes `- Resolved (review): … → settled: <why>`. Ask about the rest in step 11 with this review's own groups, editing their original lines; don't copy them into this review's section, or `status` counts them twice.

1. **Reconcile tasks with reality.** Compare `tasks/active.md` and `tasks/backlog.md` with the backend's live list (worktree tasks / branches / open PRs).
   - Backend tasks with no task file or backlog entry: list them and ask whether to track, close or ignore each one.
   - Active tasks whose PR has merged: offer to close them (`close-task.md`, bulk mode).
   - Look for skipped steps from earlier closings (e.g. archived tasks whose workspace still exists).
2. **Catch up pending sessions** in `meta/pending.md` (see `end-session.md`).
3. **Sort the inbox**, if one exists. Move each item to references or backlog, or delete it.
4. **Lessons** (see `references/knowledge.md`):
   - `lessons --lint`: add missing metadata.
   - Merge duplicates: combine their `seen` counts, keep the earliest `from`.
   - `lessons --promote`: propose each candidate to the user with a concrete form (a CLAUDE.md line, a check in a script or hook, a routine step, a skill). Apply only what they approve, and mark it `promoted: <where>`.
   - `lessons --demote` and the always-loaded files: propose deleting or moving prose rules that are no longer needed, and resolve conflicting rules (section 4 of `references/knowledge.md`). Removing is as much the point of a review as adding.
   - `lessons --stale`: ask whether each still holds; keep, reword or retire.
   - Check that commands, paths and settings named in lessons still exist.
5. **Retire what nobody reads.** Run `home_repo.py usage 60`. Outside Claude Code, append the host's `--agent` value; unavailable metrics are not evidence that files were never read. Only propose retirement with actual usage evidence. In mixed-agent repos, Claude-only counts cannot establish that a file was never read by another agent. A reference or index that was written but never read in 60 days is a candidate to shrink, merge or delete; ask before deleting. (Task files and the active list are exempt, since they're read when the task is worked on.)
   **Knowledge folder**, if the map has a `knowledge:` line: run `home_repo.py wiki-status` and report its counts (pages not in `index.md`, broken index links, sources whose file name no page or log entry mentions: a hint, since a page may cite a source by title). If it says lint is due, offer a report-only lint (`references/wiki.md`). Leave the knowledge folder's own files alone unless the user picks a fix; the rest of the review goes on as usual.
6. **Auto-memory sweep** (Claude Code only): run `home_repo.py auto-memory`. It lists auto-memory `project` entries (decisions, ongoing work) in the folders of repos that have open tasks. For each one, offer to move it into its task file under `## Decisions` (`- <date>: …`, using the date the command shows) or `## Gotchas`. If several tasks share the repo, the entry's text usually says which; ask when it doesn't, and leave it if it's really a fact about the directory. After the user agrees, delete the memory file and its line in that folder's `MEMORY.md`. Then look over `auto-memory --all` (every folder, every type) for cross-project facts, and offer to move those into references.
   **Rules sweep:** run `home_repo.py rules 14` (or since the last review). Outside Claude Code, append the host's `--agent` value and use the current conversation instead of historical extraction. In Claude Code it lists sentences where the user stated a standing rule. Drop the ones already captured or only about one moment, and propose a place for the rest (`capture.md` placement table).
7. **Expire old journals.** Run `home_repo.py journal-expire` (default 6 weeks, or the retention set in the repo's `CLAUDE.md`). Files whose tasks are all closed have already been condensed into archives; delete them after confirming with the user (git history keeps them). Files that still mention an open task stay.
8. **Budget check:** keep `CLAUDE.md` at ≤40 lines. Move detail to references, and remove lines that duplicate the global file.
9. **Skill candidates:** scan recent journals for repeated multi-step work. List them as ideas, but don't build them unasked.
10. **Pattern log:** add a `## <date>` section summarizing what the review found and changed. Write it now, before you report, even if decisions are still waiting on the user: write each proposal as its own line, `- Open (review): <group>: <proposal>` (groups such as close candidates, pending sessions, promotions, demotions, auto-memory moves, journal expiry). A review whose findings aren't logged is lost if the user never replies.
11. **Settle the proposals, one group at a time.** In past use a review ended with four groups of proposals in one message, and none was ever answered. So the report lists every group in a line or two, then asks about the **first group only**, with a default ("close all three? (yes / pick / no)"). Wait for the answer, apply it, then ask about the next group. For each answered proposal, change its line in the pattern log to `- Resolved (review): <group>: <proposal> → <answer>` (declined counts as answered: `→ declined`). If the user moves on, says "later", or the session ends, leave the rest as `Open (review):`; `status` reports them, so the next start-day or review asks again. Never apply a proposal that wasn't answered.
12. **Commit** through `commit.md`.

Improving the system itself over time is a separate job: `system-report.md` produces a de-identified usage report, and comparing reports shows what's working.
