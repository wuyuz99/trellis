# Init: set up a home repo

Read `references/hosts.md` first; use the current host's global instruction and skill paths.

Goal: a working repo in about 10 minutes, with nothing the user has to maintain by hand.

1. **Location.** Default to `~/projects/home-repo`. If the folder exists and isn't empty, show its contents and ask before touching anything. If the user already has a home repo or second brain, offer to adopt it: map their folders to this layout in their `CLAUDE.md` instead of moving files. Common shapes:
   - **Home Repo pattern** (an `AGENTS.md`, a `skills/` folder, shared docs, pointers to code repos): keep `AGENTS.md` as the map and add the Map/Ownership/Rules sections there. Don't create a second map; if Claude Code needs a `CLAUDE.md`, make it the single line `@AGENTS.md`. Keep `skills/` where it is; promoted skills go there.
   - **Obsidian vault or other second brain:** put the home repo in a subfolder of the vault, or point the `CLAUDE.md` map at the vault's existing folders. Don't rename or move their notes.
   - **A hand-run home repo** (its own routine guide such as `GUIDE.md`, an inbox, lessons without metadata): read the guide and copy any convention that differs from this skill's routines into the map as a one-line owner override; then offer to retire the guide, since the routines replace it (keep it until the user agrees). Run `lessons --lint` and offer to add metadata to existing lessons (`seen: 1`, `last:` from `git log` for that line). Leave the inbox as is.
   - **A knowledge (LLM-Wiki) folder** (`index.md` + `log.md`, or a `sources/` folder, often with its own `AGENTS.md`; e.g. a course's `my_knowledge/career/`): it's a companion to the home repo, not the home repo. Add one map line, `- knowledge: <path>`, and don't move, rename or edit anything in it. Run `home_repo.py wiki-status` to confirm it's read correctly and show the user the result. See `references/wiki.md`.
2. **Look before asking.** Skim the folders under `~/projects`, the current host's global instructions, installed skills, available directory memory, and any notes folder with an `index.md` + `log.md` (a knowledge folder to map, step 1). That tells you their tools and projects without asking.
3. **Ask at most 5 short questions**, in one message, each with the default you'd pick from step 2: role, current focus, task backend (worktree tool / git branches / none; see `references/backends.md`), working style, and anything that must never be stored. "Use defaults" (or skipping one) is a complete answer; don't ask again. Where step 2 gave nothing to go on, the default is to leave it out: write a visible `<not given yet>` placeholder for role and focus, backend `none`, a `<not given yet>` working style, and the default hard rules in step 6 as the never-store list. Use `AGENTS.md` for a new map. Preserve an existing map and its conventions. Add a one-line `CLAUDE.md` import only when setting up Claude Code alongside an `AGENTS.md` map.
4. **Scaffold** with `git init` for a new repo. When adopting, create only missing files and preserve the existing map; do not create a second map or replace existing content:
   - `AGENTS.md` from `templates/AGENTS.md`, under ~40 lines (with an optional Claude import, per step 3)
   - `tasks/active.md`, `tasks/backlog.md`, `tasks/archive/.gitkeep`
   - `journal/` (git doesn't keep an empty folder; the "Initial setup" entry in step 8 fills it), `references/style.md` (from their answers), `references/environment.md` (a heading and any tools found in step 2), `references/lessons.md` (the `# Lessons` heading and the format line from `templates/lists.md`, no lessons)
   - `meta/pattern-log.md` from `templates/pattern-log.md`
   - `.gitignore`: `*.env`, `.env*`, `secrets/`, `*.key`, `*.pem`, `credentials*`, `.DS_Store`
   - `.gitattributes`: `* text=auto eol=lf`, so the repo reads the same on every machine (and Windows git stops warning about line endings)
   - Don't create tasks for old work. Task files exist only for current focus; others get one when they're touched.
5. **Record the location:** write `~/.config/trellis/home-repo.json` with `{"path": "<absolute path>"}` so the hooks and script can find it.
6. **Global pointer.** Add a short section to the current host's global instruction file (see `references/hosts.md`; preserve existing content) and show the diff:
   ```
   ## Home repo
   My personal context lives at <path>. Use the home-repo skill for starting/ending days and sessions,
   creating/closing tasks, and anything to remember across projects.
   Hard rules: <the 1–3 rules that must hold in every session>.
   ```
   If the user gave no hard rules, use: never store secrets, credentials, hostnames/IPs or customer data in it; commit and push only when asked.
   Unless the Trellis Claude Code plugin is installed (its SessionStart hook does this; a plugin install has `plugins` in the skill folder path), also add: "At the start of a session, run `python <skill folder>/scripts/home_repo.py context --agent <value>` and read the indicated task and relevant lessons before work." Omit `--agent <value>` in Claude Code. Take `<skill folder>` from the first line of `home_repo.py doctor` (an absolute path), use the available Python executable, and quote paths containing spaces. This is an instruction-driven startup step.
   Hard rules go here, not in the repo, because every session loads this file. Tell the user that sessions already running won't see it until they restart.
7. **Commit** through `routines/commit.md`. Then ask whether to create a **private** remote (`gh repo create --private`). Never create a public one.
8. **Finish:** journal entry "Initial setup", and a pattern-log `Design:` line for each choice made. Show the tree and a 3-line cheat sheet of phrases.
