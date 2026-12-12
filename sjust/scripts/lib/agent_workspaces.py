#!/usr/bin/env python3
"""Report on and safely clean up agent workspaces.

Agents put the clones and worktrees of each task in
~/sparkfabrik/agents-ws/<project>-<task>/ (SPARKDOCK_AGENT_WORKSPACES overrides
the directory). A workspace is removed only when no process, container, recent
agent transcript, config reference or keep marker uses it, and every git
repository inside is clean, stashless and fully pushed. macOS and Linux.
"""

import argparse
import datetime
import fcntl
import json
import os
import pathlib
import platform
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT_ENV = "SPARKDOCK_AGENT_WORKSPACES"
KEEP_MARKER = ".agent-workspace-keep"
# Spotlight skips a directory whose name ends with this, and everything below it.
NOINDEX = ".noindex"
DAY = 86400
TRANSCRIPT_WINDOW = DAY
# A transcript naming more workspaces than this is a survey of the tree, not work in it.
SURVEY_THRESHOLD = 20
NO_REPO_MIN_DAYS = 30
LOG_MIN_BYTES = 50 * 1024 * 1024
LOG_MIN_DAYS = 30
TOP = 15
SKIP_WALK = {".git", "node_modules", ".venv", "vendor", "target", ".cache", ".caches"}
CACHE_NAMES = {
    "node_modules",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".next",
    ".turbo",
}
# Terraform's module cache holds git checkouts that `terraform init` downloads again.
REPO_SCAN_SKIP = {".git", ".terraform"}
ALLOWED_UNTRACKED = re.compile(
    r"^\?\? (.*/)?(node_modules|__pycache__|\.venv|coverage\.xml)/?$"
)

DELETE, BUSY, RECENT, PROTECTED, UNSAFE = (
    "delete",
    "busy",
    "recent",
    "protected",
    "unsafe",
)
# Paths that reach the root through a symlink, besides those found in home.
EXTRA_ALIASES = []
# Docker key for a container that mounts the root or one of its ancestors.
ALL_WORKSPACES = "\0all"
VERDICT_ORDER = [DELETE, BUSY, RECENT, PROTECTED, UNSAFE]


class Refuse(Exception):
    """A safety precondition failed; nothing is removed."""


def home():
    return pathlib.Path.home()


def default_root():
    return pathlib.Path(os.environ.get(ROOT_ENV) or home() / "sparkfabrik/agents-ws")


def old_root():
    """Where agent workspaces lived before they moved to the default root."""
    return home() / ".local/spark/agent-workspaces"


def state_dir():
    return home() / ".local/state/agent-workspaces"


def reference_dirs():
    return [
        home() / ".config/systemd",
        pathlib.Path("/etc/systemd/system"),
        home() / "Library/LaunchAgents",
        home() / ".local/bin",
        home() / ".config/sjust",
        home() / ".config/ajust",
    ]


def transcript_dirs():
    return [
        home() / ".claude/projects",
        home() / ".codex/sessions",
        home() / ".local/share/opencode/storage",
    ]


def run(cmd, timeout=60):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def git(repo, *args):
    return run(["git", "-C", str(repo), *args])


def human(kb):
    size = float(kb)
    for unit in ("K", "M", "G", "T"):
        if size < 1024 or unit == "T":
            return f"{size:.0f}K" if unit == "K" else f"{size:.1f}{unit}"
        size /= 1024


def short(text, width=100):
    return text if len(text) <= width else text[: width - 1] + "…"


def du_kb(path):
    out = run(["du", "-sk", str(path)], timeout=600).stdout.split()
    return int(out[0]) if out else 0


def top_name(root, path):
    """Workspace name under root for an absolute path, or None."""
    try:
        rel = pathlib.PurePath(path).relative_to(root)
    except ValueError:
        return None
    return rel.parts[0] if rel.parts else None


# --- Output ---------------------------------------------------------------


def title(text):
    print(f"\033[1m{text}\033[0m" if sys.stdout.isatty() else text)


def status(label, value):
    print(f"  {label + ':':<13} {value}")


def table(headers, rows):
    if not rows:
        print("  (none)")
        return
    widths = [
        max(len(str(r[i])) for r in [headers, *rows]) for i in range(len(headers))
    ]
    for row in [headers, *rows]:
        print("  " + "  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip())


def interactive():
    return sys.stdin.isatty() and sys.stdout.isatty()


def confirm(question):
    answer = input(f"{question} Type 'yes' to continue: ")
    return answer.strip().lower() == "yes"


# --- In-use signals -------------------------------------------------------


def busy_paths(root):
    """Absolute paths under root that a process has as cwd or open file."""
    prefix = str(root) + "/"
    found = set()
    if pathlib.Path("/proc/self/fd").is_dir():
        for proc in pathlib.Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            links = [proc / "cwd"]
            try:
                links += list((proc / "fd").iterdir())
            except OSError:
                pass
            for link in links:
                try:
                    target = os.readlink(link)
                except OSError:
                    continue
                if target.startswith(prefix):
                    found.add(target.removesuffix(" (deleted)"))
        return found
    if not shutil.which("lsof"):
        raise Refuse("lsof is not installed, so open files cannot be checked")
    try:
        out = run(["lsof", "-n", "-P", "-w", "-F", "n"], timeout=300).stdout
    except subprocess.TimeoutExpired:
        raise Refuse("lsof did not answer within 300s") from None
    if not out.strip():
        raise Refuse("lsof returned no open files, so open files cannot be checked")
    for line in out.splitlines():
        if line.startswith("n" + prefix):
            found.add(line[1:].split(" (")[0])
    return found


def workspace_names(root):
    return sorted(p.name for p in root.iterdir() if p.is_dir() or p.is_symlink())


def path_pattern(root, names, aliases=()):
    """Regex capturing a workspace name after root or an alias, absolute or from home.

    It matches only existing names, longest first, followed by a path or text
    boundary, so names with spaces or Unicode are captured whole.
    """
    heads = []
    for base in [root, *map(pathlib.Path, aliases)]:
        heads.append(re.escape(str(base)))
        if base.is_relative_to(home()):
            tail = re.escape(str(base.relative_to(home())))
            heads += [r"~/" + tail, r"\$HOME/" + tail, r"\$\{HOME\}/" + tail]
    alts = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.compile(
        "(?:"
        + "|".join(heads)
        + r")/("
        + (alts or "(?!)")
        + r")"
        + r"(?![^/\s\"'`\\,;:.)\]}>|])"
    )


def mentioned_names(pattern, text):
    return set(pattern.findall(text))


def transcript_mentions(root, now, names, aliases=()):
    """Map workspace name -> agent transcripts from the last day that mention it."""
    pattern = path_pattern(root, names, aliases)
    mentions, scanned, surveys = {}, 0, 0
    for base in transcript_dirs():
        if not base.is_dir():
            continue
        for cur, _dirs, files in os.walk(base):
            for name in files:
                path = pathlib.Path(cur) / name
                try:
                    if (
                        now - path.stat().st_mtime > TRANSCRIPT_WINDOW
                        or path.suffix == ".db"
                    ):
                        continue
                    text = path.read_text(errors="ignore")
                except OSError:
                    continue
                scanned += 1
                names = mentioned_names(pattern, text)
                if len(names) > SURVEY_THRESHOLD:
                    surveys += 1
                    continue
                for item in names:
                    mentions.setdefault(item, set()).add(str(path))
    return mentions, scanned, surveys


def docker_users(root, aliases=()):
    """Map workspace name -> containers using it. Returns (map, count, error)."""
    if not shutil.which("docker"):
        return {}, 0, None
    try:
        ids = run(["docker", "ps", "-aq"], timeout=20)
    except subprocess.TimeoutExpired:
        return {}, 0, "docker did not answer within 20s"
    if ids.returncode:
        return {}, 0, (ids.stderr.strip().splitlines() or ["docker ps failed"])[-1]
    container_ids = ids.stdout.split()
    if not container_ids:
        return {}, 0, None
    inspect = run(["docker", "inspect", *container_ids], timeout=60)
    if inspect.returncode:
        return {}, 0, "docker inspect failed"
    users = {}
    for item in json.loads(inspect.stdout):
        running = "running" if item["State"].get("Running") else "stopped"
        label = f"{item.get('Name', '').lstrip('/')} ({running})"
        sources = [m.get("Source", "") for m in item.get("Mounts") or []]
        labels = (item.get("Config") or {}).get("Labels") or {}
        sources.append(labels.get("com.docker.compose.project.working_dir", ""))
        for source in sources:
            source = source.removeprefix("/host_mnt")
            if not source:
                continue
            for alias in aliases:
                if source == alias or source.startswith(alias + "/"):
                    source = str(root) + source[len(alias) :]
                    break
            if root.is_relative_to(source) or any(
                pathlib.Path(alias).is_relative_to(source) for alias in aliases
            ):
                users.setdefault(ALL_WORKSPACES, set()).add(label)
                continue
            name = top_name(root, source)
            if name:
                users.setdefault(name, set()).add(label)
    return users, len(container_ids), None


def home_symlinks(root):
    """(path, target) for symlinks in home, four levels deep, outside root."""
    links = []
    for cur, dirs, files in os.walk(home()):
        here = pathlib.Path(cur)
        depth = len(here.relative_to(home()).parts)
        for entry in dirs + files:
            path = here / entry
            if path.is_symlink():
                links.append((path, pathlib.Path(os.path.realpath(path))))
        dirs[:] = [
            d
            for d in dirs
            if depth < 4
            and d not in SKIP_WALK
            and d not in ("Library",)
            and here / d != root
        ]
    return links


def root_aliases(root, links):
    """Paths that reach root through a symlink to it or to one of its ancestors."""
    aliases = set(EXTRA_ALIASES)
    for path, target in links:
        if root == target or root.is_relative_to(target):
            aliases.add(str(path / root.relative_to(target)))
    aliases.discard(str(root))
    return sorted(aliases)


def references(root, names, aliases=(), links=()):
    """Map workspace name -> config files, crontab lines or symlinks that point into it."""
    pattern = path_pattern(root, names, aliases)
    refs = {}

    def scan_text(text, origin):
        for name in mentioned_names(pattern, text):
            refs.setdefault(name, set()).add(origin)

    for base in reference_dirs():
        if not base.is_dir():
            continue
        for cur, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_WALK]
            for name in files:
                path = pathlib.Path(cur) / name
                try:
                    if path.stat().st_size > 1024 * 1024:
                        continue
                    scan_text(path.read_text(errors="ignore"), str(path))
                except OSError:
                    continue
    if shutil.which("crontab"):
        scan_text(run(["crontab", "-l"]).stdout, "crontab")
    for path, target in links:
        name = top_name(root, target)
        if name:
            refs.setdefault(name, set()).add(f"symlink {path}")
    return refs


# --- Workspace analysis ---------------------------------------------------


def walk_dir(path):
    """Newest file mtime outside caches, whether a mount point is inside, unreadable dirs."""
    info = path.lstat()
    newest = info.st_mtime
    device = path.parent.lstat().st_dev
    if info.st_dev != device:
        return newest, True, []
    mount = False
    unreadable = []
    for cur, dirs, files in os.walk(
        path, onerror=lambda e: unreadable.append(e.filename)
    ):
        kept = []
        for d in dirs:
            try:
                info = os.lstat(os.path.join(cur, d))
            except OSError:
                continue
            if stat.S_ISDIR(info.st_mode) and info.st_dev != device:
                mount = True
            elif d not in SKIP_WALK:
                kept.append(d)
        dirs[:] = kept
        for name in files:
            try:
                newest = max(newest, os.lstat(os.path.join(cur, name)).st_mtime)
            except OSError:
                pass
    return newest, mount, unreadable


def is_bare_repo(path):
    return (
        (path / "HEAD").is_file()
        and (path / "objects").is_dir()
        and (path / "refs").is_dir()
    )


def find_repos(path):
    """Every git repository under path at any depth, bare ones and nested checkouts included.

    Returns (repos, unreadable directories). Only .git internals and Terraform's
    module cache are skipped: a dependency directory such as vendor/ can hold a
    checkout with its own commits.
    """
    repos, unreadable = [], []
    for cur, dirs, files in os.walk(
        path, onerror=lambda e: unreadable.append(e.filename)
    ):
        here = pathlib.Path(cur)
        marker = here / ".git"
        if ".git" in dirs or (
            ".git" in files and marker.read_text(errors="ignore").startswith("gitdir:")
        ):
            repos.append(here)
        elif is_bare_repo(here):
            repos.append(here)
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in REPO_SCAN_SKIP]
    return repos, unreadable


def repo_state(repo):
    """Git facts for one repository; 'problem' is set when it must not be removed."""
    state = {
        "path": str(repo),
        "branch": "?",
        "ahead": 0,
        "stashes": 0,
        "changes": 0,
        "problem": None,
        "main": None,
        "worktrees": [],
    }
    bare = git(repo, "rev-parse", "--is-bare-repository").stdout.strip() == "true"
    status_out = (
        None
        if bare
        else git(
            repo,
            "status",
            "--porcelain",
            "--untracked-files=normal",
            "--ignore-submodules=none",
        )
    )
    if status_out is not None and status_out.returncode:
        state["problem"] = "git cannot read it"
        return state
    state["branch"] = (
        git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "?"
    )
    state["changes"] = (
        0
        if status_out is None
        else sum(
            1
            for line in status_out.stdout.splitlines()
            if line and not ALLOWED_UNTRACKED.match(line)
        )
    )
    git_dir = git(
        repo, "rev-parse", "--path-format=absolute", "--git-dir"
    ).stdout.strip()
    common = git(
        repo, "rev-parse", "--path-format=absolute", "--git-common-dir"
    ).stdout.strip()
    # A linked worktree shares branches, tags and stashes with its main repo, so only
    # its HEAD is its own. A submodule has its own git dir and is checked in full.
    worktree = bool(git_dir and common) and git_dir != common
    scope = ["HEAD"] if worktree else ["HEAD", "--branches"]
    ahead = git(repo, "rev-list", "--count", *scope, "--not", "--remotes")
    count = ahead.stdout.strip()
    state["ahead"] = int(count) if ahead.returncode == 0 and count.isdigit() else -1
    state["stashes"] = (
        0 if worktree else len(git(repo, "stash", "list").stdout.splitlines())
    )
    if worktree:
        # A path recorded through a symlink to the root counts as the root.
        common_path = pathlib.Path(os.path.realpath(common))
        state["main"] = str(
            common_path
            if is_bare_repo(common_path) and common_path.name != ".git"
            else common_path.parent
        )
    else:
        listing = git(repo, "worktree", "list", "--porcelain").stdout
        state["worktrees"] = [
            os.path.realpath(line[9:])
            for line in listing.splitlines()
            if line.startswith("worktree ")
            and os.path.realpath(line[9:]) != os.path.realpath(repo)
        ]
    problems = []
    if state["changes"]:
        problems.append(f"{state['changes']} local changes")
    if state["ahead"] < 0:
        problems.append("cannot compare with remotes")
    elif state["ahead"]:
        problems.append(f"{state['ahead']} commits on no remote")
    if state["stashes"]:
        problems.append(f"{state['stashes']} stashes")
    state["problem"] = ", ".join(problems) or None
    return state


def analyze(root, name, signals, quiet_days, now):
    path = root / name
    entry = {
        "name": name,
        "path": str(path),
        "kb": 0,
        "age_days": 0.0,
        "verdict": DELETE,
        "reason": "",
        "repos": [],
    }
    if path.is_symlink():
        entry.update(verdict=PROTECTED, reason="is a symlink")
        return entry
    entry["kb"] = du_kb(path)
    newest, mount, unreadable = walk_dir(path)
    entry["age_days"] = (now - newest) / DAY
    if mount:
        entry.update(verdict=PROTECTED, reason="contains a mount point")
        return entry
    if unreadable:
        entry.update(verdict=PROTECTED, reason=f"cannot read {unreadable[0]}")
        return entry
    users = sorted(p for p in signals["busy"] if top_name(root, p) == name)
    if users:
        more = f" (+{len(users) - 1})" if len(users) > 1 else ""
        entry.update(verdict=BUSY, reason=f"process uses {users[0]}{more}")
        return entry
    docker = signals["docker"]
    containers = sorted(docker.get(name, set()) | docker.get(ALL_WORKSPACES, set()))
    if containers:
        running = sum(1 for c in containers if c.endswith("(running)"))
        names = ", ".join(c.split(" ")[0] for c in containers[:2])
        more = ", …" if len(containers) > 2 else ""
        entry.update(
            verdict=BUSY,
            reason=f"{len(containers)} containers ({running} running): {names}{more}",
        )
        return entry
    if name in signals["transcripts"]:
        count = len(signals["transcripts"][name])
        entry.update(
            verdict=BUSY, reason=f"named in {count} agent transcripts from the last day"
        )
        return entry
    if (path / KEEP_MARKER).exists():
        entry.update(verdict=PROTECTED, reason=f"{KEEP_MARKER} marker")
        return entry
    if name in signals["refs"]:
        entry.update(
            verdict=PROTECTED,
            reason="referenced by " + sorted(signals["refs"][name])[0],
        )
        return entry
    if entry["age_days"] < quiet_days:
        entry.update(verdict=RECENT, reason=f"changed {entry['age_days']:.1f} days ago")
        return entry
    repos, unreadable = find_repos(path)
    if unreadable:
        entry.update(verdict=PROTECTED, reason=f"cannot read {unreadable[0]}")
        return entry
    entry["repos"] = [repo_state(repo) for repo in repos]
    bad = [r for r in entry["repos"] if r["problem"]]
    if bad:
        first = pathlib.Path(bad[0]["path"]).relative_to(root)
        more = f" (+{len(bad) - 1} repos)" if len(bad) > 1 else ""
        entry.update(verdict=UNSAFE, reason=f"{first}: {bad[0]['problem']}{more}")
        return entry
    if not entry["repos"] and entry["age_days"] < NO_REPO_MIN_DAYS:
        entry.update(
            verdict=PROTECTED,
            reason=f"no git repo and younger than {NO_REPO_MIN_DAYS} days",
        )
    return entry


def resolve_dependencies(root, entries):
    """Keep main repos whose worktrees are kept, and order worktrees before their main repo."""
    changed = True
    while changed:
        changed = False
        deleting = {e["name"] for e in entries if e["verdict"] == DELETE}
        for entry in entries:
            if entry["verdict"] != DELETE:
                continue
            for repo in entry["repos"]:
                kept = [
                    w
                    for w in repo["worktrees"]
                    if os.path.exists(w) and top_name(root, w) not in deleting
                ]
                if kept:
                    entry.update(
                        verdict=PROTECTED,
                        reason=f"main repo of kept worktree {kept[0]}",
                    )
                    changed = True
                    break
    plan = [e for e in entries if e["verdict"] == DELETE]
    plan.sort(key=lambda e: any(r["worktrees"] for r in e["repos"]))
    return plan


def find_caches(entries, quiet_days):
    caches = []
    for entry in entries:
        eligible = entry["verdict"] == UNSAFE or entry["reason"].startswith(
            ("no git repo", "main repo of")
        )
        if not eligible or entry["age_days"] < quiet_days:
            continue
        for cur, dirs, _files in os.walk(entry["path"]):
            hits = [d for d in dirs if d in CACHE_NAMES]
            dirs[:] = [d for d in dirs if d not in CACHE_NAMES and d != ".git"]
            for d in hits:
                if git(cur, "check-ignore", "-q", d).returncode == 0:
                    path = pathlib.Path(cur) / d
                    caches.append(
                        {"path": str(path), "kb": du_kb(path), "owner": entry["name"]}
                    )
    return [c for c in caches if c["kb"] > 1024]


def cache_still_eligible(entry, quiet_days):
    """Re-check before removing caches: the owner must not have become busy or protected."""
    if entry["age_days"] < quiet_days:
        return False
    return entry["verdict"] in (UNSAFE, DELETE) or entry["reason"].startswith(
        "no git repo"
    )


def find_logs(root, now):
    logs = []
    for path in root.iterdir():
        if path.is_file() and not path.is_symlink() and path.suffix == ".log":
            info = path.stat()
            if (
                info.st_size >= LOG_MIN_BYTES
                and now - info.st_mtime >= LOG_MIN_DAYS * DAY
            ):
                logs.append(
                    {
                        "path": str(path),
                        "kb": info.st_size // 1024,
                        "age_days": (now - info.st_mtime) / DAY,
                        "id": (
                            info.st_dev,
                            info.st_ino,
                            info.st_size,
                            info.st_mtime_ns,
                        ),
                    }
                )
    return logs


def docker_signal(root, strict, aliases=()):
    users, containers, error = docker_users(root, aliases)
    if error and strict:
        raise Refuse(
            f"Docker is installed but unreachable ({error}). Start it, or pass --skip-docker-check."
        )
    return users, containers, error


def gather_signals(root, now, strict):
    names = workspace_names(root)
    links = home_symlinks(root)
    aliases = root_aliases(root, links)
    signals = {"busy": busy_paths(root), "aliases": aliases}
    signals["transcripts"], scanned, surveys = transcript_mentions(
        root, now, names, aliases
    )
    signals["docker"], containers, error = docker_signal(root, strict, aliases)
    signals["refs"] = references(root, names, aliases, links)
    docker_note = error or (
        f"{containers} containers inspected"
        if shutil.which("docker")
        else "not installed"
    )
    signals["checks"] = [
        ("processes", f"{len(signals['busy'])} open paths inside the directory"),
        (
            "transcripts",
            f"{scanned} from the last day scanned, {surveys} surveys ignored",
        ),
        ("docker", docker_note),
        (
            "references",
            f"{len(signals['refs'])} workspaces referenced from config or symlinks",
        ),
        ("aliases", ", ".join(aliases) or "none"),
    ]
    return signals


def scan(root, quiet_days, strict):
    now = time.time()
    signals = gather_signals(root, now, strict)
    names = workspace_names(root)
    with ThreadPoolExecutor(8) as pool:
        entries = list(
            pool.map(lambda n: analyze(root, n, signals, quiet_days, now), names)
        )
    plan = resolve_dependencies(root, entries)
    return entries, plan, signals, now


# --- Reporting ------------------------------------------------------------


def header(root):
    title(f"agent workspaces · {socket.gethostname()} · {platform.system()} · {root}")


def verdict_table(entries):
    rows = []
    for verdict in VERDICT_ORDER:
        group = [e for e in entries if e["verdict"] == verdict]
        if group:
            rows.append([verdict, str(len(group)), human(sum(e["kb"] for e in group))])
    table(["verdict", "workspaces", "size"], rows)


def entry_rows(entries):
    return [
        [
            e["name"],
            human(e["kb"]),
            f"{e['age_days']:.0f}d",
            e["verdict"],
            short(e["reason"]),
        ]
        for e in entries
    ]


def log_warning(logs):
    if logs:
        print(
            f"\nWARNING: {len(logs)} top-level logs over {LOG_MIN_BYTES // 1048576}M and older "
            f"than {LOG_MIN_DAYS} days use {human(sum(x['kb'] for x in logs))}. "
            "--include-logs removes them."
        )


def cmd_size(args):
    root = args.root
    header(root)
    entries, _plan, _signals, now = scan(root, args.quiet_days, strict=False)
    status("Total", human(du_kb(root)))
    print()
    verdict_table(entries)
    print()
    title(f"{TOP} largest workspaces")
    largest = sorted(entries, key=lambda e: -e["kb"])[:TOP]
    table(["workspace", "size", "age", "verdict", "reason"], entry_rows(largest))
    log_warning(find_logs(root, now))


def cmd_status(args):
    root = args.root
    header(root)
    entries, _plan, signals, _now = scan(root, args.quiet_days, strict=False)
    for label, value in signals["checks"]:
        status(label, value)
    print()
    wanted = {
        "safe": {DELETE},
        "busy": {BUSY, RECENT},
        "protected": {PROTECTED},
        "unsafe": {UNSAFE},
    }.get(args.only, set(VERDICT_ORDER))
    shown = sorted(
        (e for e in entries if e["verdict"] in wanted),
        key=lambda e: (VERDICT_ORDER.index(e["verdict"]), -e["kb"]),
    )
    table(["workspace", "size", "age", "verdict", "reason"], entry_rows(shown))
    print()
    verdict_table(entries)


def print_plan(root, entries, plan, caches, logs, signals, include_logs):
    header(root)
    for label, value in signals["checks"]:
        status(label, value)
    print()
    verdict_table(entries)
    print()
    title(
        f"Will delete {len(plan)} workspaces ({human(sum(e['kb'] for e in plan))}), largest {TOP}"
    )
    table(
        ["workspace", "size", "age", "repos"],
        [
            [e["name"], human(e["kb"]), f"{e['age_days']:.0f}d", str(len(e["repos"]))]
            for e in sorted(plan, key=lambda e: -e["kb"])[:TOP]
        ],
    )
    if caches:
        print()
        title(
            f"Will delete {len(caches)} caches ({human(sum(c['kb'] for c in caches))}), largest {TOP}"
        )
        table(
            ["cache", "size"],
            [
                [str(pathlib.Path(c["path"]).relative_to(root)), human(c["kb"])]
                for c in sorted(caches, key=lambda c: -c["kb"])[:TOP]
            ],
        )
    if include_logs and logs:
        print()
        title(f"Will delete {len(logs)} logs ({human(sum(x['kb'] for x in logs))})")
        table(
            ["log", "size", "age"],
            [
                [pathlib.Path(x["path"]).name, human(x["kb"]), f"{x['age_days']:.0f}d"]
                for x in logs
            ],
        )
    for verdict in (BUSY, RECENT, PROTECTED):
        group = [e for e in entries if e["verdict"] == verdict]
        if group:
            print()
            title(
                f"Kept: {verdict} ({len(group)}, {human(sum(e['kb'] for e in group))})"
            )
            table(
                ["workspace", "size", "reason"],
                [
                    [e["name"], human(e["kb"]), short(e["reason"])]
                    for e in sorted(group, key=lambda e: -e["kb"])
                ],
            )
    unsafe = [e for e in entries if e["verdict"] == UNSAFE]
    if unsafe:
        print()
        title(
            f"Kept: unpushed or modified work ({len(unsafe)}, "
            f"{human(sum(e['kb'] for e in unsafe))}), decide by hand"
        )
        rows = []
        for e in sorted(unsafe, key=lambda e: -e["kb"]):
            for r in (r for r in e["repos"] if r["problem"]):
                rel = str(pathlib.Path(r["path"]).relative_to(root))
                rows.append([rel, human(e["kb"]), r["branch"], r["problem"]])
        table(["repo", "workspace size", "branch", "problem"], rows)
    if not include_logs:
        log_warning(logs)
    total = (
        sum(e["kb"] for e in plan)
        + sum(c["kb"] for c in caches)
        + (sum(x["kb"] for x in logs) if include_logs else 0)
    )
    print()
    status("Reclaims", human(total))


# --- Cleanup --------------------------------------------------------------


def remove_tree(path):
    def make_writable(func, target, _exc):
        os.chmod(os.path.dirname(target), stat.S_IRWXU)
        if os.path.lexists(target) and not os.path.islink(target):
            os.chmod(target, stat.S_IRWXU)
        func(target)

    handler = (
        {"onexc": make_writable}
        if sys.version_info >= (3, 12)
        else {"onerror": make_writable}
    )
    shutil.rmtree(path, **handler)


def guard(root, path):
    """Final structural check on one path right before removal."""
    real = pathlib.Path(os.path.realpath(path))
    if (
        pathlib.Path(path).is_symlink()
        or real != pathlib.Path(path)
        or not real.is_relative_to(root)
        or real == root
    ):
        raise Refuse(f"{path} resolves outside {root}")


def hold_lock():
    """Keep cleanup and noindex from running at the same time."""
    state_dir().mkdir(parents=True, exist_ok=True)
    lock = open(state_dir() / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise Refuse("another agent workspace cleanup or move is running") from None
    return lock


def cmd_cleanup(args):
    root = args.root
    lock = hold_lock()  # noqa: F841 (held until the command returns)
    entries, plan, signals, now = scan(
        root, args.quiet_days, strict=not args.skip_docker_check
    )
    caches = find_caches(entries, args.quiet_days) if args.include_caches else []
    logs = find_logs(root, now)
    print_plan(root, entries, plan, caches, logs, signals, args.include_logs)
    if not plan and not caches and not (args.include_logs and logs):
        print("\nNothing to delete.")
        return
    if args.dry_run:
        print("\nDry run: nothing deleted.")
        return
    if not interactive():
        raise Refuse(
            "cleanup needs an interactive terminal to confirm; use --dry-run to report"
        )
    print()
    what = f"{len(plan)} workspaces, {len(caches)} caches"
    if args.include_logs:
        what += f", {len(logs)} logs"
    if not confirm(f"Delete {what} as listed above."):
        print("Nothing deleted.")
        return

    log_path = state_dir() / f"cleanup-{datetime.datetime.now():%Y%m%d-%H%M%S}.log"
    print(f"\nRe-checking every path before removal. Log: {log_path}")
    strict = not args.skip_docker_check
    fresh = gather_signals(root, time.time(), strict)

    def refresh():
        """Re-read processes and containers right before each removal."""
        fresh["busy"] = busy_paths(root)
        fresh["docker"] = docker_signal(root, strict, fresh["aliases"])[0]

    removed_kb, mains, owners = 0, set(), {}
    with open(log_path, "w") as log:

        def record(action, path, detail=""):
            line = f"{action:6} {path} {detail}".rstrip()
            print(line)
            log.write(line + "\n")
            log.flush()

        for planned in plan:
            guard(root, planned["path"])
            refresh()
            again = analyze(root, planned["name"], fresh, args.quiet_days, time.time())
            if again["verdict"] != DELETE:
                record(
                    "SKIP",
                    planned["name"],
                    f"now {again['verdict']}: {again['reason']}",
                )
                continue
            if any(
                os.path.exists(w) and top_name(root, w) != planned["name"]
                for r in again["repos"]
                for w in r["worktrees"]
            ):
                record(
                    "SKIP", planned["name"], "main repo of a worktree that still exists"
                )
                continue
            mains.update(r["main"] for r in again["repos"] if r["main"])
            try:
                remove_tree(planned["path"])
            except OSError as exc:
                record("ERROR", planned["name"], f"partly removed: {exc}")
                continue
            removed_kb += planned["kb"]
            record("DEL", planned["name"], human(planned["kb"]))
        for cache in caches:
            guard(root, cache["path"])
            owner = cache["owner"]
            if owner not in owners:
                refresh()
                again = analyze(root, owner, fresh, args.quiet_days, time.time())
                owners[owner] = (
                    again if cache_still_eligible(again, args.quiet_days) else None
                )
            if owners[owner] is None:
                record("SKIP", cache["path"], "workspace now in use or protected")
                continue
            cache_path = pathlib.Path(cache["path"])
            if git(cache_path.parent, "check-ignore", "-q", cache_path.name).returncode:
                record("SKIP", cache["path"], "no longer gitignored")
                continue
            try:
                remove_tree(cache["path"])
            except OSError as exc:
                record("ERROR", cache["path"], f"partly removed: {exc}")
                continue
            removed_kb += cache["kb"]
            record("DEL", cache["path"], human(cache["kb"]))
        for item in logs if args.include_logs else []:
            guard(root, item["path"])
            fresh["busy"] = busy_paths(root)
            try:
                info = os.lstat(item["path"])
            except OSError:
                record("SKIP", item["path"], "no longer exists")
                continue
            if (
                (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != item["id"]
                or not stat.S_ISREG(info.st_mode)
                or info.st_size < LOG_MIN_BYTES
                or time.time() - info.st_mtime < LOG_MIN_DAYS * DAY
                or item["path"] in fresh["busy"]
            ):
                record("SKIP", item["path"], "changed, replaced or open since the plan")
                continue
            os.unlink(item["path"])
            removed_kb += item["kb"]
            record("DEL", item["path"], human(item["kb"]))
        # Prune only main repos inside the root: elsewhere a worktree on a disk that is
        # not mounted would lose its admin data.
        for main in sorted(m for m in mains if os.path.isdir(m) and top_name(root, m)):
            git(main, "worktree", "prune")
            record("PRUNE", main)
    print()
    status("Reclaimed", human(removed_kb))
    status("Now", human(du_kb(root)))


def cmd_keep(args):
    root = args.root
    name = args.name.strip("/")
    path = root / name
    if (
        not name
        or "/" in name
        or name in (".", "..")
        or path.is_symlink()
        or not path.is_dir()
    ):
        raise Refuse(f"{args.name} is not a workspace directly inside {root}")
    (path / KEEP_MARKER).touch()
    print(f"Cleanup will keep {path}. Remove {path / KEEP_MARKER} to release it.")


def legacy_notice():
    """Tell the user about workspaces left in the previous location."""
    old = old_root()
    if old.is_symlink() or not old.is_dir():
        return
    count = len(list(old.iterdir()))
    if not count:
        print(f"Warning: {old} is empty and can be removed.\n")
        return
    runner = "sjust" if platform.system() == "Darwin" else "ajust"
    print(
        f"Warning: {old}, the previous location, still holds {count} entries.\n"
        f"Move them with '{runner} sf-harness-agent-workspaces migrate', or delete "
        "the directory if nothing in it is useful.\n"
    )


def rewrite_git_links(top, old, new):
    """Point worktree links under top from the old root to the new one."""
    old_prefix, new_prefix = str(old) + "/", str(new) + "/"
    fixed = 0
    for cur, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in ("objects", "node_modules")]
        here = pathlib.Path(cur)
        for name in files:
            path = here / name
            is_link = name == ".git" or (
                name == "gitdir" and here.parent.name == "worktrees"
            )
            if not is_link or path.is_symlink():
                continue
            try:
                text = path.read_text()
            except (OSError, UnicodeDecodeError):
                continue
            if old_prefix in text:
                path.write_text(text.replace(old_prefix, new_prefix))
                fixed += 1
    return fixed


def cmd_migrate(args):
    old, new = old_root(), args.root
    if old.is_symlink() or not old.is_dir():
        print(f"Nothing to migrate: {old} does not exist.")
        return
    lock = hold_lock()  # noqa: F841 (held until the command returns)
    old = pathlib.Path(os.path.realpath(old))
    link = pathlib.Path(os.path.abspath(new))
    if link.is_symlink() and not is_noindex_link(link):
        raise Refuse(f"{new} is a symlink")
    new = pathlib.Path(os.path.realpath(new))
    if new == old or new.is_relative_to(old) or old.is_relative_to(new):
        raise Refuse(f"{new} and {old} overlap")
    strict = not args.skip_docker_check

    def signals():
        return busy_paths(old), docker_signal(old, strict)[0]

    def blocker(name, busy, docker):
        target = new / name
        if os.path.lexists(target):
            return f"{target} already exists"
        users = sorted(p for p in busy if top_name(old, p) == name)
        if users:
            return f"process uses {users[0]}"
        containers = docker.get(name, set()) | docker.get(ALL_WORKSPACES, set())
        if containers:
            return f"used by containers: {', '.join(sorted(containers)[:2])}"
        return None

    names = sorted(p.name for p in old.iterdir())
    title(f"Move agent workspaces from {old} to {new}")
    plan, now_busy, now_docker = [], *signals()
    for name in names:
        reason = blocker(name, now_busy, now_docker)
        if reason:
            print(f"SKIP   {name} ({reason})")
            continue
        if args.dry_run:
            print(f"MOVE   {name}")
        plan.append(name)
    if not plan:
        print("\nNothing to move.")
        return
    if args.dry_run:
        print("\nDry run: nothing moved.")
        return
    new.mkdir(parents=True, exist_ok=True)
    moved = []
    for name in plan:
        reason = blocker(name, *signals())
        if reason:
            print(f"SKIP   {name} ({reason})")
            continue
        shutil.move(str(old / name), str(new / name))
        moved.append(new / name)
        print(f"MOVE   {name}")
    fixed = sum(rewrite_git_links(path, old, new) for path in moved if path.is_dir())
    for path in moved:
        if path.is_dir() and not path.is_symlink():
            for repo in find_repos(path)[0]:
                git(repo, "worktree", "repair")
    print()
    status("Moved", f"{len(moved)} entries, {fixed} worktree links updated")
    try:
        old.rmdir()
        status("Removed", str(old))
    except OSError:
        left = len(list(old.iterdir()))
        status(
            "Kept", f"{old}: {left} entries left, run migrate again once they are idle"
        )


def noindex_dir(link):
    """Where the root's data lives so that Spotlight skips it."""
    return link.with_name(link.name + NOINDEX)


def is_noindex_link(link):
    """True when link is a symlink to its own .noindex sibling."""
    target = pathlib.Path(os.path.realpath(link))
    return link.is_symlink() and target == pathlib.Path(
        os.path.realpath(noindex_dir(link))
    )


def cmd_noindex(args):
    """Keep the root's data in <root>.noindex and the root as a symlink to it."""
    if platform.system() != "Darwin":
        print("Nothing to do: Spotlight runs only on macOS.")
        return
    given = pathlib.Path(os.path.abspath(args.root))
    # lsof reports real paths, so resolve symlinks in the parent directories.
    link = pathlib.Path(os.path.realpath(given.parent)) / given.name
    data = noindex_dir(link)
    if link.name.endswith(NOINDEX):
        print(f"Nothing to do: Spotlight already skips {link}.")
        return
    if is_noindex_link(link):
        if data.is_dir():
            print(f"Nothing to do: {link} already points to {data}.")
            return
        data.mkdir(parents=True)
        print(f"Created {data}, where {link} points.")
        return
    if link.is_symlink():
        raise Refuse(f"{link} is a symlink to {os.path.realpath(link)}, not to {data}")
    if not os.path.lexists(link):
        data.mkdir(parents=True, exist_ok=True)
        link.symlink_to(data.name)
        print(f"Created the symlink {link} to {data}.")
        return
    if os.path.lexists(data):
        raise Refuse(f"{link} and {data} both exist: merge them by hand")
    if not link.is_dir():
        raise Refuse(f"{link} is not a directory")
    retry = "close them and run 'sf-harness-agent-workspaces noindex' again"
    with hold_lock():
        busy = sorted(busy_paths(link))
        if busy:
            raise Refuse(
                f"{len(busy)} open files are inside {link}, such as {busy[0]}: {retry}"
            )
        aliases = root_aliases(link, home_symlinks(link))
        users, _count, error = docker_users(link, aliases)
        # Docker that is not running has no running containers; any other
        # error leaves the running ones unknown.
        if error and "Cannot connect to the Docker daemon" not in error:
            raise Refuse(f"{error}: run 'sf-harness-agent-workspaces noindex' later")
        running = sorted(
            label
            for labels in users.values()
            for label in labels
            if label.endswith("(running)")
        )
        if running:
            raise Refuse(
                f"running containers use {link}, such as {running[0]}: {retry}"
            )
        os.rename(link, data)
        try:
            link.symlink_to(data.name)
        except FileExistsError:
            # Something recreated the root between the two steps.
            if link.is_dir() and not any(link.iterdir()):
                link.rmdir()
                link.symlink_to(data.name)
            else:
                raise Refuse(
                    f"{link} was recreated during the move: move its content into "
                    f"{data}, remove it and run 'sf-harness-agent-workspaces noindex' again"
                ) from None
    print(f"Moved {link} to {data} and left a symlink in its place.")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="sf-harness-agent-workspaces",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--root", type=pathlib.Path, default=None, help=argparse.SUPPRESS
    )
    sub = parser.add_subparsers(dest="command", required=True)
    commands = (
        ("size", "total, size per verdict and the largest workspaces"),
        ("status", "every workspace with its verdict and reason"),
        ("cleanup", "delete idle, fully pushed workspaces after confirmation"),
        ("keep", "mark a workspace so cleanup never removes it"),
        ("migrate", "move workspaces from ~/.local/spark/agent-workspaces here"),
        ("noindex", "keep the workspaces where Spotlight does not index them (macOS)"),
    )
    for name, helptext in commands:
        cmd = sub.add_parser(name, help=helptext)
        if name == "keep":
            cmd.add_argument("name", help="workspace directory name")
            continue
        if name == "noindex":
            continue
        if name == "migrate":
            cmd.add_argument(
                "--dry-run", action="store_true", help="print the plan, move nothing"
            )
            cmd.add_argument(
                "--skip-docker-check",
                action="store_true",
                help="proceed when Docker is installed but unreachable",
            )
            continue
        cmd.add_argument(
            "--quiet-days",
            type=float,
            default=3,
            help="keep workspaces changed this recently (default 3)",
        )
        if name == "status":
            cmd.add_argument("--only", choices=["safe", "busy", "protected", "unsafe"])
        if name == "cleanup":
            cmd.add_argument(
                "--dry-run", action="store_true", help="print the plan, delete nothing"
            )
            cmd.add_argument(
                "--include-caches",
                action="store_true",
                help="also delete gitignored caches in kept workspaces",
            )
            cmd.add_argument(
                "--include-logs",
                action="store_true",
                help="also delete large old top-level logs",
            )
            cmd.add_argument(
                "--skip-docker-check",
                action="store_true",
                help="proceed when Docker is installed but unreachable",
            )
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        parser.print_help()
        return
    args = parser.parse_args(argv)
    if args.command == "noindex" and not args.root and os.environ.get(ROOT_ENV):
        print(f"Nothing to do: {ROOT_ENV} sets the directory, so it is left as it is.")
        return
    root = args.root or default_root()
    if args.command == "noindex":
        args.root = root
        cmd_noindex(args)
        return
    if args.command == "migrate":
        args.root = root
        cmd_migrate(args)
        return
    legacy_notice()
    if pathlib.Path(os.path.abspath(root)).is_symlink():
        EXTRA_ALIASES.append(os.path.abspath(root))
    if not root.is_dir():
        print(f"No agent workspaces yet: {root} does not exist.")
        return
    args.root = pathlib.Path(os.path.realpath(root))
    {"size": cmd_size, "status": cmd_status, "cleanup": cmd_cleanup, "keep": cmd_keep}[
        args.command
    ](args)


if __name__ == "__main__":
    try:
        main()
    except Refuse as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        sys.exit(2)
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled. Nothing more was deleted.", file=sys.stderr)
        sys.exit(130)
