#!/usr/bin/env python3
"""Install, remove or inspect every SparkFabrik agent guard with one command."""

import subprocess
import sys
from pathlib import Path

GUARDS = [
    (
        "Claude Code writing guard",
        "claude-gh-gate.py",
        "Before Claude writes to GitHub, GitLab or Slack, it must load the\n"
        "gh, glab and sf-writing-style skills and read their references.",
    ),
    (
        "Codex writing guard",
        "codex-writing-guard.py",
        "The same check for Codex before it writes to GitHub, GitLab or Slack.",
    ),
    (
        "Codex agent kubeconfig",
        "agent-kubeconfig.py",
        "Codex commands use ~/.local/state/agents/kube/config instead of your\n"
        "~/.kube/config, so gcloud and kubectl never change your clusters.",
    ),
]
MANAGED = (
    "Claude Code agent kubeconfig",
    "managed by SparkFabrik settings, nothing to install",
)
# First words a script prints when the action had nothing to do.
UNCHANGED = {
    "enable": ("already enabled",),
    "disable": ("not installed", "already disabled", "not configured by sparkdock"),
}
RUNNER = "ajust" if sys.platform.startswith("linux") else "sjust"


def tilde(text):
    return text.replace(str(Path.home()), "~")


def run(script, action):
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name(script)), action],
        check=False,
        text=True,
        capture_output=True,
    )
    lines = [
        tilde(x) for x in (result.stdout + result.stderr).splitlines() if x.strip()
    ]
    return result.returncode, lines


def row(name, status):
    print(f"  {name:<34} {status}")


def indent(text):
    for line in text.splitlines():
        print(f"    {line}")


def install():
    print("Installing the SparkFabrik agent guards\n")
    changed, failed, codex_hooks = False, False, False
    for name, script, description in GUARDS:
        code, lines = run(script, "enable")
        if code != 0:
            failed = True
            row(name, "failed")
            indent("\n".join(lines))
            indent(f"Fix it, then run: {RUNNER} sf-harness-guards")
            print()
        elif any(p in " ".join(lines) for p in UNCHANGED["enable"]):
            row(name, "already installed")
        else:
            changed = True
            codex_hooks |= script == "codex-writing-guard.py"
            row(name, "installed")
            indent(description)
            indent(lines[0] if lines else "")
            print()
    row(*MANAGED)
    print()
    steps = []
    if codex_hooks:
        steps.append("Open Codex, run /hooks and trust the new hooks.")
    if changed:
        steps.append("Restart your Claude Code and Codex sessions.")
    if steps:
        print("Next steps:")
        for i, step in enumerate(steps, 1):
            print(f"  {i}. {step}")
    elif not failed:
        print("Nothing changed.")
    return 1 if failed else 0


def uninstall():
    print("Removing the SparkFabrik agent guards\n")
    failed = False
    for name, script, _ in GUARDS:
        code, lines = run(script, "disable")
        if code != 0:
            failed = True
            row(name, "failed")
            indent("\n".join(lines))
        elif any(p in " ".join(lines) for p in UNCHANGED["disable"]):
            row(name, "not installed")
        else:
            row(name, "removed")
            indent(lines[0] if lines else "")
    row(MANAGED[0], "managed by SparkFabrik settings, not removable here")
    print(
        "\nRestart your Claude Code and Codex sessions. Provisioning installs the guards again."
    )
    return 1 if failed else 0


def info():
    for name, script, _ in GUARDS:
        print(name)
        _, lines = run(script, "info")
        indent("\n".join(lines))
        print()
    print(MANAGED[0])
    indent("Set by the SparkFabrik managed settings when a Claude Code session starts.")
    return 0


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "install"
    actions = {"install": install, "uninstall": uninstall, "info": info}
    if action not in actions or len(sys.argv) > 2:
        print("Usage: harness-guards.py [install|uninstall|info]", file=sys.stderr)
        return 2
    return actions[action]()


if __name__ == "__main__":
    sys.exit(main())
