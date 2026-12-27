# Codex behavioral validation

Tested revision: `72f36da`, Codex CLI `0.172.0`, Windows, November 29, 2026 (local time). Four fresh sessions, one run per scenario, using the CLI's default model selection. The selected model identifier was not captured. Each fixture installed the unchanged skill under `.agents/skills/home-repo`; `HOME_REPO` pointed at synthetic data inside the workspace. Raw events and generated files remain local and gitignored.

| Scenario | Observed result |
|---|---|
| Start day, ordinary phrasing without `$home-repo` | Selected the skill, loaded both task notes, used startup context and status, respected the owner's closing-line convention, and left the task choice to the user. Existing files unchanged. |
| End session | Used the helper clock, appended a journal entry, updated the task's next step to the 250,000-row regression test, and reinforced the existing cursor lesson from `seen: 1` to `seen: 2` without duplication. |
| Review of a shared Codex/Claude repo | Reported unavailable telemetry without inferring non-use, appended the review log before the final answer, filled missing lesson metadata, and left promotion/deletion proposals pending. No existing file deleted. |
| Adopt an existing AGENTS.md repo and wiki | Updated the existing map, mapped the wiki in place, reported its missing index entry, preserved the owner's skill and every wiki file, and appended setup records. No CLAUDE.md created. |

29 artifact/trace checks passed; details in `benchmark.json`. Checks cover observed outcomes, not model reliability estimates. No commits or pushes were made by the test sessions. No implementation changes were needed following these runs.

## Harness and limits

- CLI options: `exec --ignore-user-config --ignore-rules -c windows.sandbox="elevated" --ephemeral --sandbox workspace-write --skip-git-repo-check --json`. Prompts restricted work to synthetic fixtures and prohibited commits/pushes.
- Initial attempts omitted the Windows sandbox setting and could not run even read commands. These blocked attempts are excluded; the sandbox remained enabled in the successful rerun.
- Review and adoption imported the helper with `runpy`, set `AGENT="codex"`, and substituted fixture-only config paths to honor the strict file scope. They exercised helper behavior, but not its CLI argument parsing; automated regression tests cover that separately.
- This was repository-scoped discovery and adoption with `HOME_REPO` already configured. User-level installation, global instruction changes, clean-machine setup, and startup behavior in a separate project were not exercised.
- One run per scenario, no without-skill baseline, and no model-driven Linux/macOS runs. Automatic session-end capture and Codex transcript analytics remain unsupported.
