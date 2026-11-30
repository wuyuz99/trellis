# Trellis

*Your agent's lessons grow into rules, and get pruned when they stop paying off.*

Trellis is a portable skill that helps Claude Code, Codex, Gemini CLI and other coding agents maintain a **home repo**: one private, git-tracked folder of markdown with your tasks, decisions, lessons, journal and working style, which every agent session can draw on from any project. It implements the [Home Repo pattern](https://aihero.dev/the-home-repo-pattern) and focuses on what most setups skip: keeping that folder useful over time.

- **Tasks carry context between sessions.** Starting, handing off and closing a task is when context is written and passed on.
- **Upkeep happens as a side effect.** The routines you already run write the journal, lessons and notes, so there are no capture phrases to remember.
- **Lessons earn their place.** They're reinforced when they recur, promoted into rules, checks or skills once proven, and pruned from always-loaded files when they stop paying off.

### Install with your agent

Paste this into Codex, Gemini CLI, Claude Code or another coding agent:

```
Install the home-repo skill from https://github.com/wuyuz99/trellis for yourself (the agent I'm talking to).
1. Clone the repo to a temporary folder, or use an existing checkout.
2. Copy the WHOLE folder trellis/skills/home-repo (SKILL.md plus routines/, references/, templates/, scripts/)
   to <your user skill folder>/home-repo. Known folders: Codex ~/.agents/skills, Gemini CLI ~/.gemini/skills
   (or ~/.agents/skills), Claude Code ~/.claude/skills (or install the plugin instead). If you don't know
   where your host loads skills from, ask me; don't guess. If home-repo already exists there, ask before
   replacing it, and never copy it inside itself.
3. Run: python <that folder>/home-repo/scripts/home_repo.py doctor --agent <codex|gemini|other>
   (no --agent in Claude Code; use python3 or py if needed) and show me its output. Fix any FAIL line.
4. Don't set up or change anything else. Tell me to start a new session, then say "set up my home repo".
```

`doctor` is read-only. It checks that the folder is complete and not nested, that Python 3.9+ and git are available, and whether a home repo is configured.

Then, in a new session: "set up my home repo" (or "adopt my home repo"). After that, plain phrases are enough: "what's on today?", "new task to …", "end of session", "close this task". [More phrases](trellis/README.md#using-it) · [Removing it](trellis/README.md#removing-it).

### Or by hand

**Codex and Gemini CLI:** copy `trellis/skills/home-repo/` into `~/.agents/skills/home-repo/`, then ask `$home-repo` to set up or adopt your home repo. Other agents: see [Installation and feature support](trellis/README.md#install).

**Claude Code:** install the optional plugin for automatic session hooks:

```
/plugin marketplace add wuyuz99/trellis
/plugin install trellis@trellis
```

Then say "set up my home repo" (or "adopt my home repo"). Full documentation, privacy notes and the evidence behind each feature: [`trellis/README.md`](trellis/README.md).

## Repository layout

| Path | What |
|---|---|
| `trellis/` | The shared skill, routines, templates and helper, plus optional Claude hooks and evals. |
| `.claude-plugin/marketplace.json` | Lets Claude Code install the plugin straight from this repo. |
| `home-repo-workspace/` | Benchmark summary for each eval iteration, with and without the skill (raw run outputs are kept out of git). |

## Development

- Portable installation and helper tests: `python -m unittest discover -s trellis/tests -p "test_*.py" -v`
- Smoke test (script and hooks, throwaway HOME): `bash trellis/tests/smoke.sh`
- Evals: `claude plugin eval ./trellis --scaffold --allow-tools Bash Write Edit` runs the cases in `trellis/evals/` with and without the plugin (results go to `trellis/evals/results/`, which git ignores). The cases need a shell, and the eval CLI only grants one where it can sandbox it, so run them on Linux or macOS (on Windows, use WSL with `bubblewrap` and `socat` installed). `--scaffold` runs each case's own `place-files.sh`.
- Validate manifests: `claude plugin validate .` and `claude plugin validate trellis`.

The design is driven by de-identified usage reports (counts, trigger words and friction, never work content), produced by the skill's `system-report` routine. Those reports are kept out of this repo; `trellis/README.md` summarizes what each one showed.

## License

MIT, see [LICENSE](LICENSE).
