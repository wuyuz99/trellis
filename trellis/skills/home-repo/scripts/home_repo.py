#!/usr/bin/env python3
"""Mechanical helpers for the home-repo skill. Standard library only.

Usage:
  home_repo.py locate                 print the home repo path (exit 1 if not found)
  home_repo.py now                    print local date and time for journal headings
  home_repo.py status                 health summary: active tasks, pending sessions and teardowns, open review
                                      proposals, uncommitted, budget, empty files
  home_repo.py check-commit [DIR]     inspect the STAGED diff for emptied/deleted files and likely secrets
                                      (DIR: another git repo, such as a knowledge folder; default: the home repo)
  home_repo.py check-notes [FILE...]  likely secrets, credentials and IP addresses in the notes just written
                                      (default: every uncommitted change in the home repo); run after writing notes
  home_repo.py wiki-status [DIR]      knowledge (LLM-Wiki) folder health: pages, pages not in index.md, broken
                                      index links, sources never ingested, last ingest/query/lint (read-only;
                                      DIR default: the `knowledge:` line in the map)
  home_repo.py lessons [--find WORDS | --repo [DIR] | --promote | --demote | --stale | --lint]
                                      search, recall, and maintain references/lessons.md
  home_repo.py usage [DAYS]           reads vs writes per home-repo file from session transcripts (default 30 days),
                                      plus lesson reinforcement counts from git history
  home_repo.py backlog-add [--area AREA] LINE
                                      insert LINE at the top of tasks/backlog.md (or of its `## AREA` section,
                                      created at the end if missing), below the title and any Format comment
  home_repo.py journal-expire [WEEKS] list journal files older than WEEKS (default 6) whose tasks are all closed
  home_repo.py rules [DAYS]           standing rules the user stated in recent sessions (default 14 days): capture candidates
  home_repo.py auto-memory [--all]    Claude auto-memory "project" entries (decisions) in folders of repos with open
                                      tasks, to move into task files (--all: every folder and every type)
  home_repo.py hook-session-start     (hook) print a short context note for a new session
  home_repo.py hook-session-end       (hook) record an unjournaled session in meta/pending.md
  home_repo.py context                print task pointers and lessons without hook input
  home_repo.py doctor                 check this skill's installation (complete, not nested, Python, git, home repo, can write to it)

Append --agent codex|gemini|other outside Claude Code (transcript metrics are then unavailable).
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import zlib
from pathlib import Path

CLAUDE_MD_BUDGET = 40
CONFIG = Path.home() / ".config" / "trellis" / "home-repo.json"
LEGACY_CONFIG = Path.home() / ".claude" / "home-repo.json"
CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"  # Claude Code transcripts and auto-memory, per project
AGENT = "claude"
AGENTS = ("claude", "codex", "gemini", "other")
AGENT_NAMES = {"codex": "Codex", "gemini": "Gemini CLI", "other": "This agent's"}

SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), "GitHub token"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "API key (sk-)"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"), "Slack token"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "JWT"),
]
# "password: X", "sudo password is X". The value group is checked by _real_value, so prose ("password: required")
# and placeholders ("password=$PW", "password: <ask>") pass.
PASSWORD_RX = re.compile(r"(?i)(?<![a-z])(?:password|passwd|passphrase|pwd)\s*(?:is\s+|[:=]\s*)['\"`]?([^\s'\"`<>]{6,})")
# token/key assignments, env-var style included (DB_PASSWORD=, GITHUB_TOKEN=). Values that are numbers, versions or
# dates ("token: 20261224.1", "build_token=4.2.1-rc1") pass: in use, the commit check flagged build numbers. So do
# short lowercase words ("token: refreshed"); a letters-only value counts when it's mixed case or 16+ characters.
TOKEN_RX = re.compile(r"(?i)(?<![a-z])(?:secret|api[_-]?key|access[_-]?key|token)\s*[:=]\s*['\"`]?([^\s'\"`<>]{8,})")
# IPv4 not inside a longer dotted number (1.2.3.4.5 is a build), not after version/build words, not loopback or
# unspecified. Private ranges count: staging addresses reached the notes twice.
IPV4_RX = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d{1,3}){3})(?![\w.]*\d|\.\w)")
VERSION_CONTEXT = re.compile(r"(?i)(?:\bv|\bver(?:sion)?|\bbuild|\brelease|\bbuild[-_ ]?(?:no|number)|\bos|\bfirmware|\bkb)[\s:=#-]*$")
PLACEHOLDER_WORDS = {"required", "protected", "prompt", "prompted", "needed", "manager", "redacted", "hidden",
                     "changeme", "placeholder", "example", "unknown", "missing", "expired", "optional", "reset"}


def _real_value(v: str) -> bool:
    v = v.strip(".,;:)]}")
    return bool(v) and v[0] not in "$%{[(*" and v.lower() not in PLACEHOLDER_WORDS and not re.fullmatch(r"x+|_+", v, re.I)


def find_secrets(line: str) -> list[tuple[str, str]]:
    """(label, matched text) for each likely secret, credential or IP address in one line of notes."""
    out = [(label, m.group(0)) for rx, label in SECRET_PATTERNS if (m := rx.search(line))]
    for m in PASSWORD_RX.finditer(line):
        if _real_value(m.group(1)):
            out.append(("password", m.group(1)))
    for m in TOKEN_RX.finditer(line):
        v = m.group(1).rstrip(".,;:)]}")
        version = re.fullmatch(r"[vV]?\d+(?:[.\-/]\d+)*(?:[-+][\w.]+)?", v)
        looks_real = re.search(r"\d", v) or (v.lower() != v and v.upper() != v) or len(v) >= 16
        if _real_value(v) and not version and looks_real:
            out.append(("credential assignment", v))
    for m in IPV4_RX.finditer(line):
        try:
            ip = ipaddress.IPv4Address(m.group(1))
        except ValueError:  # an octet over 255: not an address
            continue
        if ip.is_loopback or ip.packed[0] == 0 or ip.is_reserved or VERSION_CONTEXT.search(line[:m.start()]):
            continue
        out.append(("IP address", m.group(1)))
    return out


def mask(text: str, label: str = "") -> str:
    """Show enough to find the value, not enough to leak it."""
    if label in ("password", "credential assignment"):  # no prefix: 3 characters can be half a short password
        return f"… ({len(text)} characters)"
    return text[:3] + "…" if len(text) > 6 else "…"


# ---------- helpers ----------

def locate() -> Path | None:
    explicit = []  # (where the setting came from, path)
    config = CONFIG if CONFIG.is_file() else LEGACY_CONFIG
    env, has_config = os.environ.get("HOME_REPO"), config.is_file()
    configured = bool(env) or has_config
    if env:
        explicit.append(("$HOME_REPO", Path(env).expanduser()))
    elif has_config:
        try:
            explicit.append((str(config), Path(json.loads(config.read_text(encoding="utf-8"))["path"]).expanduser()))
        except (ValueError, KeyError, OSError, TypeError):
            print(f"home-repo: cannot read {config}", file=sys.stderr)
            return None
    candidates = [p for _, p in explicit]
    cwd = Path.cwd()
    if not configured and (cwd / "tasks" / "active.md").is_file():
        candidates.append(cwd)  # running inside a home repo
    if not configured:
        # default locations only when nothing is configured: a configured repo that isn't valid
        # must not silently hand over to another repo (e.g. an old one in ~/projects/home-repo)
        candidates += [Path.home() / "home-repo", Path.home() / "projects" / "home-repo"]
    for c in candidates:
        if map_file(c) is not None:
            return c.resolve()
    for src, p in explicit:
        print(f"home-repo: {p} (from {src}) has no CLAUDE.md or AGENTS.md; not falling back to a default location",
              file=sys.stderr)
    return None


def map_file(repo: Path) -> Path | None:
    """The repo's always-loaded map: CLAUDE.md, or AGENTS.md (Home Repo pattern / other agents).

    When CLAUDE.md is only an `@AGENTS.md` import, AGENTS.md is the real map."""
    claude, agents = repo / "CLAUDE.md", repo / "AGENTS.md"
    if agents.is_file():
        if not claude.is_file():
            return agents
        try:
            if "@AGENTS.md" in claude.read_text(encoding="utf-8", errors="replace"):
                return agents
        except OSError:
            pass
    return claude if claude.is_file() else None


def is_git_repo(repo: Path) -> bool:
    """True only if the home repo is its own git repo (never fall through to a parent repo)."""
    return (repo / ".git").exists()


def git(repo: Path, *args: str, check: bool = False) -> str:
    if not is_git_repo(repo):
        if check:
            raise RuntimeError(f"{repo} is not a git repository")
        return ""
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return r.stdout


def git_toplevel(path: Path) -> Path | None:
    """The top folder of the git repo containing path, or None (works for any folder, unlike git())."""
    if not path.is_dir():
        return None
    top = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    return Path(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else None


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def count_lines(text: str) -> int:
    return len(text.splitlines())


NO_REPO_HINT = ('no home repo found. To create one, ask your agent to "set up my home repo" (or "adopt my home repo");'
                '\nto point at an existing one, set HOME_REPO or write ~/.config/trellis/home-repo.json as {"path": "..."}')


def require_repo() -> Path:
    repo = locate()
    if not repo:
        print(NO_REPO_HINT, file=sys.stderr)
        sys.exit(1)
    return repo


def active_tasks(repo: Path) -> list[str]:
    return [l.strip() for l in read(repo / "tasks" / "active.md").splitlines() if l.strip().startswith("- ")]


def task_files(repo: Path) -> list[Path]:
    """The task files: tasks/*.md except the two lists."""
    return [tf for tf in sorted((repo / "tasks").glob("*.md")) if tf.name not in ("active.md", "backlog.md")]


def pending_lines(repo: Path) -> list[str]:
    return [l for l in read(repo / "meta" / "pending.md").splitlines() if l.startswith("- ")]


TEARDOWN_WORKSPACE = re.compile(r"\|\s*workspace\s+(.+?)\s*(?:\||$)")


def teardown_entries(repo: Path) -> list[tuple[str, Path | None]]:
    """Entries of meta/teardown.md (closes that ran inside their own workspace and couldn't remove it),
    without the leading "- ", each with the workspace path it names, if any. Format: templates/lists.md."""
    out = []
    for l in read(repo / "meta" / "teardown.md").splitlines():
        if l.startswith("- "):
            m = TEARDOWN_WORKSPACE.search(l)
            out.append((l[2:].strip(), _workspace_path(m.group(1)) if m else None))
    return out


def _workspace_path(raw: str) -> Path | None:
    """A teardown line's workspace: None for "-" (a branch-only teardown has no directory of its own), and a
    Git Bash path (/c/Users/...) read as C:/Users/... on Windows, where Python would otherwise see C:\\c\\Users."""
    raw = os.path.expanduser(raw.strip("`").strip())
    if raw in ("", "-"):
        return None
    if os.name == "nt" and re.match(r"^/[a-zA-Z](/|$)", raw):
        raw = f"{raw[1]}:/{raw[3:]}"
    return Path(raw)


# A task file line that stores status someone will have to look up again (PR/CI/ticket state). Notes should say
# how to check it instead ("PR: gh pr view 12"). Reported by `status`, never blocking.
STORED_STATUS = re.compile(
    r"(?i)\b(PRs?|pull requests?|MRs?|CI|build|pipeline|ticket|issue)\b\s*(#?\d+\s*)?(is|was|are|:|-|—)?\s*"
    r"(still\s+|now\s+|currently\s+)?(open|merged|closed|approved|passing|failing|green|red|in review|awaiting review)\b")


DECISION_LINE = re.compile(r"\s*- \d{4}-\d{2}-\d{2}:")
STATUS_SHOWN = 8


def stored_status(repo: Path) -> list[str]:
    hits = []
    # active.md too: its one-line summaries are where a "PR #412 open" snapshot tends to land.
    for tf in task_files(repo) + [repo / "tasks" / "active.md"]:
        for n, l in enumerate(read(tf).splitlines(), 1):
            # Decisions are history ("2026-12-01: closed PR 4, because…"), not a status snapshot.
            if STORED_STATUS.search(l) and not DECISION_LINE.match(l):
                hits.append(f"{tf.name}:{n}")
    return hits


def _header_end(lines: list[str], i: int) -> int:
    """First line at or after i that isn't blank, a Format line or inside an HTML comment."""
    in_comment = False
    while i < len(lines):
        l = lines[i].strip()
        if in_comment:
            in_comment = "-->" not in l
        elif l.startswith("<!--"):
            in_comment = "-->" not in l[4:]
        elif not (l == "" or l.lower().startswith(("format:", "> "))):
            break
        i += 1
    return i


def backlog_insert(text: str, line: str, area: str | None) -> tuple[str, str]:
    """Return (new text, where). Inserts below the title, blank lines and HTML comments (a Format header),
    never inside them; with an area, at the top of that `## area` section."""
    lines = text.splitlines() or ["# Backlog"]
    if area:
        head = next((i for i, l in enumerate(lines) if l.strip().lower() == f"## {area.lower()}"), None)
        if head is None:
            while lines and not lines[-1].strip():
                lines.pop()
            lines.append(f"## {area}")
            i, where = len(lines), f"new section ## {area} at the end"
        else:
            i, where = _header_end(lines, head + 1), f"top of ## {area}"
    else:
        i = _header_end(lines, 1 if lines[0].startswith("# ") else 0)
        where = "top"
    lines.insert(i, line)
    return "\n".join(lines) + "\n", where


def cmd_backlog_add(args: list[str]) -> int:
    area = None
    if args[:1] == ["--area"]:
        if len(args) < 2:
            raise ValueError("--area needs a name")
        area, args = args[1], args[2:]
    line = " ".join(args).strip()
    if not line:
        raise ValueError("usage: backlog-add [--area AREA] LINE")
    if not line.startswith("- "):
        line = "- " + line
    repo = require_repo()
    p = repo / "tasks" / "backlog.md"
    data = p.read_bytes() if p.exists() else b""
    bom = data.startswith(b"\xef\xbb\xbf")  # PowerShell's Out-File and > write one
    raw = data.decode("utf-8-sig")
    new, where = backlog_insert(raw.replace("\r\n", "\n"), line, area)
    if "\r\n" in raw:
        new = new.replace("\n", "\r\n")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(new.encode("utf-8-sig" if bom else "utf-8"))
    print(f"added to tasks/backlog.md ({where}): {line}")
    return 0


# ---------- commands ----------

def cmd_locate() -> int:
    repo = locate()
    if not repo:
        print(NO_REPO_HINT, file=sys.stderr)
        return 1
    print(repo)
    return 0


def cmd_now() -> int:
    now = dt.datetime.now().astimezone()
    print(f"{now:%Y-%m-%d} {now:%H:%M} ({now:%a}, {now.tzname()})")
    return 0


def had_more_content(repo: Path, rel: str, revisions: int = 20) -> bool:
    """Did any recent commit of this file have more than one non-blank line? (A file that was always
    one line, such as a freshly scaffolded `# Active`, wasn't emptied.) Without git, assume yes."""
    if not is_git_repo(repo):
        return True
    for rev in git(repo, "log", f"-{revisions}", "--format=%H", "--", rel).split():
        old = git(repo, "show", f"{rev}:{rel}")
        if sum(1 for l in old.splitlines() if l.strip()) > 1:
            return True
    return False


def cmd_status() -> int:
    repo = require_repo()
    print(f"home repo: {repo}")

    tasks = active_tasks(repo)
    print(f"active tasks: {len(tasks)}")
    for t in tasks:
        print(f"  {t}")
    # A task file that neither list mentions has dropped out of sight (in use, a resume removed the backlog
    # line without adding the active one). Archived tasks live in tasks/archive/ and aren't checked.
    lists = (read(repo / "tasks" / "active.md") + "\n" + read(repo / "tasks" / "backlog.md")).lower()
    # Only files shaped like a task (a Ticket: line or a ## Next section), so an adopted repo's tasks/README.md isn't one.
    unlisted = [tf.name for tf in sorted((repo / "tasks").glob("*.md")) if tf.name not in ("active.md", "backlog.md")
                and re.search(r"(?im)^(ticket:|## next)", read(tf))
                and not re.search(r"(?<![\w-])" + re.escape(tf.stem.lower()) + r"(?![\w-])", lists)]
    if unlisted:
        print(f"task files in neither active.md nor backlog.md: {', '.join(unlisted)}")

    pend = pending_lines(repo)
    if pend:
        print(f"pending unjournaled sessions: {len(pend)} (see meta/pending.md)")

    # Review proposals nobody answered (in use, a review's four groups were all left open): carried to the next start-day.
    open_review = [l for l in read(repo / "meta" / "pattern-log.md").splitlines() if l.startswith("- Open (review):")]
    if open_review:
        print(f"open review proposals: {len(open_review)} (see meta/pattern-log.md)")

    status_lines = stored_status(repo)
    if status_lines:
        print(f"task files storing status (write how to check it instead): {', '.join(status_lines[:STATUS_SHOWN])}"
              + (f" … {len(status_lines) - STATUS_SHOWN} more" if len(status_lines) > STATUS_SHOWN else ""))

    tear = teardown_entries(repo)
    if tear:
        print(f"pending teardowns: {len(tear)} (see meta/teardown.md; run each from its 'run from' directory, verify, drop the line)")
        gone = [l for l, ws in tear if ws is not None and not ws.exists()]
        for g in gone:
            print(f"  workspace already gone, verify the backend and drop the line: {g}")

    porcelain = git(repo, "status", "--porcelain").splitlines()
    if porcelain:
        last = git(repo, "log", "-1", "--format=%cd", "--date=short").strip() or "never"
        print(f"uncommitted changes: {len(porcelain)} files (last commit {last})")
        stray = [l[3:].strip('"') for l in porcelain
                 if l.startswith("?? ") and "/" not in l[3:] and not l[3:].strip('"').endswith(".md")]
        if stray:
            print(f"stray untracked files in repo root (tool output?): {', '.join(stray)}")

    mf = map_file(repo) or repo / "CLAUDE.md"
    cm = count_lines(read(mf))
    flag = "  << over budget" if cm > CLAUDE_MD_BUDGET else ""
    print(f"{mf.name}: {cm}/{CLAUDE_MD_BUDGET} lines{flag}")

    journals = sorted((repo / "journal").glob("*.md"))
    print(f"latest journal: {journals[-1].stem if journals else 'none'}")

    suspicious = []
    for p in list(repo.glob("*.md")) + list((repo / "tasks").glob("*.md")) + list((repo / "references").glob("*.md")):
        non_blank = [l for l in read(p).splitlines() if l.strip()]
        rel = p.relative_to(repo).as_posix()
        if len(non_blank) <= 1 and p.name not in ("inbox.md",) and not (non_blank and non_blank[0].startswith("@")) \
                and had_more_content(repo, rel):
            suspicious.append(rel)
    if suspicious:
        print("possibly emptied files: " + ", ".join(suspicious))
    return 0


def added_lines(diff: str):
    """(file, line) for each added line of a -U0 diff."""
    current = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+"):
            yield current, line[1:]


def secret_findings(lines) -> list[str]:
    """POSSIBLE SECRET lines (masked) for (file, line) pairs."""
    return [f"POSSIBLE SECRET ({label}) in {name}: {mask(hit, label)}"
            for name, line in lines for label, hit in find_secrets(line)]


def file_lines(f: Path, name: str):
    return ((name, line) for line in read(f).splitlines())


def cmd_check_notes(args: list[str]) -> int:
    """Secrets check at write time: the files a routine just wrote (FILE...), or every uncommitted change in the
    home repo. In use, IPs and a password sat in notes until a commit, or were never caught."""
    repo = require_repo()
    findings: list[str] = []
    if args:
        for a in args:
            f = Path(a).expanduser()
            if not f.is_absolute():
                f = repo / f if (repo / f).exists() else Path.cwd() / f
            if not f.is_file():
                print(f"check-notes: no such file: {a}", file=sys.stderr)
                return 1
            f = f.resolve()
            rel = f.relative_to(repo.resolve()).as_posix() if _inside(f, repo) else str(f)
            findings += secret_findings(file_lines(f, rel))
    elif is_git_repo(repo):
        # no commit yet: staged notes are in neither `diff HEAD` nor the untracked list
        base = ["HEAD"] if git(repo, "rev-parse", "--verify", "HEAD").strip() else ["--cached"]
        findings += secret_findings(added_lines(git(repo, "diff", *base, "-U0", "--no-color")))
        for rel in git(repo, "ls-files", "--others", "--exclude-standard", "-z").split("\0"):
            if rel and rel.endswith(".md"):
                findings += secret_findings(file_lines(repo / rel, rel))
    else:  # no git to say what changed: check every note
        for f in sorted(repo.rglob("*.md")):
            findings += secret_findings(file_lines(f, f.relative_to(repo).as_posix()))
    if findings:
        print("check-notes found likely secrets or addresses; remove them from the notes now (keep a pointer such as "
              "\"in the password manager\" instead), then re-run:")
        for f in findings:
            print(f"  - {f}")
        return 2
    print("check-notes: ok")
    return 0


def cmd_check_commit(args: list[str]) -> int:
    # DIR: another git repo the routines commit to, such as a knowledge folder with its own history.
    # Any folder inside that repo works (its top level is used); a relative DIR that doesn't exist from
    # here is tried relative to the home repo, like the map's `knowledge:` path.
    repo = require_repo() if not args else Path(args[0]).expanduser()
    if args and not repo.is_absolute() and not repo.exists() and locate():
        repo = locate() / repo
    if args:
        repo = git_toplevel(repo) or repo.resolve()
    if not is_git_repo(repo):
        print(f"check-commit: {repo} is not a git repository; nothing to check")
        return 1
    findings: list[str] = []
    has_head = git(repo, "rev-parse", "--verify", "HEAD").strip() != ""

    # -z: paths come unquoted (non-ASCII names stay usable). -M30%: a moved file that lost most of its
    # lines still shows as a rename (at git's default 50% it would show as a plain deletion).
    # Entries are status\0path\0, or status\0old\0new\0 for renames/copies.
    tokens = git(repo, "diff", "--cached", "--no-color", "--name-status", "-z", "-M30%").split("\0")
    i = 0
    while i < len(tokens) and tokens[i]:
        status = tokens[i]
        if status[0] in "RC":
            old, path = tokens[i + 1], tokens[i + 2]
            i += 3
        else:
            old = path = tokens[i + 1]
            i += 2
        label = path if old == path else f"{old} -> {path} ({'renamed' if status[0] == 'R' else 'copied'})"
        if status[0] == "D":
            findings.append(f"DELETED: {path}")
            continue
        if status[0] in "MRC" and has_head:
            before = count_lines(git(repo, "show", f"HEAD:{old}"))
            after_text = git(repo, "show", f":{path}")
            after = count_lines(after_text)
            if before >= 3 and len([l for l in after_text.splitlines() if l.strip()]) <= 1:
                findings.append(f"EMPTIED: {label} ({before} -> {after} lines)")
            elif before >= 10 and after < before / 2:
                findings.append(f"SHRANK: {label} ({before} -> {after} lines)")

    findings += secret_findings(added_lines(git(repo, "diff", "--cached", "-U0", "--no-color")))

    if findings:
        print("check-commit found problems; do not commit until the user confirms:")
        for f in findings:
            print(f"  - {f}")
        return 2
    print("check-commit: ok")
    return 0


# ---------- lessons ----------

LESSON_META = re.compile(r"\((?P<meta>[^()]*\b(?:seen|repo|last|from)\s*:[^()]*)\)\s*$")
STALE_DAYS = 90
PROMOTE_AT = 3
MAX_RECALL = 5
RECALL_FIXED = 1  # top-ranked lessons shown every session; the other slots rotate per session


def pick_recall(recalled: list[dict], seed: str) -> list[dict]:
    """The best RECALL_FIXED lessons, then a per-session rotation through the rest.

    A fixed ranking showed the same 5 lessons to every session from a repo (16 of 19 never
    reinforced), so the remaining slots rotate, seeded by the session id to stay stable within one.
    With 2 fixed, 4 lessons still took a third of all slots, hence 1."""
    if len(recalled) <= MAX_RECALL:
        return recalled
    fixed, rest = recalled[:RECALL_FIXED], recalled[RECALL_FIXED:]
    off = zlib.crc32(seed.encode("utf-8")) % len(rest)
    return fixed + [rest[(off + i) % len(rest)] for i in range(min(MAX_RECALL - RECALL_FIXED, len(rest)))]


def parse_lessons(repo: Path) -> list[dict]:
    """Parse references/lessons.md into dicts: text, area, repo(list), seen, last, from, promoted, line, raw."""
    out, area = [], ""
    for i, raw in enumerate(read(repo / "references" / "lessons.md").splitlines(), 1):
        if raw.startswith("## "):
            area = raw[3:].strip()
            continue
        if not raw.startswith("- "):
            continue
        out.append({**parse_lesson_line(raw), "area": area, "line": i, "raw": raw})
    return out


def parse_lesson_line(raw: str) -> dict:
    """One "- text (meta)" lesson line: text, repo(list), seen, last, from, promoted, demoted, cost."""
    m = LESSON_META.search(raw)
    item = {"text": raw[2:m.start() if m else None].strip(), "repo": [], "seen": None, "last": None,
            "from": None, "promoted": None, "demoted": None, "cost": None}
    if m:
        # fields are split by ";" (or by "," when a "key:" follows, so "repo: a, b" stays whole)
        for part in re.split(r";|,(?=\s*[\w-]+\s*:)", m.group("meta")):
            if ":" not in part:
                continue
            k, v = (s.strip() for s in part.split(":", 1))
            k = k.lower()
            if k == "repo":
                item["repo"] = [r.strip().lower() for r in v.split(",") if r.strip()]
            elif k == "seen":
                n = re.match(r"\d+", v)  # leading number only: "3/5" is 3, not 35
                item["seen"] = int(n.group()) if n else 0
            elif k in ("last", "from", "promoted", "demoted", "cost"):
                item[k] = v
    return item


def current_repo_name(cwd: Path) -> str | None:
    top = git_toplevel(cwd)
    return top.name.lower() if top else None


def lessons_for(repo: Path, cwd: Path, own: list[str] | None = None) -> list[dict]:
    """Lessons tagged for the current repo, then for the repos of the directory's task, then `*` (anywhere).

    The task's repos matter in a workspace root that holds several repos and isn't one itself. Only a task the
    directory is named after counts (`own`, looked up if not given): one matched by a shared repo would pull in repos that aren't here.
    Repo lessons: most-reinforced, then most recent. `*` lessons follow: those whose area matches
    an area of the repo's own lessons first, then high-cost ones, then most-reinforced."""
    here = {p.lower() for p in cwd.parts} | {current_repo_name(cwd) or ""}
    if own is None:
        own = own_tasks(*match_tasks(repo, cwd)[:2])
    task = set().union(*(task_repos(repo / rel) for rel in own))
    wanted = here if here & task else here | task  # inside one of them, the others would crowd out its lessons
    hits, anywhere = [], []
    for l in parse_lessons(repo):
        if wanted & (set(l["repo"]) - {"*"}):
            hits.append(l)
        elif "*" in l["repo"]:
            anywhere.append(l)
    hits.sort(key=lambda l: (bool(here & set(l["repo"])), l["seen"] or 0, l["last"] or ""), reverse=True)
    areas = {l["area"] for l in hits}
    anywhere.sort(key=lambda l: (l["area"] in areas, (l["cost"] or "").lower().startswith("high"),
                                 l["seen"] or 0, l["last"] or ""), reverse=True)
    return hits + anywhere


def _days_since(date: str | None) -> int | None:
    try:
        return (dt.date.today() - dt.date.fromisoformat((date or "")[:10])).days
    except ValueError:
        return None


def cmd_lessons(args: list[str]) -> int:
    repo = require_repo()
    items = parse_lessons(repo)
    mode = args[0] if args else "--all"

    def show(l):
        meta = (f"seen {l['seen']}, last {l['last']}, repo {','.join(l['repo']) or '-'}"
                + "".join(f", {k} {l[k]}" for k in ("cost", "promoted", "demoted") if l[k])) if l["seen"] is not None else "no metadata"
        print(f"  L{l['line']} [{l['area']}] {l['text'][:140]}  ({meta})")

    if mode == "--find":
        words = [w.lower() for w in " ".join(args[1:]).split() if len(w) > 2]
        scored = [(sum(w in l["text"].lower() for w in words), l) for l in items]
        scored = [s for s in scored if s[0] > 0]
        scored.sort(key=lambda s: -s[0])
        print(f"{len(scored)} possible match(es):" if scored else "no similar lesson; add a new one")
        for _, l in scored[:5]:
            show(l)
    elif mode == "--repo":
        cwd = Path(args[1]) if len(args) > 1 else Path.cwd()
        hits = lessons_for(repo, cwd)
        print(f"{len(hits)} lesson(s) for {current_repo_name(cwd) or cwd.name}:")
        for l in hits:
            show(l)
    elif mode == "--promote":
        c = [l for l in items if not l["promoted"] and
             ((l["seen"] or 0) >= PROMOTE_AT or (l["cost"] or "").lower().startswith("high"))]
        print(f"{len(c)} promotion candidate(s) (seen >= {PROMOTE_AT} or cost: high, not yet promoted):")
        for l in c:
            show(l)
    elif mode == "--demote":
        c = [l for l in items if l["promoted"] and not l["demoted"] and (_days_since(l["last"]) or 0) >= STALE_DAYS]
        print(f"{len(c)} demotion candidate(s) (promoted, not reinforced for {STALE_DAYS}+ days):")
        for l in c:
            show(l)
    elif mode == "--stale":
        c = [l for l in items if (l["seen"] or 0) <= 1 and not l["promoted"] and (_days_since(l["last"]) or 0) >= STALE_DAYS]
        print(f"{len(c)} stale lesson(s) (seen once, untouched {STALE_DAYS}+ days):")
        for l in c:
            show(l)
    elif mode == "--lint":
        c = [l for l in items if l["seen"] is None or not l["repo"] or not l["last"]]
        print(f"{len(c)} lesson(s) missing metadata (repo/seen/last):")
        for l in c:
            show(l)
    else:
        print(f"{len(items)} lesson(s)")
        for l in items:
            show(l)
    return 0


# ---------- usage (reads, not writes) ----------

READ_TOOLS = {"Read", "Grep", "Glob", "NotebookRead"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}
# Repo-relative files named in a shell command, and signs that the command writes rather than reads.
SHELL_FILE = re.compile(r"(?<![\w.-])((?:tasks|journal|references|meta)/[\w./-]+?\.md|CLAUDE\.md|AGENTS\.md|inbox\.md|GUIDE\.md)\b")
JOURNAL_FILE = re.compile(r"journal/(\d{4}-\d{2}-\d{2})\.md(?![\w.])")
TIMESTAMP = re.compile(r'"timestamp"\s*:\s*"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})[^"]*?(Z|[+-]\d{2}:\d{2})?"')
SHELL_WRITE = re.compile(r"(?<![<2&])>{1,2}(?!&)|\btee\b|\bsed\s+-i|\b(?:mv|rm|cp)\s|Set-Content|Add-Content|Out-File|Remove-Item|Move-Item")
# SessionEnd: did a shell command write a journal entry? Shell is the hard case (file tools name their file).
# A write mode for open(): w/a/x with optional b/t/+, or an r+ update mode.
_MODE = r"['\"](?:[wax][bt]?\+?|r\+[bt]?|r[bt]\+)['\"]"
# Writes from an inline script (python - <<EOF, python -c, node -e), which have no shell redirect: opening a
# file for writing, not any `.write(` (sys.stdout.write of a journal is a read). The mode must be open()'s own
# argument (one level of nested parentheses allowed in the path), so open(j).read().replace('-', 'x') is a read.
SCRIPT_WRITE = re.compile(r"\bopen\((?:[^()]|\([^()]*\))*?,\s*(?:mode\s*=\s*)?" + _MODE
                          + r"|\.open\(\s*(?:mode\s*=\s*)?" + _MODE + r"|\.write_text\("
                          r"|\b(?:append|write)File(?:Sync)?\(|\[IO\.File\]::(?:Append|Write)")
# Shell writes: a redirect (not 2>, =>, or to /dev/null, $null, NUL), tee, sed -i, PowerShell's content cmdlets,
# a copy or move.
SHELL_WRITE_ANY = re.compile(r"(?<![<&\d>=-])>{1,2}(?!&)(?!\s*(?:/dev/null|\$null|NUL)\b)|\btee\b|\bsed\s+-i"
                             r"|Set-Content|Add-Content|Out-File|\b(?:cp|mv)\s|Copy-Item|Move-Item")
# A dated journal path: bare, or quoted (then it may hold spaces, as Windows home folders do).
JOURNAL_DATED = (r"(?:\"[^\"\n]*?|'[^'\n]*?|[^\s\"'<>|;&]*)journal/(\d{4}-\d{2}-\d{2})\.md(?![\w.])")
# Certain: the write's own target is a dated journal file: a redirect, tee, sed -i, a content cmdlet (flags
# with values allowed before the path), a copy/move whose last argument is one, open() of it in a write mode,
# or Path(…journal/D.md).write_text().
SHELL_TO_JOURNAL = re.compile(
    r"(?<![<&\d=-])>{1,2}\s*" + JOURNAL_DATED
    + r"|(?:\btee\b|\bsed\s+-i\S*|Add-Content|Set-Content|Out-File)(?:\s+(?:-\w+(?:\s+(?![\"'])[^\s-]\S*)?|'[^']*'|\"[^\"]*\"))*?\s+"
    + JOURNAL_DATED
    + r"|(?:\b(?:cp|mv)\b|Copy-Item|Move-Item).*\s" + JOURNAL_DATED + r"[\"']?\s*$"
    + r"|\bopen\(\s*[fr]?" + JOURNAL_DATED + r"[\"']\s*,\s*(?:mode\s*=\s*)?" + _MODE
    + r"|" + JOURNAL_DATED + r"[\"']\s*\)\s*\.(?:write_text\(|open\(\s*(?:mode\s*=\s*)?" + _MODE + r")")
# The home repo's journal folder as a path part (journal/…, "journal" in a path join); not app.db-journal or journalctl.
JOURNAL_REF = re.compile(r"(?<![\w.-])journal(?:/|['\"])")
SHELL_STATEMENT = re.compile(r"\n|;|&&|\|\|")
# A maybe-write counts if a journal entry heading (`## <name> HH:MM`) is stamped this close to the command and
# the command itself carries that heading's name (so another session's entry doesn't count for this one).
ENTRY_HEADING = re.compile(r"(?m)^##\s+(.*?)\s+(\d{1,2}):(\d{2})\b")
ENTRY_WINDOW = dt.timedelta(minutes=10)
# A session of 1-2 prompts is recorded only if it did real work: a git commit, or an edit in its own directory.
GIT_COMMIT = re.compile(r"(?:^|\s)git(?:\s+-[cC]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+-[\w-]+(?:=\S+)?)*\s+commit(?![\w-])")
SHELL_ARG = r"(\"[^\"]*\"|'[^']*'|\S+)"
SHELL_CD = re.compile(r"[\s(]*(?:cd|pushd|Set-Location)\s+(?:--\s+)?" + SHELL_ARG)
HEREDOC = re.compile(r"(<<-?\s*(['\"]?)(\w+)\2[^\n]*)\n.*?^\s*\3\b", re.S | re.M)  # \1: all but the body
HEADLESS = re.compile(r'"entrypoint"\s*:\s*"sdk')  # claude -p and the Agent SDK: scripted, usually one prompt
PENDING_MAX_AGE = 7  # days: a session whose last prompt is older than this isn't worth catching up


def _when(stamp: tuple[str, str] | None) -> dt.datetime | None:
    """A TIMESTAMP match (minute, offset) as an aware local datetime; no offset means local time."""
    if not stamp:
        return None
    minute, tz = stamp
    try:
        return dt.datetime.fromisoformat(minute + ("+00:00" if tz == "Z" else tz)).astimezone()
    except ValueError:
        return None


def _norm(p: str) -> str:
    """Lowercase, forward slashes, runs of slashes collapsed (JSON-escaped backslashes, UNC paths)."""
    return re.sub(r"/+", "/", p.replace("\\", "/")).rstrip("/").lower()


def _tool_uses(obj):
    """Yield (name, input) for every tool_use block in a transcript record."""
    msg = obj.get("message") if isinstance(obj, dict) else None
    content = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                yield block.get("name", ""), block.get("input") or {}


def _tool_target(name: str, inp: dict) -> tuple[str, bool] | None:
    """(what a tool call acts on, whether it writes): the command for shell tools, else the file path."""
    if name in SHELL_TOOLS:
        cmd = str(inp.get("command") or "")
        return cmd, bool(SHELL_WRITE.search(cmd))
    path = inp.get("file_path") or inp.get("path") or inp.get("notebook_path")
    return (str(path), name in WRITE_TOOLS) if path else None


def _may_write_journal(text: str) -> bool:
    """Whether a command or script names the journal and writes something."""
    return bool(JOURNAL_REF.search(text) and (SHELL_WRITE_ANY.search(text) or SCRIPT_WRITE.search(text)))


def _runs_script(name: str, cmd: str) -> bool:
    """Whether a shell command runs the script file `name`: as the command itself, or through an interpreter."""
    if name not in cmd:
        return False
    rx = re.compile(r"""(?:^\s*(?:\w+=\S*\s+)*(?:[&.]\s+)?["']?(?:[^\s"']*/)?"""
                    r"""|(?:^|[\s/])(?:python[\d.]*|py|uv|node|bun|deno|tsx|ruby|perl|bash|sh|zsh|pwsh|powershell|env)(?:\.exe)?["']?\s(?:.*[\s"'/])?)"""
                    + re.escape(name) + r"""(?=["'\s]|$)""")
    return any(rx.search(st) for st in SHELL_STATEMENT.split(cmd))


def _edits_project(path: str, roots: set[str], repo: Path) -> bool:
    """Whether an edited file is the session's own work: under a directory it worked in, and not a temp file,
    an agent file (~/.claude) or a home-repo note."""
    return any(_inside(Path(root, path), Path(root)) and not any(
        _inside(Path(root, path), out) for out in (repo, Path.home() / ".claude", Path(tempfile.gettempdir())))
        for root in roots if root)


def _shell_dir(raw: str, base: Path | None) -> Path | None:
    """The directory a cd or git -C argument names, from base; None if it can't be told (a variable, cd -)."""
    raw = raw.strip("\"')")
    if os.name == "nt":
        raw = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:/", raw)  # Git Bash: /c/Users
    if not raw or raw == "-" or re.search(r"[$`%]", raw):
        return None
    p = Path(raw).expanduser()
    return p if p.is_absolute() or raw.startswith("/") else base / p if base else None


def _commits_project(cmd: str, cwd: str, repo: Path) -> bool:
    """Whether a shell command, run in cwd, makes a git commit somewhere other than the home repo. A commit
    in a directory that can't be told doesn't count: a false entry costs more than a missed one."""
    where = Path(cwd) if cwd else None
    for st in SHELL_STATEMENT.split(HEREDOC.sub(r"\1", cmd)):
        if m := SHELL_CD.match(st):
            where = _shell_dir(m.group(1), where)
        elif (m := GIT_COMMIT.search(st)) and not re.search(r"\s--(?:dry-run|help)\b", st):
            to = re.search(r"\s-C\s+" + SHELL_ARG, m.group())
            target = _shell_dir(to.group(1), where) if to else where
            if target and not _inside(target, repo):
                return True
    return False


def lesson_changes(log: str) -> tuple[int, int, int, int]:
    """Count (new, reinforced, promoted, demoted) lesson changes in `git log -p` output.

    Each added lesson line is paired with the line it replaced in the same hunk (same text first,
    then in order, which covers rewording), and only fields that changed are counted."""
    new = reinforced = promoted = demoted = 0
    hunks, cur = [], ([], [])
    for line in log.splitlines() + ["@@"]:
        if line.startswith(("@@", "diff --git")):
            if cur[0] or cur[1]:
                hunks.append(cur)
            cur = ([], [])
        elif line.startswith("-- "):
            cur[0].append(parse_lesson_line(line[1:]))
        elif line.startswith("+- "):
            cur[1].append(parse_lesson_line(line[1:]))
    for removed, added in hunks:
        pairs, left = [], []
        for a in added:
            match = next((r for r in removed if r["text"].lower() == a["text"].lower()), None)
            if match:
                removed.remove(match)
                pairs.append((match, a))
            else:
                left.append(a)
        pairs += zip(removed, left)
        new += max(0, len(left) - len(removed))
        for old, a in pairs:
            reinforced += (a["seen"] or 0) > (old["seen"] or 0)
            promoted += a["promoted"] is not None and old["promoted"] is None  # "promoted:" with no value counts
            demoted += a["demoted"] is not None and old["demoted"] is None
    return new, reinforced, promoted, demoted


def cmd_usage(args: list[str]) -> int:
    if AGENT != "claude":
        print(f"{AGENT_NAMES[AGENT]} transcript usage metrics unavailable; do not infer unread files from missing data.")
        return 0
    repo = require_repo()
    days = int(args[0]) if args and args[0].isdigit() else 30
    since = dt.datetime.now().timestamp() - days * 86400
    base = _norm(str(repo))
    root = base + "/"
    # the whole repo path, not a sibling folder such as home-repo-workspace
    whole_base = re.compile(re.escape(base) + r"(?![\w.-])")
    name_hint = re.compile(re.escape(repo.name), re.I).search  # no-copy gate before normalizing a line

    def mentions_repo(text: str) -> bool:
        return bool(name_hint(text)) and bool(whole_base.search(_norm(text)))

    reads: dict[str, set] = {}
    writes: dict[str, int] = {}
    sessions_total = sessions_touching = 0

    projects = CLAUDE_PROJECTS
    for t in projects.rglob("*.jsonl") if projects.is_dir() else []:
        try:
            if t.stat().st_mtime < since:
                continue
        except OSError:
            continue
        sessions_total += 1
        touched = False
        for line in read(t).splitlines():
            if not mentions_repo(line):
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            for name, inp in _tool_uses(obj):
                target = _tool_target(name, inp)
                if not target:
                    continue
                what, is_write = target
                if name in SHELL_TOOLS:
                    if not mentions_repo(what):
                        continue
                    rels = {m.lower() for m in SHELL_FILE.findall(what.replace("\\", "/"))}
                else:
                    n = _norm(what)
                    if not (n == base or n.startswith(root)):
                        continue
                    rels = {n[len(root):] or "."} if is_write or name in READ_TOOLS else set()
                touched = True
                for rel in rels:
                    if is_write:
                        writes[rel] = writes.get(rel, 0) + 1
                    else:
                        reads.setdefault(rel, set()).add(t.stem)
        sessions_touching += touched

    print("coverage: local Claude Code transcripts only; other agents (Codex, Gemini CLI, ...) are not measured.")
    print(f"window: last {days} days; transcripts scanned: {sessions_total}; touching home repo: {sessions_touching}")
    files = sorted({*reads, *writes}, key=lambda f: (-len(reads.get(f, ())), f))
    print(f"{'file':55} {'read in N sessions':>18} {'writes':>7}")
    for f in files:
        print(f"{f[:55]:55} {len(reads.get(f, ())):>18} {writes.get(f, 0):>7}")

    tracked = [p.relative_to(repo).as_posix().lower() for p in repo.rglob("*.md")
               if ".git" not in p.parts and "archive" not in p.parts]
    never = [f for f in tracked if f not in reads]
    if never:
        print(f"no observed read in Claude transcripts ({len(never)}): " + ", ".join(sorted(never)))

    log = git(repo, "log", f"--since={days}.days", "-p", "--format=", "--", "references/lessons.md")
    new, reinforced, promoted, demoted = lesson_changes(log)
    if is_git_repo(repo):
        print(f"lessons in window: {new} new, {reinforced} reinforced, {promoted} promoted, {demoted} demoted (from git history)")
    else:
        print("lessons in window: unknown (home repo is not a git repository)")
    return 0


def cmd_journal_expire(args: list[str]) -> int:
    repo = require_repo()
    weeks = int(args[0]) if args and args[0].isdigit() else 6
    cutoff = dt.date.today() - dt.timedelta(weeks=weeks)
    live = {p.stem.lower() for p in (repo / "tasks").glob("*.md")} - {"active", "backlog"}
    # an open task named anywhere in a file (heading or bullet), as a whole word
    named = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, sorted(live, key=len, reverse=True))) + r")(?![\w-])") if live else None
    expirable, kept = [], []
    for j in sorted((repo / "journal").glob("*.md")):
        try:
            day = dt.date.fromisoformat(j.stem)
        except ValueError:
            continue
        if day >= cutoff:
            continue
        still_open = sorted(set(named.findall(read(j).lower()))) if named else []
        (kept if still_open else expirable).append((j.relative_to(repo).as_posix(), still_open))
    print(f"journal files older than {weeks} weeks: {len(expirable) + len(kept)}")
    for f, _ in expirable:
        print(f"  expirable: {f}")
    for f, open_tasks in kept:
        print(f"  keep (open tasks: {', '.join(open_tasks)}): {f}")
    return 0


def _hook_input() -> dict:
    try:
        return json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return {}


def cmd_hook_session_start() -> int:
    return print_context(_hook_input())


def cmd_context() -> int:
    """Read-only startup context for hosts without the Claude hook protocol."""
    if not locate():
        print("[home-repo] No home repo yet. Ask for \"set up my home repo\" when you want one.")
        return 0
    return print_context({"session_id": dt.date.today().isoformat()})


def task_repos(tf: Path) -> set[str]:
    """Lower-cased repo names on a task file's "Repos:" line (in its first 4 lines)."""
    head = "\n".join(read(tf).splitlines()[:4]).lower()
    m = re.search(r"repos:\s*([^\n|]+)", head)
    # each repo may carry its own "(base main)"; split on the commas outside parentheses
    names = re.split(r",(?![^()]*\))", m.group(1)) if m else []
    return {s for n in names if (s := n.split("(")[0].strip(" `"))}


def match_tasks(repo: Path, cwd: Path) -> tuple[list[str], list[tuple[int, str]], list[str]]:
    """Which tasks a directory belongs to. Match whole path components or whole dash-separated runs in them
    (a substring test would match task "api" in /work/orders-api). Three tiers, strongest first:
    - named: a component is the task name (the workspace is named after the task).
    - parent: the task name is a dash-separated run inside a component: a sub-workspace such as
      export-timeout-review, or a worktree named <repo>-<task> (the pointer missed every one of those).
      Only for names of 2+ words, so task "api" doesn't claim api-gateway or orders-api.
      Returned as (name length, path) so callers can prefer the longest name.
    - by_repo: the task's "Repos:" line lists a component. Weak: most tasks share a repo, and a list of
      several was never the right one in use (0 of 3), so the pointer names it only when it is the only match.
    """
    named, parent, by_repo = [], [], []
    cwd_parts = {p.lower() for p in cwd.parts}
    for tf in task_files(repo):
        rel, stem = tf.relative_to(repo).as_posix(), tf.stem.lower()
        if stem in cwd_parts:
            named.append(rel)
        elif "-" in stem and any(f"-{stem}-" in f"-{p}-" for p in cwd_parts):
            parent.append((len(stem), rel))
        elif task_repos(tf) & cwd_parts:
            by_repo.append(rel)
    return named, parent, by_repo


def own_tasks(named: list[str], parent: list[tuple[int, str]]) -> list[str]:
    """The tasks a directory is named after: exact names, else the longest one inside a component
    (export-timeout-fix beats export-timeout)."""
    return named or [rel for _, rel in sorted(parent)[-1:]]


def _inside(path: Path, root: Path) -> bool:
    """Whether path is root or under it (resolved, so aliases and relative paths compare equal)."""
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def print_context(data: dict) -> int:
    repo = locate()
    if not repo:
        return 0
    cwd = Path(data.get("cwd") or os.getcwd())
    lines = [f"[home-repo] Personal context repo: {repo}. Use the home-repo skill for day/session/task routines."]

    # A workspace whose task was closed from inside it waits here for teardown; don't start new work in it.
    tear = teardown_entries(repo)
    doomed = next((l for l, ws in tear if ws is not None and _inside(cwd, ws)), None)
    if doomed:
        lines.append(f"[home-repo] This workspace's task was closed and the workspace is waiting for teardown "
                     f"(meta/teardown.md: {doomed[:160]}). Check with the user before working here.")

    named, parent, by_repo = match_tasks(repo, cwd)
    own = own_tasks(named, parent)
    pointer = ""
    if named:
        pointer = f"This directory is task {', '.join(named[:3])}. Read it before starting work."
    elif own:
        pointer = f"This directory looks like part of task {own[0]} (named after it). Read it before starting work."
    elif len(by_repo) == 1:
        pointer = f"Open task in this repo: {by_repo[0]}. If this session is for it, read it first."
    if pointer:
        # Built-in memory prompts the agent to save decisions mid-task, when this skill isn't loaded, so they
        # landed in per-directory auto-memory (3 in 6 days; a review found 12 waiting). Say where they go.
        lines.append(f"[home-repo] {pointer} Record its decisions and gotchas there "
                     "(## Decisions, ## Gotchas), not in built-in memory.")

    # A promoted lesson is already a rule, check or skill; 3 of them took 316 of 1055 slots. A demoted one
    # is no longer enforced anywhere, so it can be recalled again.
    recalled = [l for l in lessons_for(repo, cwd, own) if not l["promoted"] or l["demoted"]]
    if recalled:
        lines.append(f"[home-repo] Lessons for this repo (references/lessons.md; reinforce any that help):")
        for l in pick_recall(recalled, str(data.get("session_id") or "")):
            lines.append(f"  - {l['text'][:180]}")
        if len(recalled) > MAX_RECALL:
            lines.append(f"  … {len(recalled) - MAX_RECALL} more: home_repo.py lessons --repo")

    # Pending sessions get caught up from the home repo (start-day, review), so say so only there. Shown in
    # every project session, the line was printed 42 times in a week and acted on twice.
    pend = pending_lines(repo)
    if pend and _inside(cwd, repo):
        oldest = min((m.group(1) for m in map(re.compile(r"^- (\d{4}-\d{2}-\d{2})").match, pend) if m), default="")
        since = f" (oldest {oldest})" if oldest else ""
        lines.append(f"[home-repo] {len(pend)} earlier session(s) ended without a journal entry{since}; "
                     "once the user's request is done, offer to catch up (end-session.md, \"Catching up\").")
    # Same for teardowns: listed in the home repo; each runs from its own "run from" directory, never inside
    # the workspace being removed or the home repo.
    if tear and _inside(cwd, repo):
        lines.append(f"[home-repo] {len(tear)} pending teardown(s) from closes run inside their own workspace "
                     "(meta/teardown.md); run each from its 'run from' directory, verify it, drop the line (start-day.md).")
    print("\n".join(lines))
    return 0


def cmd_hook_session_end() -> int:
    repo = locate()
    if not repo:
        return 0
    data = _hook_input()
    transcript = data.get("transcript_path") or ""
    cwd = data.get("cwd") or ""
    if cwd and Path(cwd).resolve() == repo:
        return 0  # sessions maintaining the repo itself journal in-line (not its subfolders, e.g. a knowledge folder)
    try:
        lines = open(transcript, encoding="utf-8", errors="replace") if transcript else []
    except OSError:
        lines = []

    turns: list[dt.datetime | None] = []  # prompts the user typed (tool results are also "user" records)
    stamps: set[tuple[str, str]] = set()  # (minute, offset) of every record: the dates the session spanned
    writes_seen: list[tuple[str, dt.datetime | None]] = []  # (journal date, when): writes the transcript shows
    candidates: list[tuple[dt.datetime, str]] = []  # (when, command): shell commands that may have written one
    scripts: dict[str, str] = {}  # file name -> content: files written in the session that would write the journal
    start = ""  # the directory the session began in; SessionEnd's cwd may be a later one
    worked = headless = False  # real work, and a scripted run: both only matter for a session of 1-2 prompts
    for l in lines:  # one pass, one line in memory at a time
        m = TIMESTAMP.search(l)
        if m:
            stamps.add(m.groups(""))
        # only typed prompts and some tool calls need parsing (tool results are the bulk): calls that name the
        # journal or may run a script that does, and, while the session is short, any that may be real work
        if not ('"user"' in l and '"tool_result"' not in l) and not (
                '"tool_use"' in l and ("journal" in l or scripts or len(turns) < 3)):
            continue
        headless = headless or bool(HEADLESS.search(l))
        try:
            obj = json.loads(l)
        except ValueError:
            continue
        when = _when(m.groups("") if m else None)
        here = (obj.get("cwd") if isinstance(obj, dict) else "") or cwd  # where this record's tool call ran
        start = start or here
        turns += [when for _ in _user_texts(obj, paste="(paste)")]
        for name, inp in _tool_uses(obj):
            target = _tool_target(name, inp)
            if not target:
                continue
            text = target[0].replace("\\", "/")
            if name not in SHELL_TOOLS:
                if target[1]:  # reading today's journal is not writing one
                    writes_seen += [(d, when) for d in JOURNAL_FILE.findall(text)]
                    worked = worked or (len(turns) < 3 and _edits_project(target[0], {start, here}, repo))
                    file = text.rsplit("/", 1)[-1]
                    before = scripts.pop(file, "")
                    body = str(inp.get("content") or "")
                    if name != "Write":  # an edit adds its new text; a write replaces the file
                        edits = inp.get("edits") if isinstance(inp.get("edits"), list) else [inp]
                        body = "\n".join([before] + [str(e.get("new_string") or "") for e in edits if isinstance(e, dict)])
                    body = body.replace("\\", "/")
                    if _may_write_journal(body):
                        scripts[file] = body
                continue
            worked = worked or (len(turns) < 3 and _commits_project(text, here, repo))
            # Maybe: runs a script file written earlier in the session that writes the journal.
            if when:
                candidates += [(when, f"{body}\n{text}") for s, body in scripts.items() if _runs_script(s, text)]
            # Certain: a statement's write targets a dated journal path itself (see SHELL_TO_JOURNAL).
            dated = {g for st in SHELL_STATEMENT.split(text) for m2 in SHELL_TO_JOURNAL.finditer(st)
                     for g in m2.groups() if g}
            if dated:
                writes_seen += [(d, when) for d in dated]
            elif when and _may_write_journal(text):
                # Maybe: names the journal and writes something, e.g. a path in a variable
                # (J=…/journal/$d.md; echo … >> "$J") or built in a script.
                candidates.append((when, text))
    if hasattr(lines, "close"):
        lines.close()
    days = {dt.date.today().isoformat()}
    times = [t for t in (_when(s) for s in stamps) if t]
    days |= {t.date().isoformat() for t in times}
    if not turns or (len(turns) < 3 and (headless or not worked)):
        return 0  # trivial session; not worth journaling
    typed = [t for t in turns if t]
    if typed and max(typed) < dt.datetime.now().astimezone() - dt.timedelta(days=PENDING_MAX_AGE):
        return 0  # e.g. a session from before adoption that ended when its terminal finally closed
    # A maybe-write counts if a spanned day's journal has an entry heading stamped within minutes of the command,
    # and the command carries that heading's name (the entry text it wrote). The content, not the file's change
    # time: the day's journal is shared, and other sessions (or a pull) keep appending to it.
    if candidates:
        stamped = []
        for d in days:
            for name_, hh, mm in ENTRY_HEADING.findall(read(repo / "journal" / f"{d}.md")):
                try:
                    stamped.append((d, name_.strip(), dt.datetime.fromisoformat(f"{d}T{int(hh):02d}:{mm}").astimezone()))
                except ValueError:
                    pass
        writes_seen += [(d, w) for w, cmd in candidates for d, name_, t in stamped
                        if name_ and name_ in cmd and abs(t - w) <= ENTRY_WINDOW]
    # Only entries for days the session spanned count (fixing an old journal's typo doesn't cover today's work).
    spanned = [(d, w) for d, w in writes_seen if d in days]
    if spanned:
        # Covered, unless the session went on to work on a day later than the newest journal day it wrote:
        # one entry on day 1 of a session that ran for days used to clear all of it, and a late note added to
        # an earlier day's journal doesn't cover the day it was written on.
        newest = max(d for d, _ in spanned)
        if sum(t.date().isoformat() > newest for t in typed) < 3:
            return 0

    now = dt.datetime.now()
    entry = f"- {now:%Y-%m-%d %H:%M} | cwd {cwd} | transcript {transcript}\n"
    pend = repo / "meta" / "pending.md"
    pend.parent.mkdir(parents=True, exist_ok=True)
    if not pend.exists():
        pend.write_text("# Pending sessions (ended without a journal entry)\n\n", encoding="utf-8")
    with pend.open("a", encoding="utf-8") as f:
        f.write(entry)
    return 0


RULE_PATTERNS = re.compile(
    r"(?i)\b(from now on|going forward|in (the )?future|every time|whenever"
    r"|without (my|me|asking|your asking)|unless i (say|ask|approve)"
    r"|(never|always) [a-z]+"
    r"|(don'?t|do not) (ever|again)"
    r"|no (auto(matic)?|more) [a-z]+"
    r"|remember (that|to)"
    r"|stop [a-z]+ing"
    r"|add (a|this|that|the|another) (new )?rule|(update|change) (the|my|this) preferences?"
    r"|make a note\b.*\bprefer)\b")  # a bare "I'd prefer" is mostly about the work at hand
RULE_QUESTION = re.compile(r"\?[\"'\u201d\u2019)\]]*$")
ASKING = re.compile(r"(?i)(^|[,;] )(why|how)\b")  # a question typed without its "?"
LONG_MESSAGE = 1500  # characters; longer is probably a paste, with the user's own words at either end


def _states_rule(sent: str) -> bool:
    """A rule phrase, not in a question. "why/how" after the phrase is part of the rule ("always say what
    changed, why it changed")."""
    rule, asking = RULE_PATTERNS.search(sent), ASKING.search(sent)
    return bool(rule) and not RULE_QUESTION.search(sent) and not (asking and asking.start() < rule.start())


def _rule_sentences(text: str) -> list[str]:
    """Sentences that may state a standing rule: no questions, and only the ends of a long message.

    Of 20 false matches in the third Trellis report, 9 were questions and 5 pasted text (_user_texts drops marked pastes)."""
    sents = [s for s in (" ".join(s.split()) for s in re.split(r"(?<=[.!?])\s+|\n+", text)) if s]
    if len(text) > LONG_MESSAGE and len(sents) > 6:
        sents = sents[:3] + sents[-3:]
    return [s for s in sents if 8 <= len(s) <= 300 and _states_rule(s)]


# The closing tag repeats the opening one's id, so a tag inside the paste, or one merely mentioned, doesn't match.
PASTED = re.compile(r"<pasted_content\b([^>]*)>.*?</pasted_content\1>", re.S)


def _user_texts(obj, paste: str = "\n"):
    """Yield text the user typed (not pastes, tool results, commands, or injected context).

    `paste` stands in for each marked paste; SessionEnd passes a word, so a paste-only prompt still counts as one."""
    if not isinstance(obj, dict) or obj.get("type") != "user":
        return
    if obj.get("isMeta") or obj.get("isSidechain") or obj.get("isCompactSummary"):
        return
    content = (obj.get("message") or {}).get("content")
    blocks = [content] if isinstance(content, str) else [
        b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]
    for text in blocks:
        text = PASTED.sub(paste, text or "")  # first: a message may open with a paste and go on in the user's words
        if text.strip() and not text.lstrip().startswith("<") and not text.startswith("This session is being continued"):
            yield text


# ---------- knowledge folder (LLM Wiki) ----------

WIKI_SKIP = {"index.md", "log.md", "agents.md", "claude.md", "readme.md"}
# links in index.md: [text](page.md), [text](<my page.md>), [[page]] / [[page.md]], or `page.md`
WIKI_LINK = re.compile(r"\]\(<([^>]+\.md)>\)|\]\(([^)\s#]+\.md)(?:#[^)]*)?\)"
                       r"|\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]|`([^`\s]+\.md)`")
# a log entry: the date, then the operation as its own word (`- 2026-09-01 ingest: …`, `## [2026-09-01] lint | …`)
WIKI_LOG_ENTRY = re.compile(r"(?i)(\d{4}-\d{2}-\d{2})\]?[\s,:|*\-–—]*(ingest|query|lint)\b")
WIKI_LOG_OPS = ("ingest", "query", "lint")
WIKI_LINT_STALE = 30


def knowledge_path(repo: Path) -> Path | None:
    """The folder on the map's `knowledge:` line, relative to the home repo. Accepts the usual map styles:
    `- knowledge: notes/career`, `` - `knowledge: notes/career`: my wiki ``, `- knowledge: `~/My Notes`: …`,
    `- **knowledge:** notes/career`, and `- knowledge: notes/career: my wiki`."""
    mf = map_file(repo)
    for line in read(mf).splitlines() if mf else []:
        s = line.strip().lstrip("-*> ").replace("**", "").lstrip("`")
        if not s.lower().startswith("knowledge:"):
            continue
        rest = s[len("knowledge:"):].strip()
        if rest.startswith("`"):
            path = rest[1:].split("`", 1)[0]
        else:  # up to a closing backtick, or the ": description" / " — description" after the path
            path = re.split(r"`|:\s| [—–(-] ?", rest, maxsplit=1)[0]
        path = path.strip().rstrip(":,;.")
        if path and not path.startswith("<"):  # "<path>" is the template's placeholder
            p = Path(path).expanduser()
            return (p if p.is_absolute() else repo / p).resolve()
    return None


def wiki_roots(base: Path) -> list[Path]:
    """The folder itself if it has an index.md, else its direct subfolders that do (e.g. my_knowledge/career)."""
    if (base / "index.md").is_file():
        return [base]
    if not base.is_dir():
        return []
    return sorted(d for d in base.iterdir() if d.is_dir() and (d / "index.md").is_file())


def wiki_files(root: Path) -> list[Path]:
    """Files of this wiki: skips hidden folders and nested folders that are wikis of their own (own index.md)."""
    out = []
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and not (Path(d, x) / "index.md").is_file())
        out += [Path(d, n) for n in sorted(names) if not n.startswith(".")]
    return out


def _mentioned(name: str, corpus: str) -> bool:
    """The file name or its stem appears as a whole token (so `sre.md` isn't found inside `posting-sre.md`)."""
    stem = name.rsplit(".", 1)[0]
    return any(re.search(r"(?<![\w-])" + re.escape(t) + r"(?![\w-])", corpus) for t in {name, stem} if t)


def wiki_report(root: Path) -> list[str]:
    def rel(p: Path) -> str:
        return p.relative_to(root).as_posix()

    files = wiki_files(root)
    sources = [p for p in files if p.relative_to(root).parts[0].lower() == "sources"]
    pages = [p for p in files if p.suffix.lower() == ".md" and p not in sources and p.name.lower() not in WIKI_SKIP]
    page_names = {p.name.lower() for p in pages}
    index = read(root / "index.md")

    linked_paths: set[str] = set()  # links with a folder must match that path
    linked_names: set[str] = set()  # bare names and [[wikilinks]] match a page of that name anywhere
    missing: set[str] = set()
    for m in WIKI_LINK.finditer(index):
        target = m.group(1) or m.group(2) or m.group(4)
        if target is None:
            target = m.group(3).strip()
            target = target if target.lower().endswith(".md") else target + ".md"
        if "://" in target:
            continue  # an external link, not a page
        target = urllib.parse.unquote(target)
        target = target[2:] if target.startswith("./") else target
        name = Path(target).name.lower()
        if name in WIKI_SKIP:
            continue
        if "/" in target:
            linked_paths.add(target.lower())
            found = (root / target).is_file()
        else:
            linked_names.add(name)
            found = name in page_names
        if not found:
            missing.add(target)
    orphans = sorted(rel(p) for p in pages if rel(p).lower() not in linked_paths and p.name.lower() not in linked_names)

    log = read(root / "log.md")
    corpus = "\n".join([log, index, *(read(p) for p in pages)]).lower()
    unmentioned = sorted(rel(p) for p in sources if not _mentioned(p.name.lower(), corpus))

    last: dict[str, str] = {}
    for m in WIKI_LOG_ENTRY.finditer(log):
        k = m.group(2).lower()
        last[k] = max(last.get(k, ""), m.group(1))

    out = [f"wiki: {root}", f"  pages: {len(pages)}   sources: {len(sources)}"]
    if orphans:
        out.append(f"  pages not in index.md: {', '.join(orphans)}")
    if missing:
        out.append(f"  index.md links to missing files: {', '.join(sorted(missing))}")
    if unmentioned:
        out.append(f"  sources whose file name no page or log.md mentions (not ingested?): {', '.join(unmentioned)}")
    out.append("  last: " + "   ".join(f"{op} {last.get(op, 'never')}" for op in WIKI_LOG_OPS))
    age = _days_since(last.get("lint"))
    if age is None or age > WIKI_LINT_STALE:
        out.append(f"  lint due ({'never run' if age is None else f'last {age} days ago'}): offer a report-only lint")
    return out


def cmd_wiki_status(args: list[str]) -> int:
    """Read-only health summary of the user's knowledge (LLM-Wiki) folder. Never writes."""
    if args:
        base = Path(args[0]).expanduser().resolve()
    else:
        base = knowledge_path(require_repo())
        if base is None:
            print("no knowledge folder mapped (a `knowledge: <path>` line in the map adopts one)")
            return 1
    roots = wiki_roots(base)
    if not roots:
        print(f"{base}: no index.md here or in its direct subfolders, so not an LLM-Wiki folder")
        return 1
    for r in roots:
        print("\n".join(wiki_report(r)))
    return 0


def cmd_rules(args: list[str]) -> int:
    """Standing rules the user stated in recent sessions: candidates to capture, not facts."""
    if AGENT != "claude":
        print(f"{AGENT_NAMES[AGENT]} transcript rule extraction unavailable; use rules stated in the current conversation.")
        return 0
    days = int(args[0]) if args and args[0].isdigit() else 14
    since = dt.datetime.now().timestamp() - days * 86400
    projects = CLAUDE_PROJECTS
    seen: set[str] = set()
    found = []
    for t in projects.rglob("*.jsonl") if projects.is_dir() else []:
        try:
            if t.stat().st_mtime < since:
                continue
        except OSError:
            continue
        for line in read(t).splitlines():
            if '"user"' not in line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            for text in _user_texts(obj):
                for sent in _rule_sentences(text):
                    if sent.lower() not in seen:
                        seen.add(sent.lower())
                        where = Path(str(obj.get("cwd") or "")).name or "?"
                        found.append((str(obj.get("timestamp", ""))[:10], where, sent[:200]))
    found.sort()
    for day, where, sent in found[-60:]:
        print(f"{day}  [{where}]  {sent}")
    print(f"{len(found)} candidate(s) in the last {days} days. Heuristic: confirm each with the user before saving.",
          file=sys.stderr)
    return 0


def _frontmatter(text: str) -> dict:
    m = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    found = (re.search(rf"(?m)^\s*{key}:\s*(.+?)\s*$", m.group(1)) for key in ("name", "description", "type"))
    return {f.group(0).split(":", 1)[0].strip(): f.group(1).strip("'\"") for f in found if f}


def _project_cwd(project: Path) -> Path | None:
    """The working directory a Claude project folder belongs to, from the first "cwd" in its transcripts.
    Folder names flatten the path (every non-alphanumeric becomes '-'), so they can't be matched reliably."""
    for t in project.glob("*.jsonl"):
        try:
            with t.open(encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"cwd"' in line:
                        try:
                            cwd = json.loads(line).get("cwd")
                        except ValueError:
                            continue
                        if cwd:
                            return Path(cwd)
        except OSError:
            continue
    return None


def cmd_auto_memory(args: list[str]) -> int:
    """Claude auto-memory entries that look like task decisions, matched to the open tasks they may belong to."""
    if AGENT != "claude":
        print(f"{AGENT_NAMES[AGENT]} has no Claude auto-memory to sweep; use the agent's own memory tools, if any.")
        return 0
    repo = require_repo()
    show_all = "--all" in args
    shown = hidden = hidden_dirs = 0
    for mem in sorted(CLAUDE_PROJECTS.glob("*/memory")):
        entries = []
        for f in sorted(mem.glob("*.md")):
            if f.name == "MEMORY.md":
                continue
            fm = _frontmatter(read(f))
            kind = fm.get("type", "?")
            if kind == "project" or show_all:  # --all also lists other types: the cross-project sweep needs them
                day = dt.date.fromtimestamp(f.stat().st_mtime).isoformat()
                entries.append(f"  - [{kind}] {fm.get('name', f.stem)}: {fm.get('description', '')[:160]}"
                               f"  ({f.name}, {day})")
        if not entries:
            continue
        # The same tiers as the startup pointer; every by-repo match counts, since memory is kept per repo.
        # Transcripts expire (~30 days) but memory stays: then guess from the flattened folder name.
        cwd = _project_cwd(mem.parent)
        if cwd:
            named, parent, by_repo = match_tasks(repo, cwd)
            matched = [Path(rel).stem for rel in named + [r for _, r in parent] + by_repo]
        else:
            # Like match_tasks, as far as a flattened name allows: a 2+ word task name as a whole dash run,
            # a one-word task name or a repo as the last component ("/" and "-" can't be told apart here).
            folder = mem.parent.name.lower()
            flat = lambda n: re.sub(r"[^a-z0-9]", "-", n.lower())
            matched = [tf.stem for tf in task_files(repo)
                       if ("-" in tf.stem and f"-{flat(tf.stem)}-" in f"{folder}-")
                       or any(folder.endswith("-" + flat(n)) for n in task_repos(tf) | {tf.stem})]
        if not matched and not show_all:
            hidden, hidden_dirs = hidden + len(entries), hidden_dirs + 1
            continue
        shown += len(entries)
        label = ("open tasks: " + ", ".join(matched) if matched else "no open task") + ("" if cwd else ", guessed from the folder name")
        print(f"{mem}  ({label})")
        print("\n".join(entries))
    print(f"{shown} entr{'y' if shown == 1 else 'ies'} listed; review.md step 6 says what to do with them.")
    if hidden:
        print(f"{hidden} more in {hidden_dirs} folder(s) with no open task (auto-memory --all).")
    return 0


SKILL_DIR = Path(__file__).resolve().parents[1]
SKILL_REF = re.compile(r"\b(?:routines|references|templates)/[\w.-]+\.md\b")
# Files the routines name that live in the user's home repo, not in this skill folder.
HOME_REPO_FILES = {"references/lessons.md", "references/style.md", "references/environment.md"}
# Where each host loads user skills from (a project's own skill folder also works; that is reported, not failed).
HOST_SKILL_DIRS = {"claude": [".claude/skills"], "codex": [".agents/skills"],
                   "gemini": [".gemini/skills", ".agents/skills"]}



def _claude_settings(cwd: Path) -> list[tuple[Path, dict]]:
    """Claude Code settings files that apply here, lowest precedence first (user, then project, then local).
    Managed settings aren't read; doctor says so when it matters."""
    roots = [cwd]
    top = git_toplevel(cwd)
    if top and top.resolve() != cwd.resolve():
        roots.append(top)
    files = [Path.home() / ".claude" / "settings.json"]
    for name in ("settings.json", "settings.local.json"):
        files += [r / ".claude" / name for r in reversed(roots)]
    out, seen = [], set()
    for f in files:
        if not f.is_file() or f.resolve() in seen:
            continue
        seen.add(f.resolve())
        try:
            data = json.loads(read(f))
        except ValueError:
            continue
        if isinstance(data, dict):
            out.append((f, data))
    return out


def _settings_path(entry: str, cwd: Path, rule: bool = False) -> Path | None:
    """A sandbox path (`~/x`, `/abs`, relative) or an Edit(...) rule path (`~/x`, `//abs`, `/x` = under the
    project folder, relative) as a folder; both anchor relative paths at the session folder.
    Trailing globs are dropped; anything with a glob earlier in the path is skipped (no false "covered")."""
    e = entry.strip().replace("\\", "/")
    e = re.sub(r"(/\*\*?)+/?$", "", e) or "/"
    if "*" in e or "?" in e:
        return None
    if e.startswith("~"):
        return Path(os.path.expanduser(e))
    if e.startswith("//"):
        return Path(e[1:])
    if rule and e.startswith("/"):
        return Path(str(cwd) + "/" + e.lstrip("/"))  # not cwd / e: a drive path would reset the join
    p = Path(e)
    return p if p.is_absolute() else cwd / e


def sandbox_report(repo: Path, cwd: Path) -> tuple[str, str] | None:
    """Is Claude Code's Bash sandbox on here, and may it write to the home repo? Returns (level, message), or None
    when no settings file turns it on. In use, shell writes from worktree sessions exited 1 with no output while
    editor-tool writes worked (#20): sandboxed commands may write only to the session folder plus allowed paths."""
    files = _claude_settings(cwd)
    enabled, where = None, None
    allowed: list[tuple[str, bool]] = []
    for f, data in files:
        sb = data.get("sandbox")
        if isinstance(sb, dict):
            if "enabled" in sb:
                enabled, where = bool(sb["enabled"]), f
            fs = sb.get("filesystem")
            if isinstance(fs, dict) and isinstance(fs.get("allowWrite"), list):
                allowed += [(x, False) for x in fs["allowWrite"] if isinstance(x, str)]
        perms = data.get("permissions")
        if isinstance(perms, dict) and isinstance(perms.get("allow"), list):
            allowed += [(m.group(1), True) for x in perms["allow"]
                        if isinstance(x, str) and (m := re.fullmatch(r"Edit\((.+)\)", x.strip()))]
    if not enabled:
        return None
    if _inside(cwd, repo):
        return ("ok", f"Claude Code sandbox on ({where}); this session runs inside the home repo, so it can write there")
    for a, rule in allowed:
        ap = _settings_path(a, cwd, rule)
        if ap is not None and _inside(repo, ap):
            return ("ok", f"Claude Code sandbox on ({where}); the home repo is writable through `{a}`")
    fix = json.dumps({"sandbox": {"filesystem": {"allowWrite": [str(repo).replace(os.sep, "/")]}}})
    return ("warn", f"Claude Code sandbox on ({where}) and the home repo isn't in its writable paths: shell writes "
                    "and git commits there fail from other project folders (often exit 1 with no message, or "
                    f"`Read-only file system` / `Operation not permitted`). Add to ~/.claude/settings.json: {fix} "
                    "(managed settings, if any, can still override this)")


def write_probe(repo: Path) -> str | None:
    """Try to create and delete a file in the home repo from this process. None if it worked, else the error."""
    target = repo / f".trellis-doctor-{os.getpid()}.tmp"
    try:
        target.write_text("probe\n", encoding="utf-8")
        target.unlink()
        return None
    except OSError as e:
        return e.strerror or type(e).__name__


def cmd_doctor() -> int:
    """Installation check, for any host. Read-only apart from one temp file it creates and deletes in the home
    repo to test that this process may write there. Exit 1 if a required piece is missing."""
    problems, notes = [], []
    skill_md = SKILL_DIR / "SKILL.md"
    print(f"skill folder: {SKILL_DIR}")
    if not skill_md.is_file():
        problems.append("SKILL.md missing: copy the whole home-repo folder, not just the script")
    elif not re.search(r"(?m)^name:\s*home-repo\s*$", skill_md.read_text(encoding="utf-8")):
        problems.append("SKILL.md has no `name: home-repo` line")
    if (SKILL_DIR / "home-repo" / "SKILL.md").is_file():
        problems.append(f"nested copy at {SKILL_DIR / 'home-repo'}: move its contents up one level")
    for d in ("routines", "references", "templates", "scripts"):
        if not (SKILL_DIR / d).is_dir() or not any((SKILL_DIR / d).iterdir()):
            problems.append(f"{d}/ missing or empty: copy the whole home-repo folder")
    texts = [skill_md] + sorted((SKILL_DIR / "routines").glob("*.md"))
    referenced = {m for t in texts if t.is_file()
                  for m in SKILL_REF.findall(t.read_text(encoding="utf-8"))} - HOME_REPO_FILES
    missing = sorted(r for r in referenced if not (SKILL_DIR / r).is_file())
    if missing:
        problems.append("referenced files missing: " + ", ".join(missing))
    else:
        print(f"ok: SKILL.md and {len(referenced)} referenced routine/reference/template files present")
    if sys.version_info < (3, 9):
        problems.append(f"Python {sys.version.split()[0]} is too old; 3.9+ is required")
    else:
        print(f"ok: Python {sys.version.split()[0]} ({sys.executable})")
    try:
        subprocess.run(["git", "--version"], capture_output=True, check=True)
        print("ok: git on PATH")
    except (OSError, subprocess.CalledProcessError):
        problems.append("git not found on PATH")
    home = Path.home()
    if AGENT in HOST_SKILL_DIRS:
        expected = [home / d for d in HOST_SKILL_DIRS[AGENT]]
        if SKILL_DIR.parent in expected or (AGENT == "claude" and "plugins" in SKILL_DIR.parts):
            print(f"ok: in a {AGENT} user skill location")
        else:
            notes.append(f"not in a {AGENT} user skill folder ({', '.join(str(e) for e in expected)}); "
                         "fine for a project-level install, otherwise the host won't find it")
    else:
        notes.append("agent `other`: confirm the folder is where your agent loads skills, or that its "
                     "global instructions point at SKILL.md")
    repo = locate()
    if repo:
        print(f"ok: home repo at {repo}")
        cwd = Path.cwd()
        err = write_probe(repo)
        if err:
            host = "Claude Code's sandbox" if AGENT == "claude" else "the agent's sandbox or filesystem approval"
            problems.append(f"can't write to the home repo from {cwd} ({err}): probably {host}. Shell writes and "
                            "commits there will fail; editor-tool writes may still work")
        else:
            print("ok: this process can write to the home repo")
        if AGENT == "claude":
            sb = sandbox_report(repo, cwd)
            if sb and sb[0] == "ok":
                print(f"ok: {sb[1]}")
            elif sb:
                notes.append(sb[1])
    else:
        notes.append("no home repo yet: ask the agent to \"set up my home repo\" (or \"adopt my home repo\")")
    for n in notes:
        print(f"note: {n}")
    for p in problems:
        print(f"FAIL: {p}")
    if problems:
        print("result: installation incomplete")
    elif repo:
        print("result: installed and set up")
    else:
        print("result: installed. Start a new session so the agent loads the skill, then say \"set up my home repo\""
              + (" (Gemini CLI: skills may need enabling in settings)" if AGENT == "gemini" else ""))
    return 1 if problems else 0


COMMANDS = {
    "context": cmd_context,
    "doctor": cmd_doctor,
    "locate": cmd_locate,
    "now": cmd_now,
    "status": cmd_status,
    "hook-session-start": cmd_hook_session_start,
    "hook-session-end": cmd_hook_session_end,
}

if __name__ == "__main__":
    if "--agent" in sys.argv:
        i = sys.argv.index("--agent")
        if i + 1 >= len(sys.argv) or sys.argv[i + 1] not in AGENTS:
            print("--agent requires one of: " + ", ".join(AGENTS), file=sys.stderr)
            sys.exit(64)
        AGENT = sys.argv[i + 1]
        del sys.argv[i:i + 2]
    # Windows pipes default to the ANSI code page (cp1252), which can't print non-ASCII file names
    # or "·"/"—"; check-commit then crashed instead of reporting. Always write UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ARG_COMMANDS = {"lessons": cmd_lessons, "usage": cmd_usage, "journal-expire": cmd_journal_expire,
                    "rules": cmd_rules, "auto-memory": cmd_auto_memory, "backlog-add": cmd_backlog_add, "check-commit": cmd_check_commit, "check-notes": cmd_check_notes, "wiki-status": cmd_wiki_status}
    if len(sys.argv) >= 2 and sys.argv[1] in ARG_COMMANDS:
        try:
            sys.exit(ARG_COMMANDS[sys.argv[1]](sys.argv[2:]))
        except (OSError, RuntimeError, ValueError) as e:
            print(f"error: {e}", file=sys.stderr)
            sys.exit(1)
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(64)
    try:
        sys.exit(COMMANDS[sys.argv[1]]())
    except Exception as e:  # hooks must never break a session
        if sys.argv[1].startswith("hook-"):
            sys.exit(0)
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
