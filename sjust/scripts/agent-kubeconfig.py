#!/usr/bin/env python3
"""Point Codex shells at an agent-only kubeconfig.

Adds `shell_environment_policy.set.KUBECONFIG` to the Codex config, so commands
such as `gcloud container clusters get-credentials` write to
`~/.local/state/agents/kube/config` instead of the user's `~/.kube/config`.
Claude Code gets the same value from the organization managed settings.
"""

import copy
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

MARKER = "# managed by sparkdock agent-kubeconfig"
EXIT_CONFLICT = 3
EXIT_UNSUPPORTED = 4
HEADER = "[shell_environment_policy.set]"
HEADER_RE = re.compile(r"^\s*\[\s*shell_environment_policy\s*\.\s*set\s*\]\s*(#.*)?$")
INLINE_RE = re.compile(r"^\s*shell_environment_policy\s*(=|\.\s*set\s*=)")


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def config_path():
    """The Codex config; a symlink (for example into dotfiles) is followed."""
    return (codex_home() / "config.toml").resolve()


def kube_dir():
    # Fixed under HOME, ignoring XDG_STATE_HOME: provisioning runs without the
    # user's environment, and Claude Code's managed hook uses the same path.
    return Path.home() / ".local" / "state" / "agents" / "kube"


def read(path):
    """The file text with its own line endings, and the line ending to reuse."""
    if not path.exists():
        return "", "\n"
    with open(path, newline="") as stream:
        text = stream.read()
    return text, "\r\n" if "\r\n" in text else "\n"


def ours(line):
    return MARKER in line and not HEADER_RE.match(line)


def kubeconfig():
    return str(kube_dir() / "config")


def codex_match(pattern, name):
    """Codex wildcard rules: case-insensitive, only * and ? are special."""
    regex = "".join(
        ".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern
    )
    return re.fullmatch(regex, name, re.IGNORECASE) is not None


def parse(text):
    return tomllib.loads(text)


def current(data):
    policy = data.get("shell_environment_policy")
    values = policy.get("set") if isinstance(policy, dict) else None
    return values.get("KUBECONFIG") if isinstance(values, dict) else None


def drops_kubeconfig(policy):
    """Why this policy loses our KUBECONFIG, or None."""
    if not isinstance(policy, dict):
        return None
    values = policy.get("set")
    value = values.get("KUBECONFIG") if isinstance(values, dict) else None
    if value is not None and value != kubeconfig():
        return f"sets KUBECONFIG to {json.dumps(value)}"
    # Codex applies set after exclusions; only an include allowlist drops it.
    include = policy.get("include_only")
    filters = policy.get("filters")
    if isinstance(filters, dict):
        include = [k for k, v in filters.items() if v == "include"] or None
    if (
        isinstance(include, list)
        and include
        and not any(codex_match(str(p), "KUBECONFIG") for p in include)
    ):
        return "has an include allowlist that drops KUBECONFIG"
    return None


def profiles(data):
    """Named Codex profiles: [profiles.<name>] tables and <name>.config.toml files."""
    for name, profile in (data.get("profiles") or {}).items():
        if isinstance(profile, dict):
            yield f"profile {name}", profile.get("shell_environment_policy")
    for path in sorted(codex_home().glob("*.config.toml")):
        yield str(path), parse(read(path)[0]).get("shell_environment_policy")


def conflict(text, data):
    """Why the key cannot be added safely, or None."""
    reason = drops_kubeconfig(data.get("shell_environment_policy"))
    if reason:
        return "already " + reason if reason.startswith("sets") else reason
    for label, policy in profiles(data):
        reason = drops_kubeconfig(policy)
        if reason:
            return f"has {label}, which {reason}"
    lines = text.splitlines()
    policy = data.get("shell_environment_policy")
    has_set = isinstance(policy, dict) and "set" in policy
    if any(INLINE_RE.match(line) for line in lines) or (
        has_set and not any(HEADER_RE.match(line) for line in lines)
    ):
        return "writes shell_environment_policy or its set table inline"
    return None


def without_key(data):
    """data without KUBECONFIG or empty policy tables, to compare a change."""
    data = copy.deepcopy(data)
    policy = data.get("shell_environment_policy")
    if isinstance(policy, dict):
        values = policy.get("set")
        if isinstance(values, dict):
            values.pop("KUBECONFIG", None)
            if not values:
                del policy["set"]
        if not policy:
            del data["shell_environment_policy"]
    return data


def write(path, text):
    """Replace path atomically, keeping its mode; return the backup path."""
    mode, backup = 0o600, None
    if path.exists():
        mode = path.stat().st_mode & 0o777
        backup = path.with_name(path.name + ".bak.agent-kubeconfig")
        backup.unlink(missing_ok=True)
        fd = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
        with os.fdopen(fd, "wb") as stream:
            stream.write(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config.toml.")
    try:
        with os.fdopen(fd, "w", newline="") as stream:
            stream.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
    return backup


def check_paths(directory):
    """Raise ValueError when the agent kubeconfig path is unsafe to use."""
    if ":" in str(directory):
        raise ValueError(f"{directory} contains ':', which KUBECONFIG reads as a list")
    personal = Path.home() / ".kube"
    if directory.exists() and personal.exists():
        if directory.resolve() == personal.resolve() or os.path.samefile(
            directory, personal
        ):
            raise ValueError(f"{directory} is the same directory as {personal}")
    if directory.is_symlink() or (
        directory.exists() and directory.stat().st_uid != os.getuid()
    ):
        raise ValueError(f"{directory} must be a directory owned by you, not a symlink")
    config = directory / "config"
    if os.path.realpath(config) == os.path.realpath(personal / "config"):
        raise ValueError(f"{personal / 'config'} points to {config}")
    if os.path.lexists(config):
        info = os.lstat(config)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
        ):
            raise ValueError(
                f"{config} must be a regular file owned by you, not a link to another file"
            )


def ensure_dir():
    directory = kube_dir()
    check_paths(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    check_paths(directory)
    os.chmod(directory, 0o700)


def enable():
    ensure_dir()
    path = config_path()
    text, eol = read(path)
    data = parse(text)
    if current(data) == kubeconfig() and not conflict(text, data):
        print(f"Agent kubeconfig already enabled in {path}")
        return 0
    # A line we wrote earlier with another path is ours to replace.
    lines = [x for x in text.splitlines() if not ours(x)]
    base = eol.join(lines) + eol if lines else ""
    reason = conflict(base, parse(base))
    if reason:
        print(
            f"{path} {reason}. Remove that setting, or set KUBECONFIG to {kubeconfig()} by hand."
        )
        return EXIT_CONFLICT
    line = f"KUBECONFIG = {json.dumps(kubeconfig(), ensure_ascii=False)} {MARKER}"
    header = next((i for i, x in enumerate(lines) if HEADER_RE.match(x)), None)
    if header is None:
        lines += ([""] if base.strip() else []) + [f"{HEADER} {MARKER}", line]
    else:
        lines.insert(header + 1, line)
    new = eol.join(lines) + eol
    if (
        without_key(parse(new)) != without_key(data)
        or current(parse(new)) != kubeconfig()
    ):
        raise ValueError("the edited config does not match the expected change")
    backup = write(path, new)
    print(f"KUBECONFIG added to {path}" + (f" (backup: {backup})" if backup else ""))
    print(f"Codex shells use {kubeconfig()}. Restart Codex sessions to pick it up.")
    return 0


def disable():
    path = config_path()
    text, eol = read(path)
    if not any(ours(x) for x in text.splitlines()):
        print(f"Agent kubeconfig not configured by sparkdock in {path}.")
        return 0
    data = parse(text)
    lines = [x for x in text.splitlines() if not ours(x)]
    for i, line in enumerate(lines):
        # Drop our header only when no key follows it before the next table.
        nxt = next(
            (x for x in lines[i + 1 :] if x.strip() and not x.lstrip().startswith("#")),
            "",
        )
        if (
            MARKER in line
            and HEADER_RE.match(line)
            and (not nxt or nxt.lstrip().startswith("["))
        ):
            del lines[i]
            break
        if MARKER in line and HEADER_RE.match(line):
            # The user added keys to our table: keep it, without our marker.
            lines[i] = line.replace(MARKER, "").rstrip()
            break
    while lines and not lines[-1].strip():
        lines.pop()
    new = eol.join(lines) + eol if lines else ""
    if without_key(parse(new)) != without_key(data) or current(parse(new)) is not None:
        raise ValueError("the edited config does not match the expected change")
    backup = write(path, new)
    print(f"KUBECONFIG removed from {path} (backup: {backup})")
    return 0


def info():
    path = config_path()
    print(f"Agent kubeconfig: {kubeconfig()}")
    directory = kube_dir()
    try:
        check_paths(directory)
    except ValueError as error:
        print(f"Directory: unsafe, {error}")
        return EXIT_CONFLICT
    state = (
        f"{directory.stat().st_mode & 0o777:04o}" if directory.is_dir() else "missing"
    )
    print(f"Directory: {state}")
    if not path.exists():
        print(f"Codex: disabled ({path} missing)")
        return 0
    text, _ = read(path)
    data = parse(text)
    reason = conflict(text, data)
    if reason:
        print(f"Codex: conflict, {path} {reason}")
        return EXIT_CONFLICT
    enabled = current(data) == kubeconfig()
    print(f"Codex: {'enabled' if enabled else 'disabled'} in {path}")
    return 0


def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    actions = {"enable": enable, "disable": disable, "info": info}
    if action not in actions:
        print("Usage: agent-kubeconfig.py {enable|disable|info}", file=sys.stderr)
        return 2
    if tomllib is None:
        print("Agent kubeconfig: Python 3.11 or later is required.", file=sys.stderr)
        return EXIT_UNSUPPORTED
    try:
        return actions[action]()
    except (OSError, ValueError, tomllib.TOMLDecodeError) as error:
        print(f"Agent kubeconfig: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
