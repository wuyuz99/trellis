#!/usr/bin/env bash
# Smoke test for Trellis: every script command and both hooks, against sample repos in a throwaway HOME.
# Usage: bash tests/smoke.sh [path-to-trellis]   (default: this checkout). Exit 0 = all checks passed.
# Needs bash, git and Python 3.9+. Never touches your real ~/.claude or home repo.
set -u
SRC="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
T=$(mktemp -d)
export HOME="$T/home" USERPROFILE="$T/home"   # Python reads USERPROFILE on Windows
unset HOME_REPO
mkdir -p "$HOME/.claude/projects/proj"
cp -R "$SRC" "$T/trellis"
RUN="bash $T/trellis/hooks/run.sh"
EV="$T/trellis/evals"
H="$HOME/projects/home-repo"
G="git -c core.autocrlf=false -c user.name=smoke -c user.email=smoke@example.com"
fail=0
# each check runs in a subshell, so a `cd` or variable in one check can't leak into the next
check() { if ( eval "$2" ) >/dev/null 2>&1; then echo "PASS  $1"; else echo "FAIL  $1"; fail=1; fi; }
# check-commit must exit 2 (blocked) and name the finding
guard_blocks() { local out; out=$($RUN check-commit); [ $? = 2 ] && printf '%s\n' "$out" | grep -qF -- "$1"; }
native() { cygpath -m "$1" 2>/dev/null || echo "$1"; }   # path as the native Python sees it (Windows)

echo "python: $( { python3 --version || python --version; } 2>/dev/null | head -1)  bash: $BASH_VERSION  git: $(git --version)"

# home repo in the default location, from the commit-guard sample (CLAUDE.md map)
mkdir -p "$H" && (cd "$H" && bash "$EV/commit-guard-emptied-file/place-files.sh" >/dev/null 2>&1)
cd "$T"

check "locate finds ~/projects/home-repo"   "$RUN locate | grep -qE 'projects[/\\]home-repo'"
check "now prints a timestamp"              "$RUN now | grep -qE '[0-9]{4}-[0-9]{2}-[0-9]{2}'"
check "status runs"                         "$RUN status | grep -q 'CLAUDE.md:'"
check "check-commit flags emptied file"     "cd $H && git add -A && guard_blocks 'EMPTIED: tasks/backlog.md'"
(cd "$H" && git reset -q && git checkout -q -- . && git clean -qfd)   # back to the committed sample
check "status lists a task file in neither list" \
  "printf '# Lost\n\n## Next\n- x\n' > $H/tasks/lost-task.md && printf '# Notes\n' > $H/tasks/README.md && out=\$($RUN status) && echo \"\$out\" | grep -qx 'task files in neither active.md nor backlog.md: lost-task.md'"
rm -f "$H/tasks/lost-task.md" "$H/tasks/README.md"
check "status counts open review proposals, not resolved ones" \
  "cp $H/meta/pattern-log.md $T/pl.bak && printf -- '- Open (review): promotions: a\n- Open (review): close: b\n- Resolved (review): demotions: c -> declined\n' >> $H/meta/pattern-log.md && $RUN status | grep -qx 'open review proposals: 2 (see meta/pattern-log.md)'"
cp "$T/pl.bak" "$H/meta/pattern-log.md" 2>/dev/null
# check-notes FILE must exit 2 and name the finding; extra arguments are text the output must NOT contain (masking)
notes_blocks() { local out; out=$($RUN check-notes "$1"); [ $? = 2 ] && printf '%s\n' "$out" | grep -qF -- "$2" || return 1
  shift 2; for leak in "$@"; do printf '%s\n' "$out" | grep -qF -- "$leak" && return 1; done; return 0; }
check "check-notes flags a staging IP in a note just written, masked" \
  "printf -- '- staging box: 10.20.30.40\n' > $H/tasks/n1.md && notes_blocks tasks/n1.md 'IP address' 10.20.30.40"
check "check-notes flags a sudo password" \
  "printf -- '- sudo password is hunter22!\n' > $H/tasks/n1.md && notes_blocks tasks/n1.md '(password)' hunter22"
check "check-notes passes build numbers, versions and loopback" \
  "printf -- '- Windows build 10.0.26300.1234, release v2.10.0.1, token: 20261224.1, 127.0.0.1:8080, password: required\n' > $H/tasks/n1.md && $RUN check-notes tasks/n1.md | grep -qx 'check-notes: ok'"
check "check-notes with no files scans uncommitted notes" \
  "printf -- '- db at 192.168.1.15\n' > $H/tasks/n2.md && $RUN check-notes | grep -qF 'tasks/n2.md'"
check "check-notes flags env-var and letters-only credentials" \
  "printf -- '- DB_PASSWORD=s3cretPass1\n- prod secret: MySuperSecretPassphrase\n' > $H/tasks/n1.md && [ \$($RUN check-notes tasks/n1.md | grep -c 'POSSIBLE SECRET') = 2 ]"
check "check-notes shows no part of a password" \
  "printf -- '- sudo password is hunt3r2\n' > $H/tasks/n1.md && notes_blocks tasks/n1.md '(7 characters)' hun"
rm -f "$H/tasks/n1.md" "$H/tasks/n2.md"
NG="$T/nogit" && mkdir -p "$NG/tasks" && echo '# map' > "$NG/CLAUDE.md" && echo '# Active' > "$NG/tasks/active.md"
check "check-notes without git scans every note" \
  "printf -- '- host 10.9.8.7\n' > $NG/tasks/x.md && HOME_REPO=$NG $RUN check-notes | grep -qF 'tasks/x.md'"
F="$T/fresh" && mkdir -p "$F/tasks" && (cd "$F" && git init -q -b main && echo '# map' > CLAUDE.md && echo '# Active' > tasks/active.md)
check "check-notes sees staged notes before the first commit" \
  "printf -- '- db at 10.1.2.3\n' > $F/tasks/x.md && (cd $F && git add -A) && HOME_REPO=$F $RUN check-notes | grep -qF 'tasks/x.md'"
check "check-commit blocks a staged token, masked" \
  "cd $H && printf -- '- api_key = a8f3k2j9d0s7x\n' > tasks/n3.md && git add tasks/n3.md && out=\$($RUN check-commit); [ \$? = 2 ] && echo \"\$out\" | grep -qF 'credential assignment' && ! echo \"\$out\" | grep -qF 'a8f3k2j9d0s7x'"
(cd "$H" && git reset -q && rm -f tasks/n3.md)
check "check-commit still finds secrets with color.ui=always" \
  "cd $H && git config color.ui always && printf -- '- api_key = a8f3k2j9d0s7x\n' > tasks/n3.md && git add tasks/n3.md && $RUN check-commit | grep -qF 'credential assignment'"
(cd "$H" && git config --unset color.ui; git reset -q && rm -f tasks/n3.md)
check "check-commit passes staged build numbers" \
  "cd $H && printf -- '- build 2026.12.24.1, build_token=4.2.1-rc1, OS 10.0.19045.5247\n' > tasks/n3.md && git add tasks/n3.md && $RUN check-commit | grep -qx 'check-commit: ok'"
(cd "$H" && git reset -q && rm -f tasks/n3.md)
check "status flags a task file storing status, not decisions or how-to-check lines" \
  "printf '# S\n\n## Next\n- PR #12 is open, CI green\n- 2026-12-01: closed PR 4, because dup\n- check open PRs in every repo\n' > $H/tasks/stat-task.md && out=\$($RUN status) && echo \"\$out\" | grep -q 'storing status.*stat-task.md:4' && ! echo \"\$out\" | grep -qE 'stat-task.md:(5|6)'"
rm -f "$H/tasks/stat-task.md"
cp "$H/tasks/backlog.md" "$T/backlog.bak"
printf '# Backlog\n<!-- Format:\n- **<name>** [p]: what\n-->\n## work\n- **a** [low]: x\n' > "$H/tasks/backlog.md"
check "backlog-add inserts below the Format comment, not inside it" \
  "$RUN backlog-add '**p** [parked]: y' && sed -n 5p $H/tasks/backlog.md | grep -qx -- '- \*\*p\*\* \[parked\]: y' && sed -n 4p $H/tasks/backlog.md | grep -qx -- '-->'"
check "backlog-add --area inserts at the top of that section, or adds the section" \
  "$RUN backlog-add --area work '- **b** [med]: z' && grep -A1 -x '## work' $H/tasks/backlog.md | grep -q 'b\*\* \[med\]' && $RUN backlog-add --area new '**c** [low]: w' && tail -2 $H/tasks/backlog.md | head -1 | grep -qx '## new'"
printf '\357\273\277# Backlog\n- **a** [low]: x\n' > "$H/tasks/backlog.md"
check "backlog-add keeps a BOM file's title first" \
  "$RUN backlog-add '**p** [parked]: y' && sed -n 2p $H/tasks/backlog.md | grep -q 'p\*\* \[parked\]' && [ \"\$(head -c 3 $H/tasks/backlog.md)\" = \"\$(printf '\357\273\277')\" ]"
cp "$T/backlog.bak" "$H/tasks/backlog.md"
check "lessons --lint runs"                 "$RUN lessons --lint"
check "lessons --repo runs"                 "$RUN lessons --repo /work/orders-api"
check "journal-expire runs"                 "$RUN journal-expire"

# commit guard on non-ASCII and renamed paths (a repo of its own, via HOME_REPO)
U="$T/unicode" && mkdir -p "$U/tasks" && (cd "$U" && git init -q -b main && echo '# map' > CLAUDE.md && echo '# Active' > tasks/active.md \
  && seq 1 20 > "tasks/导出超时.md" && seq 1 20 | sed 's/^/backlog item /' > tasks/backlog.md && $G add -A && $G commit -qm init)
check "check-commit flags emptied non-ASCII file" \
  "cd $U && : > 'tasks/导出超时.md' && git add -A && HOME_REPO=$U guard_blocks 'EMPTIED: tasks/导出超时.md'"
(cd "$U" && git checkout -q HEAD -- . && git reset -q)
check "check-commit flags a renamed file that shrank" \
  "cd $U && mkdir -p tasks/archive && git mv tasks/backlog.md tasks/archive/backlog.md && head -n 8 tasks/archive/backlog.md > tasks/archive/b.tmp && mv tasks/archive/b.tmp tasks/archive/backlog.md && git add -A \
   && HOME_REPO=$U guard_blocks 'SHRANK: tasks/backlog.md -> tasks/archive/backlog.md (renamed)'"
(cd "$U" && git reset -q --hard)

# lesson counts from git history: one lesson added, then reinforced + promoted, then reworded
(cd "$U" && mkdir -p references \
  && echo '- Old wording. (repo: x; seen: 1; last: 2026-11-01)' > references/lessons.md && $G add -A && $G commit -qm l1 \
  && echo '- Old wording. (repo: x; seen: 2; last: 2026-11-02; promoted: CLAUDE.md)' > references/lessons.md && $G commit -qam l2 \
  && echo '- New wording. (repo: x; seen: 2; last: 2026-11-03; promoted: CLAUDE.md)' > references/lessons.md && $G commit -qam l3)
check "usage counts each lesson change once" \
  "HOME_REPO=$U $RUN usage 30 | grep -q 'lessons in window: 1 new, 1 reinforced, 1 promoted, 0 demoted'"

# transcripts: one real 3-prompt session, one 1-prompt session with many tool results
P="$HOME/.claude/projects/proj"
PN=$(native "$P")
HN=$(native "$H")
TODAY=$(date +%F)
# transcript records: user PROMPT [TIMESTAMP]; tool NAME FILE [TIMESTAMP] [MORE INPUT JSON] (default: today 10:00 UTC)
user() { printf '{"type":"user","message":{"role":"user","content":"%s"},"cwd":"/work/orders-api","timestamp":"%s"}\n' "$1" "${2:-${TODAY}T10:00:00Z}"; }
tool() { printf '{"type":"assistant","timestamp":"%s","message":{"role":"assistant","content":[{"type":"tool_use","name":"%s","input":{"file_path":"%s"%s}}]}}\n' "${3:-${TODAY}T10:00:00Z}" "$1" "$2" "${4:-}"; }
{ for m in "fix the export" "never push without my approval" "ok thanks"; do user "$m"; done; } > "$P/real.jsonl"
{ printf '{"type":"user","message":{"role":"user","content":"run the tests"},"cwd":"/work/orders-api"}\n'
  for i in 1 2 3 4; do printf '{"type":"user","message":{"role":"user","content":[{"type":"tool_result","content":"ok"}]},"cwd":"/work/orders-api"}\n'; done; } > "$P/toolheavy.jsonl"
{ for m in "where was I" "ok" "thanks"; do user "$m"; done; tool Read "$HN/journal/$TODAY.md"; } > "$P/readjournal.jsonl"
{ for m in "end of day" "ok" "thanks"; do user "$m"; done; tool Edit "$HN/journal/$TODAY.md"; } > "$P/wrotejournal.jsonl"
# last prompt before midnight; the assistant writes the next day's journal after it (local timestamps)
for PY in python3 python py; do   # the first Python that runs (python3 can be the Windows Store stub), as hooks/run.sh does
  "$PY" -c 'import sys' >/dev/null 2>&1 && break
done
day() { "$PY" -c "import datetime as d; print(d.date.today() - d.timedelta(days=$1))"; }   # N days ago (portable `date -d`)
D1=$(day 1) D2=$(day 2) D3=$(day 3)
NOW=$("$PY" -c "import datetime as d; print(d.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'))")   # local time: a script write the journal file check can match
# (not today's journal, which always counts: the day has to come from the timestamps)
{ for m in "late fix" "ok" "wrap up"; do user "$m" "${D2}T23:55:00"; done
  tool Write "$HN/journal/$D1.md" "${D1}T00:05:00"; } > "$P/midnight.jsonl"
# journaled by an inline script with no shell redirect (#8): a literal path, then a path built from a variable
shell() { printf '{"type":"assistant","timestamp":"%s","message":{"role":"assistant","content":[{"type":"tool_use","name":"Bash","input":{"command":"%s"}}]}}\n' "${2:-${TODAY}T10:00:00Z}" "$1"; }
{ for m in "fix it" "ok" "end of session"; do user "$m"; done
  shell "python - <<EOF\\nopen('$HN/journal/$TODAY.md', 'a').write('x')\\nEOF"; } > "$P/scriptjournal.jsonl"
# (stamped now, writing an entry headed export-timeout: the checks below put that heading in today's journal)
{ for m in "fix it" "ok" "end of session"; do user "$m" "${D1}T10:00:00"; done
  shell "python -c 'import pathlib; (pathlib.Path(R) / \\\"journal\\\" / f\\\"{d}.md\\\").open(\\\"a\\\").write(\\\"## export-timeout\\\")'" "$NOW"; } > "$P/varjournal.jsonl"
# the path in a variable, the write in the next statement (main counted this as journaled)
{ for m in "fix it" "ok" "end of session"; do user "$m" "${D1}T10:00:00"; done
  shell "J=$HN/journal/$TODAY.md; echo '## export-timeout' >> \\\"\$J\\\"" "$NOW"; } > "$P/twostep.jsonl"
# the same shape, but what it wrote isn't the heading near it (another session's entry): not journaled
{ for m in "fix it" "ok" "end of session"; do user "$m" "${D1}T10:00:00"; done
  shell "J=$HN/journal/$TODAY.md; echo '- note' >> \\\"\$J\\\"" "$NOW"; } > "$P/othersession.jsonl"
# journaled on day 1; on a later day 3 prompts, then a late note added to day 1's journal: the later day is unjournaled
{ for m in "start" "ok" "park it"; do user "$m" "${D3}T10:00:00"; done; tool Edit "$HN/journal/$D3.md" "${D3}T10:05:00"
  for m in "back" "fix" "more"; do user "$m" "${D1}T10:00:00"; done; tool Edit "$HN/journal/$D3.md" "${D1}T18:00:00"; } > "$P/latenote.jsonl"
# reads that look like writes: a listing redirected elsewhere (yesterday, so the journal changed long after it), output to /dev/null
{ for m in "list" "ok" "thanks"; do user "$m" "${D1}T10:00:00"; done
  shell "ls $HN/journal/ > list.txt" "${D1}T10:05:00"; } > "$P/lsjournal.jsonl"
{ for m in "show" "ok" "thanks"; do user "$m"; done
  shell "cat $HN/journal/$TODAY.md >/dev/null 2>>err.log" "$NOW"; } > "$P/devnulljournal.jsonl"
# journaled on day 1; on a later day 3 prompts, then a typo fixed in an old journal: that day is still unjournaled
{ for m in "start" "ok" "park it"; do user "$m" "${D3}T10:00:00"; done; tool Edit "$HN/journal/$D3.md" "${D3}T10:05:00"
  for m in "back" "fix" "more"; do user "$m" "${D1}T10:00:00"; done; tool Edit "$HN/journal/2026-01-01.md" "${D1}T10:10:00"; } > "$P/oldjournal.jsonl"
# an entry drafted elsewhere and copied into place; a read whose later call takes a quoted 'x' argument
{ for m in "end of session" "ok" "thanks"; do user "$m"; done
  shell "cp /tmp/entry.md $HN/journal/$TODAY.md"; } > "$P/cpjournal.jsonl"
{ for m in "show" "ok" "thanks"; do user "$m"; done
  shell "python -c \\\"print(open('$HN/journal/$TODAY.md').read().replace('-', 'x'))\\\""; } > "$P/replacejournal.jsonl"
# an inline script in text-append mode; one that reads the journal and writes elsewhere; a .md.bak next to it
{ for m in "end of session" "ok" "thanks"; do user "$m"; done
  shell "python - <<EOF\\nopen('$HN/journal/$TODAY.md', 'at').write('x')\\nEOF"; } > "$P/atjournal.jsonl"
{ for m in "back up" "ok" "thanks"; do user "$m"; done
  shell "python - <<EOF\\nwith open('$HN/journal/$TODAY.md') as f, open('out.txt', 'w') as g: g.write(f.read())\\nEOF"; } > "$P/readwrite.jsonl"
{ for m in "back up" "ok" "thanks"; do user "$m"; done; shell "echo hi >> $HN/journal/$TODAY.md.bak"; } > "$P/bakjournal.jsonl"
# journaled on day 1 of a long session, then 3 prompts on a later day (#9)
{ for m in "start" "ok" "park it"; do user "$m" "${D3}T10:00:00"; done; tool Edit "$HN/journal/$D3.md" "${D3}T10:05:00"
  for m in "back again" "fix more" "and more"; do user "$m" "${D1}T10:00:00"; done; } > "$P/multiday.jsonl"
# the same, but only 2 prompts after the entry: still covered
{ for m in "start" "ok" "park it"; do user "$m" "${D3}T10:00:00"; done; tool Edit "$HN/journal/$D3.md" "${D3}T10:05:00"
  for m in "thanks" "bye"; do user "$m" "${D1}T10:00:00"; done; } > "$P/multidayshort.jsonl"
# a session whose last prompt is weeks old (started before adoption, ended when its terminal closed) (#12)
{ for m in "old work" "ok" "thanks"; do user "$m" 2026-01-01T10:00:00Z; done; } > "$P/stale.jsonl"
# not journal writes: a script that prints the journal, and project commands on a SQLite -journal file
{ for m in "show me" "ok" "thanks"; do user "$m"; done
  shell "python -c \\\"import sys; sys.stdout.write(open('$HN/journal/$TODAY.md').read())\\\""; } > "$P/printjournal.jsonl"
{ for m in "reset the db" "ok" "thanks"; do user "$m" "${D1}T10:00:00"; done
  shell "rm -f app.db-journal && journalctl -u app > log.txt" "${D1}T10:05:00"; } > "$P/dbjournal.jsonl"
# journaled on day 1; on a later day 3 prompts, an rm of a -journal file, 2 more prompts: still flagged
{ for m in "start" "ok" "park it"; do user "$m" "${D3}T10:00:00"; done; tool Edit "$HN/journal/$D3.md" "${D3}T10:05:00"
  for m in "back" "fix" "more"; do user "$m" "${D1}T10:00:00"; done; shell "rm -f app.db-journal" "${D1}T10:10:00"
  for m in "and" "more"; do user "$m" "${D1}T10:20:00"; done; } > "$P/multidaydb.jsonl"
# journaled on day 1; on a later day 3 prompts, then a script journal entry through a variable path: covered
{ for m in "start" "ok" "park it"; do user "$m" "${D3}T10:00:00"; done; tool Edit "$HN/journal/$D3.md" "${D3}T10:05:00"
  for m in "back" "fix" "more"; do user "$m" "${D1}T10:00:00"; done
  shell "python -c 'open(os.path.join(R, \\\"journal\\\", d + \\\".md\\\"), \\\"a\\\").write(\\\"## export-timeout\\\")'" "$NOW"
  user "thanks" "$NOW"; } > "$P/multidayscript.jsonl"
# short sessions (#34): real work is a commit, or an edit under the session's directory
{ user "fix it"; shell "git -C /work/orders-api commit -qm fix"; } > "$P/shortcommit.jsonl"
{ user "fix it"; user "thanks"; tool Edit "/work/orders-api/src/export.py"; } > "$P/shortedit.jsonl"
{ user "fix it"; shell "git commit -qm fix"; tool Edit "$HN/journal/$TODAY.md"; } > "$P/shortjournaled.jsonl"
{ user "any news?"; shell "git log --oneline --grep commit"; tool Read "/work/orders-api/src/export.py"; tool Write "/scratch/notes.md"; } > "$P/shorttalk.jsonl"
{ user "save this"; tool Edit "$HN/references/lessons.md"; shell "cd $HN && git commit -qam lesson"; } > "$P/shortcapture.jsonl"
{ user '<pasted_content id=\"1\">do the task</pasted_content id=\"1\">'; shell "git commit -qm fix"; } > "$P/shortpaste.jsonl"
{ user "fix it"; shell "cd $HN; ls; cd /work/orders-api && git commit -qm fix"; } > "$P/shortboth.jsonl"
# ended in another directory than the one it edited from
{ user "fix it"; tool Edit "/work/orders-api/src/export.py"; } > "$P/shortmoved.jsonl"
{ user "save this"; shell "cd \\\"\$HR\\\" && git commit -qam lesson"; shell "git commit --dry-run"
  shell "cat > /scratch/n.md <<EOF\\ngit commit -m x\\nEOF"; tool Write "$HN/../../.claude/plans/x.md"; } > "$P/shortunsure.jsonl"
{ user "ingest this"; shell "git commit -qm ingest"; } > "$P/shortsub.jsonl"
{ user "fix it"; shell "git commit -qm fix"; } | sed 's/"type":"user",/&"entrypoint":"sdk-cli",/' > "$P/shortheadless.jsonl"
# journaled by running a script file written in the session (#35); written but only read, it isn't a journal write
script() { tool Write /scratch/add_entry.py "$NOW" ',"content":"p = os.path.join(R, \"journal\", d + \".md\")\nopen(p, \"a\").write(\"## export-timeout\")"'; }
{ for m in "fix it" "ok" "end of session"; do user "$m" "${D1}T10:00:00"; done
  script; shell "cd /scratch && python3 add_entry.py" "$NOW"; } > "$P/scriptfile.jsonl"
{ for m in "fix it" "ok" "end of session"; do user "$m" "${D1}T10:00:00"; done
  tool Write /scratch/add_entry.py "$NOW" ',"content":"open(\"journal/x.md\", \"a\").write(HEAD)"'
  tool Edit /scratch/add_entry.py "$NOW" ',"new_string":"HEAD = \"## export-timeout\""'; shell "X=1 uv run add_entry.py" "$NOW"; } > "$P/scriptedited.jsonl"
{ for m in "fix it" "ok" "end of session"; do user "$m" "${D1}T10:00:00"; done
  script; shell "cat /scratch/add_entry.py" "$NOW"; } > "$P/scriptunrun.jsonl"
{ user "x"; tool Read "${HN}-workspace/iteration-1/sibling.md"; tool Read "$HN/tasks/active.md"; } > "$P/sibling.jsonl"

check "usage runs, ignores a sibling folder" "out=\$($RUN usage 30) && echo \"\$out\" | grep -q 'tasks/active.md' && ! echo \"\$out\" | grep -q 'sibling'"
check "rules finds the stated rule"         "$RUN rules 30 | grep -q 'never push without my approval'"
{ user "Why does it always print Q-MARK twice?"; user "for this one, why always Q-BARE"; user "I would prefer Q-ONCE here"; user "Add a rule: tabs in R-ADD files"
  user "Make a note that I'd prefer R-PREFER short names"; user "update the preference to R-UPDATE"
  user "look at this <pasted_content id=1>never touch P-TAG files</pasted_content id=1> from now on use R-AFTER"
  user "<pasted_content id=2>never touch P-HEAD files</pasted_content id=2> always use R-OPEN"
  user "Always say what changed, why it changed, in R-WHY"; user "the <pasted_content> tag is odd. From now on R-TAG applies"
  user "<pasted_content id=3>a </pasted_content> tag, never touch P-NEST</pasted_content id=3> thanks"
  user "From now on R-FIRST applies.$(for i in $(seq 1 80); do printf ' Filler sentence number %d.' "$i"; [ "$i" = 40 ] && printf ' Never edit P-MID files.'; done) Always run R-LAST."
} > "$P/rules.jsonl"
check "rules skips questions, pasted text and one-off preferences" \
  "out=\$($RUN rules 30) && ! echo \"\$out\" | grep -qE 'Q-MARK|Q-BARE|Q-ONCE|P-TAG|P-HEAD|P-NEST|P-MID'"
check "rules finds other phrasings, and rules around a paste" \
  "out=\$($RUN rules 30) && for r in R-ADD R-PREFER R-UPDATE R-AFTER R-OPEN R-WHY R-TAG R-FIRST R-LAST; do echo \"\$out\" | grep -q \$r || exit 1; done"

# hooks
start() { echo "{\"cwd\":\"$1\",\"session_id\":\"s1\"}" | $RUN hook-session-start; }
end() { echo "{\"cwd\":\"/work/orders-api\",\"transcript_path\":\"$PN/$1\"}" | $RUN hook-session-end; }
check "SessionStart names the only open task for the repo" \
  "start /work/orders-api | grep -q 'Open task in this repo: tasks/export-timeout.md'"
check "SessionStart says where the task's decisions go" \
  "start /work/orders-api | grep -q 'Record its decisions and gotchas there'"
check "auto-memory runs"                    "$RUN auto-memory | grep -q 'entr.* listed'"
check "SessionStart ignores a task name inside a longer word" \
  "! start /work/myexport-timeout | grep -q 'tasks/export-timeout.md'"
check "SessionStart matches a sub-workspace named <task>-<suffix> to its task" \
  "start /work/export-timeout-review | grep -q 'part of task tasks/export-timeout.md'"
check "SessionStart matches a worktree named <prefix>-<task> to its task" \
  "start /work/orders-export-timeout | grep -q 'part of task tasks/export-timeout.md' && start /work/orders-export-timeout-review | grep -q 'part of task tasks/export-timeout.md'"
printf '# Api\n' > "$H/tasks/api.md"
check "SessionStart doesn't prefix-match a one-word task name" \
  "! start /work/api-gateway | grep -q 'tasks/api.md' && ! start /work/orders-api | grep -q 'tasks/api.md'"
rm "$H/tasks/api.md"
printf '# Other\n\nTicket: none | Backend: none | Repos: orders-api (base main)\n' > "$H/tasks/other-orders.md"
check "SessionStart lists no repo tasks when several match" \
  "! start /work/orders-api | grep -q 'Open task'"
rm "$H/tasks/other-orders.md"
# a workspace named after its task: only that task, even though another task lists the same repo
printf '# Other\n\nTicket: none | Backend: none | Repos: orders-api (base main)\n' > "$H/tasks/other-orders.md"
check "SessionStart prefers the task named by the folder" \
  "out=\$(start /work/orders-api/export-timeout) && echo \"\$out\" | grep -q 'This directory is task tasks/export-timeout.md' && ! echo \"\$out\" | grep -q other-orders"
rm "$H/tasks/other-orders.md"
# recall: 1 fixed slot + 4 rotating, stable within a session, varying across sessions
cp "$H/references/lessons.md" "$T/lessons.bak"
for i in $(seq 1 12); do printf -- '- Rotating lesson %02d. (repo: orders-api; seen: 1; last: 2026-11-%02d)\n' "$i" "$i" >> "$H/references/lessons.md"; done
recall() { echo "{\"cwd\":\"/work/orders-api\",\"session_id\":\"$1\"}" | $RUN hook-session-start | grep '^  - '; }
check "SessionStart recall is stable within a session" "[ \"\$(recall a)\" = \"\$(recall a)\" ]"
check "SessionStart recall rotates across sessions" \
  "[ \$(for s in a b c d e f; do recall \$s; done | sort -u | wc -l) -gt 5 ] && [ \$(recall a | wc -l) = 5 ]"
check "SessionStart recall fixes only one lesson" \
  "[ \$(for s in a b c d e f g h i j k l; do recall \$s; done | sort | uniq -c | awk '\$1 == 12' | wc -l) = 1 ]"
printf -- '- Promoted lesson. (repo: orders-api; seen: 9; last: 2026-11-20; promoted: CLAUDE.md)\n- Demoted lesson. (repo: orders-api; seen: 8; last: 2026-11-20; promoted: CLAUDE.md; demoted: 2026-11-21)\n' >> "$H/references/lessons.md"
check "SessionStart recall skips promoted lessons, not demoted ones" \
  "out=\$(recall a) && ! echo \"\$out\" | grep -q 'Promoted lesson' && echo \"\$out\" | grep -q 'Demoted lesson'"
cp "$T/lessons.bak" "$H/references/lessons.md"
printf -- '## git\n- Check the staged diff for emptied files before committing. (repo: *; seen: 1; last: 2026-11-20; cost: high)\n' >> "$H/references/lessons.md"
check "SessionStart recalls lessons tagged repo: *" \
  "start /work/orders-api | grep -q 'staged diff for emptied files'"
# a workspace root named after its task isn't a repo itself: recall uses every repo on the task's Repos: line (#36)
printf '# Split\n\nTicket: none | Backend: none | Repos: billing (base main), `ledger` (base dev) - api only\n' > "$H/tasks/split-ledger.md"
printf -- '- Ledger lesson. (repo: ledger; seen: 1; last: 2026-11-20)\n' >> "$H/references/lessons.md"
check "SessionStart recalls lessons for the repos of the task a workspace is named after" \
  "start /work/split-ledger | grep -q 'Ledger lesson' && start /work/split-ledger-review | grep -q 'Ledger lesson'"
check "SessionStart recalls only the current repo's lessons inside one repo of the workspace" \
  "start /work/split-ledger/ledger | grep -q 'Ledger lesson' && ! start /work/split-ledger/billing | grep -q 'Ledger lesson'"
check "SessionStart doesn't recall a sibling repo's lessons in a plain repo directory" \
  "start /work/billing | grep -q 'tasks/split-ledger.md' && ! start /work/billing | grep -q 'Ledger lesson'"
rm "$H/tasks/split-ledger.md"
check "SessionEnd records a real unjournaled session" \
  "end real.jsonl && grep -q real.jsonl $H/meta/pending.md"
check "SessionEnd ignores a 1-prompt session with tool results" \
  "end toolheavy.jsonl && ! grep -q toolheavy.jsonl $H/meta/pending.md"
check "SessionEnd records a session that only read today's journal" \
  "end readjournal.jsonl && grep -q readjournal.jsonl $H/meta/pending.md"
check "SessionEnd skips a session that wrote today's journal" \
  "end wrotejournal.jsonl && ! grep -q wrotejournal.jsonl $H/meta/pending.md"
check "SessionEnd skips a session that journaled after midnight" \
  "end midnight.jsonl && ! grep -q midnight.jsonl $H/meta/pending.md"
check "SessionEnd skips a session that journaled through an inline script" \
  "end scriptjournal.jsonl && ! grep -q scriptjournal.jsonl $H/meta/pending.md"
check "SessionEnd records a script that names a journal but never wrote one" \
  "rm -f $H/journal/$TODAY.md && end varjournal.jsonl && grep -q varjournal.jsonl $H/meta/pending.md"
mkdir -p "$H/journal" && printf '# %s\n\n## export-timeout %s\n- x\n' "$TODAY" "${NOW:11:5}" >> "$H/journal/$TODAY.md"   # the variable-path script's entry
check "SessionEnd skips a script journal write whose path is built at run time" \
  "sed -i.bak '/varjournal/d' $H/meta/pending.md && end varjournal.jsonl && ! grep -q varjournal.jsonl $H/meta/pending.md"
check "SessionEnd skips a journal path set in one statement and written in the next" \
  "end twostep.jsonl && ! grep -q twostep.jsonl $H/meta/pending.md"
check "SessionEnd records a journal listing redirected elsewhere, with no entry near it" \
  "end lsjournal.jsonl && grep -q lsjournal.jsonl $H/meta/pending.md"
check "SessionEnd records a journal read sent to /dev/null" \
  "end devnulljournal.jsonl && grep -q devnulljournal.jsonl $H/meta/pending.md"
check "SessionEnd skips a session that copied its entry into the journal" \
  "end cpjournal.jsonl && ! grep -q cpjournal.jsonl $H/meta/pending.md"
check "SessionEnd skips a script that appends in text mode ('at')" \
  "end atjournal.jsonl && ! grep -q atjournal.jsonl $H/meta/pending.md"
check "SessionEnd records a script that reads the journal and writes another file" \
  "end readwrite.jsonl && grep -q readwrite.jsonl $H/meta/pending.md"
check "SessionEnd records a write to journal/<date>.md.bak" \
  "end bakjournal.jsonl && grep -q bakjournal.jsonl $H/meta/pending.md"
cp "$P/real.jsonl" "$P/subfolder.jsonl" && cp "$P/real.jsonl" "$P/root.jsonl"
check "SessionEnd records a session in a home-repo subfolder (e.g. a knowledge folder)" \
  "echo '{\"cwd\":\"$HN/notes/career\",\"transcript_path\":\"$PN/subfolder.jsonl\"}' | $RUN hook-session-end && grep -q subfolder.jsonl $H/meta/pending.md"
check "SessionEnd skips a session in the home repo itself" \
  "echo '{\"cwd\":\"$HN\",\"transcript_path\":\"$PN/root.jsonl\"}' | $RUN hook-session-end && ! grep -q root.jsonl $H/meta/pending.md"
check "SessionEnd records a script that only read the journal" \
  "end replacejournal.jsonl && grep -q replacejournal.jsonl $H/meta/pending.md"
printf '\n## other-session 23:59\n- x\n' >> "$H/journal/$TODAY.md"   # another session appends after this one wrote
check "SessionEnd still counts a variable-path entry after another session appends" \
  "sed -i.bak '/twostep/d' $H/meta/pending.md && end twostep.jsonl && ! grep -q twostep.jsonl $H/meta/pending.md"
check "SessionEnd doesn't count another session's heading near a journal command" \
  "end othersession.jsonl && grep -q othersession.jsonl $H/meta/pending.md"
check "SessionEnd: a late note to an earlier day's journal doesn't cover the later day" \
  "end latenote.jsonl && grep -q latenote.jsonl $H/meta/pending.md"
check "SessionEnd: an edit to an old journal doesn't cover a later day's work" \
  "end oldjournal.jsonl && grep -q oldjournal.jsonl $H/meta/pending.md"
check "SessionEnd: a confirmed script journal entry on a later day covers that day" \
  "end multidayscript.jsonl && ! grep -q multidayscript.jsonl $H/meta/pending.md"
check "SessionEnd records work on a later day after the session's journal entry" \
  "end multiday.jsonl && grep -q multiday.jsonl $H/meta/pending.md"
check "SessionEnd skips a couple of prompts after the journal entry" \
  "end multidayshort.jsonl && ! grep -q multidayshort.jsonl $H/meta/pending.md"
check "SessionEnd skips a session whose last prompt is weeks old" \
  "end stale.jsonl && ! grep -q stale.jsonl $H/meta/pending.md"
check "SessionEnd records a session whose script only printed the journal" \
  "end printjournal.jsonl && grep -q printjournal.jsonl $H/meta/pending.md"
check "SessionEnd records a session that only touched a SQLite -journal file" \
  "end dbjournal.jsonl && grep -q dbjournal.jsonl $H/meta/pending.md"
check "SessionEnd: a -journal file command doesn't count as the last journal write" \
  "end multidaydb.jsonl && grep -q multidaydb.jsonl $H/meta/pending.md"
check "SessionEnd records a short session that committed or edited its project" \
  "end shortcommit.jsonl && end shortedit.jsonl && grep -q shortcommit.jsonl $H/meta/pending.md && grep -q shortedit.jsonl $H/meta/pending.md"
check "SessionEnd records a short commit made after leaving the home repo" \
  "end shortboth.jsonl && grep -q shortboth.jsonl $H/meta/pending.md"
check "SessionEnd records a short session that ended in another directory" \
  "echo '{\"cwd\":\"/work/orders-api/tests\",\"transcript_path\":\"$PN/shortmoved.jsonl\"}' | $RUN hook-session-end && grep -q shortmoved.jsonl $H/meta/pending.md"
check "SessionEnd ignores commits it can't place, dry runs, heredoc text and agent files" \
  "echo '{\"cwd\":\"$(native "$HOME")\",\"transcript_path\":\"$PN/shortunsure.jsonl\"}' | $RUN hook-session-end && ! grep -q shortunsure.jsonl $H/meta/pending.md"
check "SessionEnd counts a paste-only prompt" \
  "end shortpaste.jsonl && grep -q shortpaste.jsonl $H/meta/pending.md"
check "SessionEnd ignores a short session that journaled its work" \
  "end shortjournaled.jsonl && ! grep -q shortjournaled.jsonl $H/meta/pending.md"
check "SessionEnd ignores short sessions that only talked, saved a note, or ran headless" \
  "end shorttalk.jsonl && end shortcapture.jsonl && end shortheadless.jsonl && ! grep -qE 'short(talk|capture|headless).jsonl' $H/meta/pending.md"
check "SessionEnd ignores a short session that committed from a home repo subfolder" \
  "echo '{\"cwd\":\"$HN/notes/career\",\"transcript_path\":\"$PN/shortsub.jsonl\"}' | $RUN hook-session-end && ! grep -q shortsub.jsonl $H/meta/pending.md"
check "SessionEnd accepts a journal entry written by running a script file" \
  "end scriptfile.jsonl && ! grep -q scriptfile.jsonl $H/meta/pending.md"
check "SessionEnd accepts a journal script that was edited, then run with uv" \
  "end scriptedited.jsonl && ! grep -q scriptedited.jsonl $H/meta/pending.md"
check "SessionEnd records a session whose journal script was never run" \
  "end scriptunrun.jsonl && grep -q scriptunrun.jsonl $H/meta/pending.md"
check "SessionStart shows pending sessions only in the home repo" \
  "! start /work/orders-api | grep -q 'without a journal entry' && start $HN | grep -q 'without a journal entry (oldest '"
mkdir -p "$T/ws/old-task/sub"
printf -- '- 2026-12-01 10:00 | task old-task | workspace %s | run from %s: `wt rm old-task`\n- 2026-12-02 10:00 | task gone-task | workspace %s | run from %s: `wt rm gone-task`\n' \
  "$(native "$T/ws/old-task")" "$HN" "$(native "$T/ws/gone-task")" "$HN" > "$H/meta/teardown.md"
check "status lists pending teardowns and flags a workspace already gone" \
  "out=\$($RUN status) && echo \"\$out\" | grep -q 'pending teardowns: 2' && echo \"\$out\" | grep -q 'already gone.*gone-task' && ! echo \"\$out\" | grep -q 'already gone.*task old-task'"
check "SessionStart shows pending teardowns only in the home repo" \
  "! start /work/orders-api | grep -q 'pending teardown' && start $HN | grep -q '2 pending teardown(s)'"
check "SessionStart warns inside a workspace waiting for teardown" \
  "start $(native "$T/ws/old-task/sub") | grep -q 'waiting for teardown' && ! start /work/orders-api | grep -q 'waiting for teardown'"
printf -- '- 2026-12-01 10:00 | task br-task | workspace - | run from %s: `git branch -D br-task`\n' "$HN" > "$H/meta/teardown.md"
check "a branch-only teardown (workspace -) is listed, not flagged as gone" \
  "out=\$($RUN status) && echo \"\$out\" | grep -q 'pending teardowns: 1' && ! echo \"\$out\" | grep -q 'already gone'"
rm -f "$H/meta/teardown.md"
check "no teardown lines without meta/teardown.md" "! $RUN status | grep -q 'pending teardowns'"
mkdir -p "$T/empty/cwd"
check "hooks exit 0 with no home repo" \
  "cd $T/empty/cwd && out=\$(HOME=$T/empty USERPROFILE=$T/empty $RUN hook-session-start </dev/null) && [ -z \"\$out\" ]"
check "invalid HOME_REPO does not fall back to the default repo" \
  "! HOME_REPO=$T/empty $RUN locate"

# knowledge (LLM-Wiki) folder: its own git repo next to the home repo, mapped from the map
K="$T/notes/career" && mkdir -p "$K/sources" && (cd "$K" \
  && printf '# Index\n- [Skills](skills.md)\n- `resume.md`\n- [[goals]]\n- [Old](gone.md)\n' > index.md \
  && printf '# Log\n- 2026-09-01 ingest: posting-a.md\n- 2026-09-02 query: best fit\n- 2026-08-01 lint: first pass\n' > log.md \
  && printf '# Skills\nFrom posting-a.md.\n' > skills.md && echo '# Resume' > resume.md && echo '# Goals' > goals.md \
  && echo '# Stray' > stray.md && echo 'posting' > sources/posting-a.md && echo 'article' > sources/article-b.md \
  && cp sources/article-b.md "$T/article.bak" && git init -q -b main && $G add -A && $G commit -qm wiki)
cp "$H/CLAUDE.md" "$T/map.bak"
printf -- '- `knowledge: %s`: my notes wiki\n' "$(native "$T/notes")" >> "$H/CLAUDE.md"
wiki() { $RUN wiki-status "$@"; }
check "wiki-status finds the mapped folder's wiki" "wiki | grep -q 'pages: 4   sources: 2'"
check "wiki-status lists a page missing from index.md" "wiki | grep -q 'pages not in index.md: stray.md'"
check "wiki-status lists a broken index link" "wiki | grep -q 'links to missing files: gone.md'"
check "wiki-status lists a source never ingested" "out=\$(wiki) && echo \"\$out\" | grep -q 'not ingested?): sources/article-b.md' && ! echo \"\$out\" | grep -q 'posting-a.md$'"
check "wiki-status reads last ingest/lint and flags lint due" "out=\$(wiki) && echo \"\$out\" | grep -q 'ingest 2026-09-01' && echo \"\$out\" | grep -q 'lint due'"
check "wiki-status is read-only" "wiki >/dev/null && cmp -s $K/sources/article-b.md $T/article.bak && [ -z \"\$(git -C $K status --porcelain)\" ]"
check "wiki-status takes an explicit folder" "wiki $(native "$K") | grep -q 'pages: 4'"
KN=$(native "$T/notes")
for form in "- knowledge: \`$KN\`: my wiki" "- **knowledge:** $KN" "- knowledge: $KN: my wiki" "knowledge: $KN"; do
  cp "$T/map.bak" "$H/CLAUDE.md" && printf '%s\n' "$form" >> "$H/CLAUDE.md"
  check "wiki-status reads the map line: ${form%%$KN*}<path>${form##*$KN}" "wiki | grep -q 'pages: 4'"
done
# index.md forms: [[page.md]], an external .md link, a URL-encoded name; a log title that only contains "lint"
(cd "$K" && printf -- '- [[stray.md]]\n- [Guide](https://example.com/guide.md)\n- [My page](My%%20page.md)\n' >> index.md \
  && echo '# Mine' > 'My page.md' && printf -- '- 2026-11-28 page: linters I use\n' >> log.md)
check "wiki-status handles [[x.md]], URLs and encoded links" \
  "out=\$(wiki) && ! echo \"\$out\" | grep -q 'not in index.md' && ! echo \"\$out\" | grep -qE 'guide.md|stray.md.md|My page'"
check "wiki-status counts only real lint entries" "wiki | grep -q 'lint 2026-08-01'"
(cd "$K" && git checkout -q -- . && rm -f 'My page.md')
cp "$T/map.bak" "$H/CLAUDE.md"
check "wiki-status says when no folder is mapped" "! wiki && wiki | grep -q 'no knowledge folder mapped'"
check "check-commit DIR checks another repo" \
  "cd $K && printf 'a\nb\nc\n' > goals.md && $G commit -qam g3 && : > goals.md && git add -A && out=\$($RUN check-commit $(native "$K")); [ \$? = 2 ] && echo \"\$out\" | grep -q 'EMPTIED: goals.md'"
(cd "$K" && git reset -q --hard)
check "check-commit DIR works from a subfolder of that repo" \
  "cd $K && : > goals.md && git add -A && out=\$($RUN check-commit $(native "$K/sources")); [ \$? = 2 ] && echo \"\$out\" | grep -q 'EMPTIED: goals.md'"
(cd "$K" && git reset -q --hard)

# AGENTS.md repo via HOME_REPO
mkdir -p "$T/agents" && (cd "$T/agents" && bash "$EV/agents-md-start-day/place-files.sh" >/dev/null 2>&1)
check "AGENTS.md repo located via HOME_REPO" "HOME_REPO=$T/agents $RUN status | grep -q 'AGENTS.md:'"

cd / && rm -rf "$T"
[ $fail = 0 ] && echo "all checks passed" || echo "some checks FAILED"
exit $fail
