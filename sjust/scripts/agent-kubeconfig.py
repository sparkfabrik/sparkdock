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
import sys
import tempfile
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

MARKER = "# managed by sparkdock agent-kubeconfig"
HEADER = "[shell_environment_policy.set]"
HEADER_RE = re.compile(r"^\s*\[\s*shell_environment_policy\s*\.\s*set\s*\]\s*(#.*)?$")
INLINE_RE = re.compile(r"^\s*shell_environment_policy\s*(=|\.\s*set\s*=)")


def config_path():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"


def kube_dir():
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "agents" / "kube"


def kubeconfig():
    return str(kube_dir() / "config")


def parse(text):
    return tomllib.loads(text)


def current(data):
    policy = data.get("shell_environment_policy")
    values = policy.get("set") if isinstance(policy, dict) else None
    return values.get("KUBECONFIG") if isinstance(values, dict) else None


def conflict(text, data):
    """Why the key cannot be added safely, or None."""
    value = current(data)
    if value is not None and value != kubeconfig():
        return f"already sets KUBECONFIG to {json.dumps(value)}"
    lines = text.splitlines()
    policy = data.get("shell_environment_policy")
    has_set = isinstance(policy, dict) and "set" in policy
    if any(INLINE_RE.match(line) for line in lines) or (
        has_set and not any(HEADER_RE.match(line) for line in lines)
    ):
        return "writes shell_environment_policy or its set table inline"
    return None


def without_key(data):
    """data with our KUBECONFIG removed, to compare before and after a change."""
    data = copy.deepcopy(data)
    values = data.get("shell_environment_policy", {}).get("set", {})
    values.pop("KUBECONFIG", None)
    if not values and "set" in data.get("shell_environment_policy", {}):
        del data["shell_environment_policy"]["set"]
        if not data["shell_environment_policy"]:
            del data["shell_environment_policy"]
    return data


def write(path, text):
    """Replace path atomically, keeping its mode; return the backup path."""
    mode, backup = 0o600, None
    if path.exists():
        mode = path.stat().st_mode & 0o777
        backup = path.with_name(path.name + ".bak.agent-kubeconfig")
        backup.write_bytes(path.read_bytes())
        os.chmod(backup, mode)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config.toml.")
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
    return backup


def ensure_dir():
    directory = kube_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.is_symlink() or directory.stat().st_uid != os.getuid():
        raise ValueError(f"{directory} must be a directory owned by you, not a symlink")
    os.chmod(directory, 0o700)


def enable():
    ensure_dir()
    path = config_path()
    text = path.read_text() if path.exists() else ""
    data = parse(text)
    if current(data) == kubeconfig():
        print(f"Agent kubeconfig already enabled in {path}")
        return 0
    reason = conflict(text, data)
    if reason:
        print(
            f"{path} {reason}. Remove that setting, or set KUBECONFIG to {kubeconfig()} by hand."
        )
        return 1
    line = f"KUBECONFIG = {json.dumps(kubeconfig())} {MARKER}"
    lines = text.splitlines()
    header = next((i for i, x in enumerate(lines) if HEADER_RE.match(x)), None)
    if header is None:
        lines += ([""] if text.strip() else []) + [f"{HEADER} {MARKER}", line]
    else:
        lines.insert(header + 1, line)
    new = "\n".join(lines) + "\n"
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
    if not path.exists() or MARKER not in path.read_text():
        print(f"Agent kubeconfig not configured by sparkdock in {path}.")
        return 0
    text = path.read_text()
    data = parse(text)
    lines = [
        x for x in text.splitlines() if not (MARKER in x and not HEADER_RE.match(x))
    ]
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
    new = (
        ("\n".join(lines).rstrip("\n") + "\n") if any(x.strip() for x in lines) else ""
    )
    if parse(new) != without_key(data):
        raise ValueError("the edited config does not match the expected change")
    backup = write(path, new)
    print(f"KUBECONFIG removed from {path} (backup: {backup})")
    return 0


def info():
    path = config_path()
    print(f"Agent kubeconfig: {kubeconfig()}")
    directory = kube_dir()
    state = (
        f"{directory.stat().st_mode & 0o777:04o}" if directory.is_dir() else "missing"
    )
    print(f"Directory: {state}")
    if not path.exists():
        print(f"Codex: disabled ({path} missing)")
        return 0
    text = path.read_text()
    data = parse(text)
    if current(data) == kubeconfig():
        print(f"Codex: enabled in {path}")
    else:
        reason = conflict(text, data)
        print(
            f"Codex: conflict, {path} {reason}"
            if reason
            else f"Codex: disabled in {path}"
        )
    return 0


def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    actions = {"enable": enable, "disable": disable, "info": info}
    if action not in actions:
        print("Usage: agent-kubeconfig.py {enable|disable|info}", file=sys.stderr)
        return 2
    if tomllib is None:
        print("Agent kubeconfig: Python 3.11 or later is required.", file=sys.stderr)
        return 1
    try:
        return actions[action]()
    except (OSError, ValueError, tomllib.TOMLDecodeError) as error:
        print(f"Agent kubeconfig: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
