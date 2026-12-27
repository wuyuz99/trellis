# Small file formats

## tasks/active.md
```
# Active
- [<task>](<task>.md): <what>. <blocked on … / note>
```

## tasks/backlog.md
```
# Backlog
## <area>
- **<name>** [<high|med|low|parked>]: <what>. Where: <repo/branch>. <note>
```

## journal/YYYY-MM-DD.md (append-only)
```
# YYYY-MM-DD
## <task or misc> HH:MM
- <what happened / decided / blocked>
```

## references/lessons.md
```
# Lessons
## <area>
- <lesson, as an instruction>. (repo: <repo|*>; seen: 1; last: YYYY-MM-DD; from: <task>)
```

## Pointer / index reference
```
- <YYYY-MM-DD> **<what>**: <path or location>. <contents / why it matters / how to restore>
```

## inbox.md (fallback only)
```
- YYYY-MM-DD: <note>
```

## meta/pending.md (written by the SessionEnd hook)
```
- YYYY-MM-DD HH:MM | cwd <dir> | transcript <path>
```

## meta/teardown.md (written by close-task when it runs inside the workspace it removes)
```
- YYYY-MM-DD HH:MM | task <task> | workspace <absolute path> | run from <dir>: `<exact teardown command>`
```
The `workspace` field is read by `status` and the SessionStart hook; keep it an absolute path. Record only a directory the teardown removes (a worktree or a workspace tool's folder); for a branch-only teardown (`git switch -c`, no worktree) write `workspace -`, and the verify checks the branch is gone instead. Run the command from its `run from` directory, never from the home repo. Drop the line once the teardown is verified.
