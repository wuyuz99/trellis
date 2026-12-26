# Trellis

*Your agent's lessons grow into rules, and get pruned when they stop paying off.*

> **Status: early.** Designed from one person's real usage on two machines (three de-identified usage reports, the latest after a few days of daily use with the hooks), with a smoke test run in CI on Linux, macOS and Windows and an eval suite last run on 0.1.4 (93% with the skill vs 74% without). Expect routines to change as more usage data comes in, and if you use it, [your own report](#help-shape-it) is the most useful thing you can send.

Trellis is a portable skill for Claude Code, Codex, Gemini CLI and other agents that read `SKILL.md` skills, with optional Claude Code plugin integration. It provides the **home-repo** skill, which manages your home repo (a **personal context repo**): a git-tracked folder of markdown that holds your tasks, decisions, lessons, journal and working style, so every agent session starts with the right context and nothing has to be explained twice.

It implements the [Home Repo pattern](https://aihero.dev/the-home-repo-pattern): one repo for your personal context, separate from your code repos. Most tools in this space help you *create* that folder or *capture* into it. Trellis focuses on keeping it useful: tasks carry context between sessions, lessons are promoted when they recur and pruned when they don't, and the routines do the upkeep so you don't have to.

It's built around how the pattern was actually used, not how it was first imagined:
- **The task is the unit.** Starting and closing work is when context gets written and passed on.
- **Side effects, not discipline.** Journal entries, lessons and system notes get written by the routines you already run, so you don't need to remember capture phrases.
- **Progressive disclosure.** Only the skill's description is always loaded; each routine's checklist loads when needed, and the repo's own map (`AGENTS.md` or `CLAUDE.md`) stays under 40 lines.
- **Checklists and scripts where steps get skipped.** Closing and committing are where things broke in practice.
- **Knowledge that proves itself, and gets removed when it doesn't.** Lessons record where they came from, how often they've mattered and what they cost. They get reinforced instead of duplicated, recalled for the repo you're in through hooks or the context command, promoted into rules, checks or skills once they've recurred, and demoted out of always-loaded files once they stop being needed. Health is measured by what gets *read*, not written.

## What's inside

```
trellis/
├── .claude-plugin/plugin.json
├── hooks/hooks.json, run.sh         SessionStart: points at the matching task file, recalls lessons, pending journals and teardowns (in the home repo)
│                                    SessionEnd: records sessions that ended without a journal entry
├── tests/smoke.sh                   script + hooks smoke test (bash tests/smoke.sh), run in CI on Linux, macOS, Windows
├── evals/                           10 eval cases with sample repos (claude plugin eval)
└── skills/home-repo/
    ├── SKILL.md                     intent → routine map, layout, global rules
    ├── routines/                    one checklist per routine (loaded on demand)
    │   init · start-day · new-task · park-task · handoff · close-task
    │   end-session · review · capture · commit · system-report
    ├── templates/                   AGENTS.md, task, archive, lists, pattern-log
    ├── references/backends.md       worktree tool / git branches / none
    ├── references/knowledge.md      lesson format, reinforce, recall, promotion path
    ├── references/wiki.md           your knowledge (LLM-Wiki) folder: ingest / query / lint routing
    └── scripts/home_repo.py         doctor · locate · now · status · context · check-commit · lessons · usage
                                     · journal-expire · rules · wiki-status · hooks
```

Core routines require `git` and Python 3.9+ on PATH as `python3`, `python` or `py`. The Claude hook launcher and smoke suite also require `bash` (Git Bash on Windows). `gh` is optional, for PR lookups.

## Install

To have an agent install it for you, paste the prompt in the [top-level README](../README.md#install-with-your-agent).

### Claude Code

```
/plugin marketplace add wuyuz99/trellis
/plugin install trellis@trellis
```

Or try it for one session without installing: clone the repo and run `claude --plugin-dir /path/to/trellis`.

Then, in any session: "set up my home repo" (or "adopt my home repo" if you have one), and afterwards "what's on today?", "new task to …", "close this task".

If you already have a home repo, the skill **adopts** it. That includes Home Repo–pattern repos that keep their map in `AGENTS.md` and their skills in `skills/`, and Obsidian vaults. Your repo's map (`AGENTS.md` or `CLAUDE.md`) conventions take precedence over the skill's defaults, so set `HOME_REPO=/path/to/it` or write `~/.config/trellis/home-repo.json` as `{"path": "..."}`.

The shared config takes precedence over the legacy `~/.claude/home-repo.json`, which remains supported when the shared config is absent. New maps use `AGENTS.md`; Claude setup adds a `CLAUDE.md` import when needed.

If you use Claude Code's sandbox (`sandbox.enabled`), add the home repo to its writable paths, or shell writes and commits to it fail from other project folders. In `~/.claude/settings.json`: `"sandbox": {"filesystem": {"allowWrite": ["~/projects/home-repo"]}}` (your path). `doctor` checks this.

To use just the skill in Claude Code without the hooks, copy `skills/home-repo/` to `~/.claude/skills/home-repo/`.

### Codex

Copy the whole skill folder, including scripts and references, from this checkout into the user skill directory. From the repository root:

```bash
mkdir -p ~/.agents/skills
cp -R trellis/skills/home-repo ~/.agents/skills/home-repo
```

PowerShell:

```powershell
New-Item -ItemType Directory -Force "$HOME/.agents/skills" | Out-Null
Copy-Item -Recurse trellis/skills/home-repo "$HOME/.agents/skills/home-repo"
```

These commands are for a first installation; if the destination exists, update that installation deliberately instead of nesting another copy inside it. Codex supports a symlink to the source folder as an alternative. See [Codex skill discovery](https://developers.openai.com/codex/skills).

Ask `$home-repo` to "set up my home repo" or "adopt my home repo". Setup creates an `AGENTS.md` map, records the shared location, and adds a pointer to the active global Codex instructions (`~/.codex/AGENTS.md`, honoring `CODEX_HOME` and `AGENTS.override.md`). Start a fresh session after changing global instructions. See [Codex instruction discovery](https://developers.openai.com/codex/guides/agents-md).

For a quick check (`doctor` checks the installation itself and that the home repo is writable from here; `status` and `context` need a home repo):

```bash
python3 ~/.agents/skills/home-repo/scripts/home_repo.py doctor --agent codex
python3 ~/.agents/skills/home-repo/scripts/home_repo.py status --agent codex
python3 ~/.agents/skills/home-repo/scripts/home_repo.py context --agent codex
```

Use `python` or `py` on Windows if needed. `context` supplies task pointers and lessons from the current project directory. Setup puts this command in the global pointer; the skill also runs it on first use if no startup note is present. Filesystem access still follows the host's permissions.

### Gemini CLI

Gemini CLI also reads skills from `~/.agents/skills/`, so the Codex copy above works for both; to install for Gemini only, copy the folder to `~/.gemini/skills/home-repo/` instead (or run `gemini skills link trellis/skills/home-repo`). Skills are experimental in Gemini CLI and may need enabling in its settings; `/skills` should list `home-repo`. See [Gemini CLI skills](https://geminicli.com/docs/cli/skills/).

Ask it to "set up my home repo" or "adopt my home repo". Setup adds the pointer, with the `context --agent gemini` startup command, to `~/.gemini/GEMINI.md`, touching only its own "Home repo" section. Check with `python3 ~/.agents/skills/home-repo/scripts/home_repo.py context --agent gemini`.

### Other agents

Any agent that can run Python and read markdown can use the skill. Copy the folder to the agent's skill directory if it reads `SKILL.md` skills; otherwise keep it anywhere and point the agent's global instructions at its `SKILL.md`. Use `--agent other` for helper calls. Setup asks where the agent's global instructions live rather than guessing. Hosts and their paths are listed in `skills/home-repo/references/hosts.md`; a new agent gets its own column there (and its own `--agent` value) once someone uses it.

### Feature support

| Feature | Claude Code | Codex, Gemini CLI, other agents |
|---|---|---|
| Setup/adoption, tasks, handoff, journal, lessons, wiki, commit guard | Shared skill | Shared skill |
| Task pointers and lesson recall | Automatic with plugin; `context` with skill-only install | `context` via global instructions or first skill use |
| Journal at end of work | End-session or close-task routine | Same routines |
| Catch abruptly ended sessions | Plugin SessionEnd records pending sessions | Not implemented |
| Historical transcript usage and rule extraction | Local Claude transcript parser | Unavailable; use current conversation and repo history |

Non-Claude helper calls use `--agent codex`, `--agent gemini` or `--agent other`; `usage` and `rules` then report unavailable instead of inspecting another agent's logs or treating missing measurements as zero. Portable helper tests cover configuration and context commands. [Four Codex CLI behavioral scenarios](../home-repo-workspace/iteration-6-codex/benchmark.md) passed on Windows: start day, end session, review, and in-place adoption. These were single runs with repository-scoped skills and synthetic data; global setup and cross-project startup were not exercised. Gemini CLI and generic-agent support is covered by the helper tests only; no Gemini behavioral run yet. The Claude eval suite is separate evidence.

## Using it

Setup asks up to five short questions (role, current focus, how you branch, working style, what must never be stored); "use defaults" is a fine answer to any of them. After that, plain phrases are enough:

| Say | What happens |
|---|---|
| "what's on today?" | active tasks, yesterday's journal, each task's next step |
| "new task to …" | a task file with goal and next step (and a branch or worktree, if you use them) |
| "where was I on X?" / "give me a prompt for X" | resume a task, or a handoff prompt for a fresh session |
| "save this to home-repo" | a lesson, rule or reference, placed where it will be read |
| "end of session" / "close this task" | journal entry, lessons reinforced, task archived and cleaned up |
| "tidy up my home repo" | review: promote, demote and prune lessons, expire old journals |

## Removing it

Delete the installed skill folder (or `/plugin uninstall trellis@trellis`) and the "Home repo" section setup added to your global instructions. Your home repo is plain markdown in git and stays as it is.

## Privacy: what it reads and writes

Everything stays on your machine. Neither the script nor the hooks make network calls.
- **Reads:** your home repo, `~/.config/trellis/home-repo.json` (or the legacy `~/.claude/home-repo.json`), and, for Claude-mode `usage` and `rules` commands and the system report, Claude Code's local session transcripts (`~/.claude/projects/**/*.jsonl`), to count file reads and find rules you stated. The Claude-mode `auto-memory` command reads Claude Code's memory folders (`~/.claude/projects/*/memory/`) to list entries a review may move; it changes nothing there itself.
- **Writes:** routine content stays in your home repo; setup also writes the location config and the current host's global instruction pointer. The optional Claude SessionEnd hook appends a line (time, working directory, transcript path) to `meta/pending.md`. The SessionStart hook writes nothing; it prints a short note into the new session.
- **Git:** routines commit to the home repo only through the commit routine, which checks for emptied files and secret patterns. They push only if your repo's `CLAUDE.md` allows it. Create its remote as **private**.
- **Never stored by design:** secrets, credentials, hostnames/IPs, customer data, and status that can be looked up (PR, ticket, CI).
- The system report shares only an allowlist (counts, file-structure names, trigger words), and you review it before it leaves the repo.

## Where each feature came from

**Backed by usage data** (first 2-day report, 2026-11-23):

| Feature | Evidence |
|---|---|
| Task lifecycle at the center | Tasks, decisions and links were the most-saved types; closing was the most-used, highest-value routine |
| Intent-based triggers | 9 undocumented phrasings ("clean this task up", "end the day"…), all correctly mapped |
| Close-task checklist + final report | A skipped cleanup step, caught only by a later review |
| `check-commit` guard | A bulk commit emptied a planning file |
| `now` for timestamps | A guessed journal time |
| Journal/lessons written as side effects | 25 journal sections, only 2 from the journal phrase; 0 explicit captures |
| SessionEnd → `pending.md` | Journaling depends on remembering a phrase, and sessions get cleared |
| SessionStart task pointer | Context was mostly loaded at the *end* of sessions; only 3/12 loaded it unprompted |
| "Never store look-up-able status" + no access details | A wrong-place status snapshot; 2 wasted searches for access info |
| Re-open instead of re-create | A closed task was re-created the same day, producing churn and a duplicate archive |
| Handoff prompts | "give me a prompt for that task" |
| Rule placement + restart warning | Rules moved to the global file didn't reach running sessions |
| Backend-specific close steps | The worktree tool refused to remove tasks that still had worktrees; local and upstream branch names differed |
| Auto-memory boundary + sweep | Auto-memory fragmented across ~90 directories |
| Archive before cleanup | Transcripts expire after ~30 days |
| `rules` command + rules step at close, end of session and review | Second report: two standing rules ("no commit without approval", "no automatic PR comments") the user wanted kept but had to set by hand |
| Close verifies workspaces are gone from disk | Second report: teardown didn't finish in 3 of 5 closes, and 2 of those still reported success |
| `status` flags stray files in the repo root | Second report: a close sent its teardown log into the repo root |
| "done / clean it up" in the shared-words table | Second report: "this is done, clean it up" got a project cleanup only; the task close came 9 min later |
| Adopting a hand-run repo (guide file, lessons without metadata) | Second report: the source repo runs on its own routine guide and has 33 lessons without metadata |
| Task pointer: folder-name match wins; task file written before the workspace | First Trellis report: the startup pointer was right in 0 of 10 new sessions (the session started before its task file existed, and a shared repo name matched the same unrelated tasks everywhere) |
| Rotating lesson recall (1 fixed + 4 per session; was 2 + 3 until 0.2.4), promoted lessons left out | First Trellis report: recall showed the same 5 lessons to every session from a repo; 16 of 19 recalled were never reinforced. Third: 4 lessons still took 33% of slots, 3 of them already promoted |
| Close from inside its own workspace hands teardown to the user | First Trellis report: 7 workspaces never torn down; a close inside its workspace couldn't remove it |
| Stricter `pending.md` rules; the pending line only in the home repo | Second Trellis report: 2 of 7 entries were real (inline-script journal writes missed, a multi-day session missed, a pre-adoption session flagged); the line showed in 42 sessions and was acted on twice |
| Sub-workspace pointer; repo matches named only when unique | Second Trellis report: a `<task>-<suffix>` workspace got no pointer; a 3-task repo list was relevant 0 of 3 times |
| Resume writes active before removing backlog; `status` lists unlisted tasks | Second Trellis report: a resume dropped a task from both lists |
| Startup note says where a task's decisions go; `auto-memory` sweep in review | Second Trellis report: 3 project decisions were saved to per-directory auto-memory, and a review found 12 waiting to be moved |
| Close offered only after checking every repo of the task | Daily use (2026-12): a close was offered after checking only some of a task's repos |
| New-task asks where the work happens; every handoff stops the handing-off session | Daily use (2026-12): the creating session kept going after handing the task off |
| `backlog-add` for backlog inserts | Daily use (2026-12): parking put its line inside `backlog.md`'s Format header |
| New-task and close-task offer the pending catch-up, not only start-day | Third Trellis report: start-day didn't run for 10 days and the list grew to 21, 17 of them real; the startup line was acted on in 1 of 46 sessions |
| Home-repo sessions coordinate and hand off instead of doing the task | Third Trellis report: the user's answer to "what got in the way"; sessions that created a task sometimes began it |
| `rules` skips questions and pasted text | Third Trellis report: 2 of 22 matches were real; 14 of the 20 false ones were questions or pastes |
| `status` flags task lines that store status; notes say how to check it | Daily use (2026-12): task notes kept stale status |

**Kept on judgment** (not exercised in a 2-day cycle; confirm or cut using later reports):

| Feature | Why keep it |
|---|---|
| Park / resume | Real work gets blocked; without it, the active list goes stale |
| Review (any time, no fixed schedule) | Useful after just 1 day; cadence is up to the user |
| Inbox as a fallback only | Unused so far; kept for "not sure where this goes" |
| `system-report` routine | Turns the manual de-identified report into a repeatable routine for improving the system |
| Backends for plain git / none | Needed for anyone without a worktree tool |
| Skill-candidate spotting in reviews | Cheap, and it's how this plugin's own routines were found |
| Pending-session catch-up | Depends on the hook; unproven |
| Pending-teardown list (`meta/teardown.md`): a close inside its own workspace records the teardown; the next home-repo session runs it; `status` and SessionStart list it | Second Trellis report ([#15](https://github.com/wuyuz99/trellis/issues/15)): a teardown handed to the user still got lost; a user's hand-written rule doing this worked the one time it applied. Confirm with a later report |
| Lesson metadata (`repo; seen; last; from`) + reinforce instead of duplicate | Built-in memory can't tell a recurring lesson from a one-off; recurrence is the signal |
| Promotion path (lesson → rule / check / skill, user-approved) | Already happened by hand: an emptied-file commit became `check-commit`, a skipped step became the close checklist |
| Lesson recall in the SessionStart hook | Makes relevant lessons show up without the agent having to know to search |
| Knowledge folder (LLM Wiki): map in place, route ingest / query / lint, `wiki-status` in review | People arrive with Karpathy-style wikis (e.g. from courses) that only work in sessions started inside them, and lint only when remembered. Thin on purpose: dedicated routines wait for H7 data ([#3](https://github.com/wuyuz99/trellis/issues/3)) |

## Help shape it

Trellis is built from usage reports, and so far they all come from one person. If you use it for a week or two, a report from you is the most useful contribution:

1. In any session, say "write a de-identified usage report for my home repo". The `system-report` routine writes `meta/system-report-<date>.md` in your home repo. It contains only counts, the system's own file names, trigger words and generic descriptions of what went wrong, never the content of your tasks, notes or code, and it shows you the full report and waits for your OK.
2. Read it yourself and remove anything you'd rather not share.
3. Open an issue with the **Usage report** template and paste it in.

Bugs and routines that misfired (ran when they shouldn't, or didn't run when they should) have their own issue templates.

## Related tools

| Tool | Overlap | How they fit together |
|---|---|---|
| Claude Code auto-memory (built in) | Per-directory notes | Directory facts stay there; a task's decisions go in its task file, and the review's `auto-memory` sweep moves strays and cross-project facts here |
| `claude-md-management` (official plugin) | Captures session learnings into project `CLAUDE.md` | Use it as the editor when a lesson is promoted into a project `CLAUDE.md` |
| `remember` (official plugin) | Daily session logs | If installed, treat its logs as the raw journal; home-repo only condenses |
| [Compound engineering](https://github.com/EveryInc/compound-engineering-plugin) (Every) | Plan → Work → Review → Compound; `docs/solutions/` per project | Project-level learnings live there; home-repo is the personal, cross-project layer and can promote into it |
| [Home Repo pattern](https://aihero.dev/the-home-repo-pattern) (Matt Pocock) | One repo with your skills, `AGENTS.md` and shared docs; you run the agent there | Trellis implements it and adopts such repos as they are (`AGENTS.md` as the map, `skills/` as the target for promoted skills). It adds the task lifecycle and the lesson loop, and works from any project directory via hooks |
| Second-brain vault skills (e.g. skills.sh `second-brain/vault-setup`) | Vault scaffolding | Setup-focused; no task lifecycle or promote/demote loop |
| Obsidian + Claude Code vaults (e.g. [COG](https://github.com/huytieu/COG-second-brain), [claude-obsidian](https://github.com/agricidaniel/claude-obsidian), [Life.MD](https://github.com/hamza-menay/Life.MD)) | Markdown vault as an agent's memory | The home repo is plain markdown, so it can live inside a vault. Use the vault for notes and Trellis for tasks and lessons |
| Agent-memory stores (e.g. [agentkb](https://github.com/isaac-flath/agentkb), MCP memory servers) | Automatic capture and recall of session knowledge | They automate capture; Trellis is the curation layer (reinforce, promote, demote). Capture wasn't where things failed in practice, upkeep was |

## Changelog
- **0.2.4**: fixes from the third Trellis usage report (0.2.1 and 0.2.2, 14 active days, 197 sessions). Startup recall leaves out promoted lessons (until demoted) and fixes 1 slot instead of 2, so more lessons get shown (#17). `rules` skips questions, pasted blocks and the middle of long messages, and also finds "add a rule", "update the preference" and "make a note … I'd prefer" (#18). New-task and close-task offer to catch up unjournaled sessions, and the startup line asks for the offer once the user's request is done. A session in the home repo coordinates: it hands a task off instead of starting its work, unless the user asks for that there.
- **Unreleased**: decisions go to the task file, not auto-memory (#16). When the folder matches a task, the startup note says to record its decisions and gotchas there rather than in built-in memory. The task pointer now matches a 2+ word task name anywhere in a folder name as a whole dash-separated run, so `<prefix>-<task>` worktrees (`trellis-<task>`, which got no pointer before) and `<prefix>-<task>-<suffix>` match too. New `auto-memory` command (Claude Code) lists auto-memory `project` entries in the folders of repos with open tasks (matched like the startup pointer, from the folder's directory in its transcripts, or guessed from the folder name once those have expired), and the review's sweep offers to move each one into its task file. Pending-teardown list: close-task run inside the workspace it removes appends the teardown to `meta/teardown.md`; start-day and review run, verify and drop each line (after re-checking for new work); `status` counts them and flags ones whose workspace is already gone; SessionStart lists them in the home repo and warns a session started inside a workspace waiting for teardown. Issue #15. Close is offered only after checking PRs, uncommitted and unpushed work in every repo and workspace of the task. New-task asks whether the work happens here or in another session, and any handoff (`handoff.md`) ends with the handing-off session stopping. New `backlog-add [--area AREA] LINE` inserts below the title and any Format comment (park and close use it). `status` flags task-file and `active.md` lines that store PR/CI/ticket state (decision lines are exempt), and the task template's links say how to check status instead.
- **0.2.3**: task lifecycle and review safety. A close run inside its own workspace records the teardown in `meta/teardown.md`; start-day and review run, verify and drop each line, `status` counts them and flags workspaces already gone, and SessionStart warns a session started in a workspace waiting for teardown (#15). close-task runs the safety check for every repo of the task before offering a close; new-task stops after a handoff; `backlog-add` inserts backlog lines in the right place; `status` flags task and active lines that store PR/CI/ticket state. Task decisions go to the task file, not auto-memory: the startup note says so, `<prefix>-<task>` folders get a pointer, and a new `auto-memory` command lets review move such entries (#16). Review asks about one proposal group at a time and carries unanswered ones over (#19); `doctor` checks the home repo is writable, including Claude Code sandbox paths (#20); new `check-notes` scans notes for secrets when they're written, with fewer false hits on build numbers and versions. Issues #15, #16, #19, #20, #24, #26–#29.
- **0.2.2**: fixes from the second Trellis usage report (0.2.1, 6 days, 52 sessions). SessionEnd: a journal entry written by an inline script now counts, including one whose path is built at run time (it counts if that day's journal has an entry heading stamped within 10 minutes of the command, and the command carries the heading's name); a copy or move into the journal counts; a session that goes on working on a later day than its last journal entry is flagged again; sessions whose last prompt is over 7 days old are skipped. SessionStart: the pending-sessions line shows only inside the home repo, with the oldest date (it was printed 42 times in a week and acted on twice); a folder named `<task>-<suffix>` points at its task (names of 2+ words); a `Repos:` match is named only when it's the only one. Resume adds the active line before removing the backlog line, and `status` lists task files in neither list. Start-day and catch-up settle every pending entry. Issues #8–#14.
- **0.2.1**: Gemini CLI and other agents. `--agent gemini` and `--agent other` join `codex`: the same `context` startup command, and `usage`/`rules` report unavailable rather than zero. `references/hosts.md` lists Gemini CLI's paths (`~/.gemini/skills/`, `~/.gemini/GEMINI.md`) and a generic column; routines say "outside Claude Code" instead of "in Codex". New `doctor` command (read-only, any host) checks an installation: complete folder, no nested copy, Python 3.9+, git, the host's skill location and whether a home repo is configured; the README has a paste-in prompt for having an agent install the skill. Easier start: "Using it" and "Removing it" sections, Claude Code listed first, setup questions come with defaults ("use defaults" is enough), the startup pointer reuses the path `doctor` prints, and commands run before setup say how to set one up. Fixes from a fresh-agent install-and-setup test: skill-only Claude Code installs now get the `context` startup line too; `status` no longer flags freshly scaffolded one-line files as "possibly emptied" (only files that had more content in git); a new repo without a git identity is left staged with the two config commands instead of an invented author; setup defines the lessons header, `environment.md`, default hard rules and a `.gitattributes`. Tested by the helper tests, not yet by a live Gemini session.
- **0.2.0**: Codex support. The same skill now installs in Codex (`~/.agents/skills/home-repo/`); helper commands take `--agent codex`, and `usage`/`rules` report transcript metrics as unavailable instead of zero. New read-only `context` command gives task pointers and lesson recall without the Claude hooks. New maps are `AGENTS.md` (Claude setup adds a one-line `CLAUDE.md` import); existing maps are preserved. The location config moves to `~/.config/trellis/home-repo.json`; `~/.claude/home-repo.json` still works when the new file is absent. An invalid `HOME_REPO` or config path now fails instead of falling back to the current directory. `usage` counts shell reads of `AGENTS.md` and labels its coverage as Claude-only.
- **0.1.5**: review writes its pattern-log entry before reporting, even when decisions are still open (0.1.4's new knowledge-folder line made it wait for the user's answers, so a review the user never answered went unlogged; caught by `tidy-up-review`, 3 of 3 runs). The no-edit rule during review now applies only to the knowledge folder.
- **0.1.4**: knowledge folders. If you keep an LLM-Wiki folder (`index.md`, `log.md`, `sources/`, its own `AGENTS.md`), adopt maps it with one `knowledge:` line instead of moving it. "Ingest this", "ask my wiki" and "lint my wiki" work from any session and follow the folder's own rules, with fixed guards: sources are never edited, ingest waits for you before writing, lint only reports, and every change is listed. New `wiki-status` (read-only: pages missing from `index.md`, broken index links, sources never ingested, last ingest/query/lint), run by review, which offers a lint when it's due. `check-commit DIR` checks a knowledge folder that has its own git repo. `system-report` adds H7 (counts only).
- **0.1.3**: on Windows, the helper script crashed instead of reporting when output contained non-ASCII file names (Python writes cp1252 to pipes there), so `check-commit` could fail on such repos. It now always writes UTF-8. Start day keeps an owner's closing line (such as "Today's one thing:") last instead of adding a question after it. Evals moved to `trellis/evals/` with date-independent graders; the smoke test runs in CI on Linux, macOS and Windows; issue templates for usage reports, misfires and bugs.
- **0.1.2**: fixes from the first usage report with Trellis installed. The SessionStart task pointer now prefers the task whose name matches the folder and shows tasks that only share a repo as a weaker hint, so a shared repo name no longer crowds out the session's own task. New task writes the task file before creating the workspace, so a session opened in the workspace can see it. Lesson recall keeps the 2 strongest lessons and rotates the other 3 per session. Close task says what to do when it runs inside the workspace it has to remove.
- **0.1.1**: fixes from a code review. `check-commit` now catches emptied or shrunk files with non-ASCII names and files that were moved and shrunk. SessionStart recalls lessons tagged `repo: *` after the repo's own lessons and matches task names only against whole folder names. SessionEnd counts a session as journaled only if it *wrote* a journal file for one of the days it spanned, not if it merely read today's. `usage` no longer counts sibling folders (such as `home-repo-workspace`) as the home repo, and counts each lesson change once. `journal-expire` keeps files that name an open task anywhere, not just in a heading. A configured home repo that is invalid is reported instead of silently falling back to a default location. The smoke test now isolates its checks and covers each fix.
- **0.1.0**: first public release. Task lifecycle (new, park, handoff, close with archive and journal digest), start-day / end-session / review / capture / commit routines, lessons with history that are reinforced, recalled at session start, promoted and demoted. Helper script (`locate`, `now`, `status`, `check-commit`, `lessons`, `usage`, `journal-expire`, `rules`), SessionStart/SessionEnd hooks, adoption of existing repos (including `AGENTS.md` / Home Repo pattern repos and Obsidian vaults), a de-identified `system-report` routine, 7 eval cases and a smoke test. Shaped by four private pre-release iterations and two usage reports; their findings are in the tables above.

## Known gaps / next questions
- Do recalled lessons get used? Rotation works (second Trellis report: 51 distinct lessons recalled, was 19), but only 3 of them were reinforced later, and the 2 fixed slots gave 4 lessons a third of all recall ([#17](https://github.com/wuyuz99/trellis/issues/17)). Third report (197 sessions): 101 distinct, 11 reinforced, top 4 still at 33%; 0.2.4 leaves out promoted lessons and fixes 1 slot, to be measured next.
- `usage` counts from shell commands are heuristic and can misattribute files named in the same command.
- Demotion decisions still rely on the user's judgment; an automated with/without-rule eval would make them evidence-based.
- `rules` finds standing rules with a phrase heuristic ("never…", "without my approval", "from now on"…). It will miss rules phrased otherwise and list some one-off instructions; the routines confirm each one with the user. Third report: 2 of 22 matches were real and 3 rules were missed, before 0.2.4 narrowed it; if the next report is no better, cut the command.
- First Trellis report (0.1.1, 3 days, 21 sessions) against the baseline: task file read unprompted 6 of 12 (was 3 of 7), 4 lessons reinforced (was 0 of 33), unjournaled work sessions 2 of 16 (was 1 of 8), triggering 34 of 34 with no false runs. Still weak: sessions that open with a direct request (review, explain) read the task file only at the end, and archive notes are never read again (0 of 11).
- Knowledge folders (0.1.4) are routing only: Trellis follows the folder's own rules and doesn't ship ingest/query/lint routines of its own. The second Trellis report found 2 ingests and no queries or lints, so those wait for real use ([#3](https://github.com/wuyuz99/trellis/issues/3)).
- Ideas not built yet: a `## Tried` (what didn't work) section, decisions linked to the ones they replace.
- Second Trellis report (0.2.1, 6 days, 52 sessions): the startup pointer was right in 18 of 18 new workspaces (was 0 of 10), and the task file was read early and unprompted in 27 of 28 project sessions (was 6 of 12), including 17 of 18 that opened with a direct request. `GUIDE.md` was no longer used, archive notes were read as reference in 7 sessions (was 0), and 1 workspace was left after a close (was 7). Knowledge folder: 2 ingests, routed correctly from outside the home repo; no query or lint yet, so #3 stays deferred.
- `pending.md` uses a heuristic: ≥3 typed prompts, and no journal write for a day the session spanned (a file-tool edit, a shell redirect or inline script whose target is a dated journal file, or a shell command that names the journal and writes something, if that day's journal has an entry heading (`## <task> HH:MM`) stamped within 10 minutes of it and the command carries that heading's name), or ≥3 prompts on a later day than its last journal write. Sessions whose last prompt is over 7 days old are skipped. Second Trellis report: 2 of 7 entries were real before these rules (0.2.2); the next report should measure them.
- Matching a task to the current directory uses the task name, the task name plus a `-suffix` (sub-workspaces; names of 2+ words only), and the `Repos:` line (named only when one task matches). Repo names that also appear as ordinary folder names may give false matches.
- Two archive formats existed in the source repo; the template sets one. Migrating old archives is not automated.
- Scopes (work / personal / family) are a recurring idea in personal-context writing, but every usage report so far is work tasks only. Not built; revisit if non-work use shows up.
- `[[wikilinks]]` between tasks, lessons and archives would make the repo browsable in Obsidian. Not built; only worth it if users open the repo as a vault.
- Description triggering hasn't been tuned yet (skill-creator's description optimizer is the next step).
