# Knowledge folder (LLM Wiki)

*Kept on judgment.* Lessons are how the user works. A knowledge folder is what they know: notes, sources and reference pages, kept in the LLM Wiki shape (Karpathy):

```
<knowledge folder>/          may be the folder itself or a subfolder, e.g. my_knowledge/career/
├── sources/                 raw inputs; never edited
├── <page>.md                pages the agent writes and keeps linked
├── index.md                 catalog: one line per page
├── log.md                   append-only: date, ingest | query | lint, title
└── AGENTS.md                the owner's rules for keeping it (optional)
```

The home repo doesn't own this folder. It **maps** it with one line in its map, `- knowledge: <path>`, and the folder's own `AGENTS.md` stays the rulebook. Trellis adds reach (the wiki works from any session, not only ones started inside it) and upkeep (`review` notices drift).

## Routing: ingest, query, lint

When the user asks to "ingest this", "add this source to my wiki", "ask my wiki …", "what do my notes say about …" or "lint / check my wiki":

1. Find the folder from the map's `knowledge:` line. If there's none, offer to adopt one (`routines/init.md`, step 1); don't create a wiki unasked.
2. Read its `AGENTS.md` (if there's one) and `index.md`, and follow them. Where they're silent, use the defaults below.
3. These hold even if the folder's rules say otherwise, because they keep the user in charge:
   - **Never edit `sources/`.** Copy a new source in; never rewrite one.
   - **Ingest:** show the top takeaways and wait for the user's reply before writing. Then write a summary page, update every page the source touches, add new pages to `index.md` and a line to `log.md`.
   - **Query:** answer from the pages only, name the page behind each claim, and say what the wiki can't answer. Offer to file a good answer back as a page; write it only if the user agrees.
   - **Lint:** report only: contradictions between pages, claims with no source, pages missing from `index.md` (`home_repo.py wiki-status` lists them), stale notes, and questions it can't answer. Fix nothing until the user picks. Unanswerable questions are what to collect next.
   - **Always end with the list of files changed**, so the user can keep or revert each edit.
   - Flag a source that looks like it holds secrets or other people's personal data before copying it in.
4. Log the date with `home_repo.py now`. Journal one line in the home repo ("ingested 1 source into the wiki"), never the content.
5. **Commit** the way the folder is kept: inside the home repo, through `routines/commit.md`; if it's its own git repo, `home_repo.py check-commit <folder>` first, and push only if the owner allowed it.

Not this: reading a project's own docs, a README or a PR is ordinary work, not an ingest. Route here only when the user names their wiki, notes or knowledge folder, or the mapped folder is the one being changed.
