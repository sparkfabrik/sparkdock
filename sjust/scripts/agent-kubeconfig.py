#!/usr/bin/env python3
"""Point Codex shells at an agent-only kubeconfig.

Adds `shell_environment_policy.set.KUBECONFIG` to the Codex config, so commands
such as `gcloud container clusters get-credentials` write to
`~/.local/state/agents/kube/config` instead of the user's `~/.kube/config`.
Claude Code gets the same value from the organization managed settings.
"""

import json
import os
import re
import shutil
import sys
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

MARKER = "# managed by sparkdock agent-kubeconfig"
HEADER = "[shell_environment_policy.set]"
HEADER_RE = re.compile(r"^\s*\[\s*shell_environment_policy\s*\.\s*set\s*\]\s*(#.*)?$")
# Exit code for a setup sparkdock leaves alone: provisioning warns, never fails.
EXIT_SKIPPED = 3


def config_path():
    """The Codex config; a symlink (for example into dotfiles) is followed."""
    home = os.environ.get("CODEX_HOME") or Path.home() / ".codex"
    return (Path(home) / "config.toml").resolve()


def kubeconfig():
    return str(Path.home() / ".local" / "state" / "agents" / "kube" / "config")


def current(text):
    policy = tomllib.loads(text).get("shell_environment_policy")
    values = policy.get("set") if isinstance(policy, dict) else None
    return values.get("KUBECONFIG") if isinstance(values, dict) else None


def write(path, text):
    """Write text after a backup; return the backup path."""
    backup = None
    if path.exists():
        backup = path.with_name(path.name + ".bak.agent-kubeconfig")
        shutil.copy2(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp.agent-kubeconfig")
    tmp.write_text(text)
    if backup:
        shutil.copymode(backup, tmp)
    os.replace(tmp, path)
    return backup


def enable():
    directory = Path(kubeconfig()).parent
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o700)
    path = config_path()
    text = path.read_text() if path.exists() else ""
    value = current(text)
    if value == kubeconfig():
        print(f"Agent kubeconfig already enabled in {path}")
        return 0
    if value is not None:
        print(
            f"{path} already sets KUBECONFIG to {json.dumps(value)}. Remove it, then retry."
        )
        return EXIT_SKIPPED
    line = f"KUBECONFIG = {json.dumps(kubeconfig(), ensure_ascii=False)} {MARKER}"
    lines = text.splitlines()
    header = next((i for i, x in enumerate(lines) if HEADER_RE.match(x)), None)
    if header is None:
        lines += ([""] if text.strip() else []) + [f"{HEADER} {MARKER}", line]
    else:
        lines.insert(header + 1, line)
    new = "\n".join(lines) + "\n"
    try:
        editable = current(new) == kubeconfig()
    except tomllib.TOMLDecodeError:
        editable = False
    if not editable:
        print(f"{path} sets shell_environment_policy in a form sparkdock cannot edit.")
        return EXIT_SKIPPED
    backup = write(path, new)
    print(f"KUBECONFIG added to {path}" + (f" (backup: {backup})" if backup else ""))
    return 0


def disable():
    path = config_path()
    text = path.read_text() if path.exists() else ""
    if MARKER not in text:
        print(f"Agent kubeconfig not configured by sparkdock in {path}.")
        return 0
    lines = [
        x for x in text.splitlines() if not (MARKER in x and not HEADER_RE.match(x))
    ]
    for i, line in enumerate(lines):
        if MARKER in line:
            following = [x for x in lines[i + 1 :] if x.strip()]
            if not following or following[0].lstrip().startswith("["):
                del lines[i]
            else:
                lines[i] = line.replace(MARKER, "").rstrip()
            break
    while lines and not lines[-1].strip():
        lines.pop()
    backup = write(path, "\n".join(lines) + "\n" if lines else "")
    print(f"KUBECONFIG removed from {path} (backup: {backup})")
    return 0


def info():
    path = config_path()
    print(f"Agent kubeconfig: {kubeconfig()}")
    value = current(path.read_text()) if path.exists() else None
    state = (
        "enabled"
        if value == kubeconfig()
        else "disabled"
        if value is None
        else "other value"
    )
    print(f"Codex: {state} in {path}")
    return 0


def main():
    actions = {"enable": enable, "disable": disable, "info": info}
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    if action not in actions:
        print("Usage: agent-kubeconfig.py {enable|disable|info}", file=sys.stderr)
        return 2
    if tomllib is None:
        print("Agent kubeconfig: Python 3.11 or later is required.")
        return EXIT_SKIPPED
    try:
        return actions[action]()
    except (OSError, tomllib.TOMLDecodeError) as error:
        print(f"Agent kubeconfig: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
