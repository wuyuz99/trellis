# Host integration

The task, journal, lesson, wiki and commit routines share the same Markdown data and Python helper. Use the current agent's integration below; do not configure another agent merely because its files exist.

| Integration | Claude Code | Codex | Gemini CLI | Other agents |
|---|---|---|---|---|
| User skill directory | `~/.claude/skills/` or plugin installation | `~/.agents/skills/` | `~/.gemini/skills/` (or the `~/.agents/skills/` alias) | the agent's skill folder, if it reads `SKILL.md`; otherwise point its instructions at this folder |
| Global instructions | `~/.claude/CLAUDE.md` | `$CODEX_HOME/AGENTS.md`, default `~/.codex/AGENTS.md` | `~/.gemini/GEMINI.md` | the agent's user-level instruction file; ask the user if unsure |
| Project instructions | `CLAUDE.md` | `AGENTS.md` | `GEMINI.md` (or names set in `context.fileName`) | `AGENTS.md` unless the agent documents another file |
| `--agent` value | none (default) | `codex` | `gemini` | `other` |
| Startup context | plugin SessionStart hook; skill-only installs get the `context` line in the global pointer, like Codex | `context`, run through the global pointer or on first skill use | same as Codex | same as Codex |
| End-session journal | explicit routine, plus SessionEnd pending-session hook | explicit end-session/close-task routine | same as Codex | same as Codex |
| Historical reads and rule extraction | `usage` and `rules` parse local Claude transcripts; `auto-memory` lists Claude's memory folders | unavailable; current conversation and repo history remain usable | same as Codex | same as Codex |

Helper invocation: `python <skill-dir>/scripts/home_repo.py <command> --agent <value>`, using the value from the table (no flag in Claude Code). Use `python3` or `py` if that is the available Python 3.9+ executable. Quote paths containing spaces. `doctor` checks the installation on any host (complete folder, not nested, Python, git, skill location, home repo, and whether this process can write to the home repo); run it after installing or when the skill misbehaves. Core commands do not require Bash; the Claude hook launcher does.

**Claude Code sandbox:** with `sandbox.enabled`, Bash may write only to the session folder, the temp folder and `sandbox.filesystem.allowWrite` paths (plus `Edit(...)` allow rules); editor-tool writes aren't affected. A worktree session therefore can't write or commit to the home repo from the shell: in use these writes exited 1 with no output, otherwise the error is `Read-only file system` (Linux, WSL2) or `Operation not permitted` (macOS). `doctor` reads the user and project settings and names the missing `allowWrite` entry. When a shell write to the home repo fails like that, use the editor tool for the file, run `doctor`, and tell the user the fix rather than retrying outside the sandbox unasked.

**Codex:** honor `CODEX_HOME`. If a non-empty `AGENTS.override.md` exists there, it takes precedence: update that active file instead of adding an ignored pointer to `AGENTS.md`.

**Gemini CLI:** skills are experimental there and may need enabling in its settings; if `/skills` doesn't list `home-repo`, tell the user instead of working around it. `~/.gemini/GEMINI.md` may be shared with other Google tools, so add only the "Home repo" section and leave the rest untouched. Gemini reads `GEMINI.md` by default, not `AGENTS.md`; the skill reads the home repo's map itself, so don't change the user's `context.fileName` setting unasked.

**Other agents:** use `--agent other`. If the agent doesn't load `SKILL.md` skills, add the global pointer with the absolute path to this skill's `SKILL.md` so the agent reads it when a routine is needed. Don't guess an instruction-file location: ask the user.

For every non-Claude host: preserve unrelated instructions in the global file. Do not create `.claude` files. A home repo outside the workspace may require the host's normal filesystem approval; skill installation does not grant access.

Location is shared across agents: `HOME_REPO` first, then `~/.config/trellis/home-repo.json` with `{"path": "<absolute path>"}`. If that config is absent, the helper reads the legacy `~/.claude/home-repo.json`. Preserve existing maps; `CLAUDE.md` in older checklists means the existing map, not a requirement to rename `AGENTS.md`.

Only Claude Code uses this package's hook manifest. Never feed another agent's transcripts into Claude's parser or claim automatic session-end capture outside Claude Code. Run the end-session routine before leaving; an abruptly ended non-Claude session is not added to `meta/pending.md`. Skip Claude auto-memory sweeps elsewhere (`auto-memory` says so for any non-Claude `--agent`). For `usage` and `rules`, any non-Claude `--agent` value returns an explicit unavailable message without reading Claude logs. Missing telemetry must never justify deleting a reference or be reported as zero activity. In a repo shared by multiple agents, Claude transcript counts cover only Claude sessions; absence there is not proof that another agent never read a file.

Installation and instruction paths follow the [Codex skills documentation](https://developers.openai.com/codex/skills), [AGENTS.md documentation](https://developers.openai.com/codex/guides/agents-md), [Gemini CLI skills](https://geminicli.com/docs/cli/skills/) and [GEMINI.md files](https://geminicli.com/docs/cli/gemini-md/).
