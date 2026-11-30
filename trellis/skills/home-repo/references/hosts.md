# Host integration

The task, journal, lesson, wiki and commit routines share the same Markdown data and Python helper. Use the current agent's integration below; do not configure another agent merely because its files exist.

| Integration | Codex | Claude Code |
|---|---|---|
| User skill directory | `~/.agents/skills/` | `~/.claude/skills/` or plugin installation |
| Global instructions | `$CODEX_HOME/AGENTS.md`, default `~/.codex/AGENTS.md` | `~/.claude/CLAUDE.md` |
| Project instructions | `AGENTS.md` | `CLAUDE.md` |
| Helper invocation | `python <skill-dir>/scripts/home_repo.py <command> --agent codex` | same command, without `--agent codex` |
| Startup context | `context`, run through the global pointer or on first skill use | plugin SessionStart hook, or `context` for skill-only installs |
| End-session journal | explicit end-session/close-task routine | same, plus SessionEnd pending-session hook |
| Historical reads and rule extraction | unavailable; current conversation and repo history remain usable | `usage` and `rules` parse local Claude transcripts |

Use `python3` or `py` if that is the available Python 3.9+ executable. Quote paths containing spaces. Core commands do not require Bash; the Claude hook launcher does.

For Codex global instructions, honor `CODEX_HOME`. If a non-empty `AGENTS.override.md` exists there, it takes precedence: update that active file instead of adding an ignored pointer to `AGENTS.md`. Preserve unrelated instructions. Do not create `.claude` files during Codex-only setup. A home repo outside the workspace may require the host's normal filesystem approval; skill installation does not grant access.

Location is shared across agents: `HOME_REPO` first, then `~/.config/trellis/home-repo.json` with `{"path": "<absolute path>"}`. If that config is absent, the helper reads the legacy `~/.claude/home-repo.json`. Preserve existing maps; `CLAUDE.md` in older checklists means the existing map, not a requirement to rename `AGENTS.md`.

Codex does not use this package's Claude hook manifest. Never feed Codex transcripts into Claude's parser or claim automatic session-end capture. Run the end-session routine before leaving; an abruptly ended Codex session is not added to `meta/pending.md`. Skip Claude auto-memory sweeps in Codex. For `usage` and `rules`, `--agent codex` returns an explicit unavailable message without reading Claude logs. Missing telemetry must never justify deleting a reference or be reported as zero activity. In a repo shared by multiple agents, Claude transcript counts cover only Claude sessions; absence there is not proof that another agent never read a file.

Installation and instruction paths follow the [Codex skills documentation](https://developers.openai.com/codex/skills) and [AGENTS.md documentation](https://developers.openai.com/codex/guides/agents-md).
