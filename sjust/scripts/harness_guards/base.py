"""Machinery shared by every guard: discovery, running, status and output."""

from __future__ import annotations

import importlib
import pkgutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
RUNNER = "ajust" if sys.platform.startswith("linux") else "sjust"
# What a guard script prints when the action had nothing to do.
UNCHANGED = {
    "enable": ("already enabled",),
    "disable": ("not installed", "already disabled", "not configured by sparkdock"),
}


@dataclass
class Guard:
    """One guard. `script` takes enable, disable and info; None means the
    guard is managed elsewhere and only reported."""

    name: str
    description: str
    script: str | None = None
    managed_by: str = ""
    next_steps: list[str] = field(default_factory=list)

    def run(self, action):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / self.script), action],
            check=False,
            text=True,
            capture_output=True,
        )
        output = (result.stdout + result.stderr).replace(str(Path.home()), "~")
        lines = [line for line in output.splitlines() if line.strip()]
        if result.returncode:
            return "failed", lines
        if any(p in " ".join(lines) for p in UNCHANGED.get(action, ())):
            return "unchanged", lines
        return "changed", lines


def guards():
    package = importlib.import_module(__package__)
    names = sorted(
        m.name for m in pkgutil.iter_modules(package.__path__) if m.name != "base"
    )
    return [importlib.import_module(f"{__package__}.{n}").GUARD for n in names]


def row(name, status):
    print(f"  {name:<34} {status}")


def indent(lines):
    for line in lines:
        print(f"    {line}")


def install():
    print("Installing the SparkFabrik agent guards\n")
    changed, failed, steps = False, False, []
    for guard in guards():
        if guard.script is None:
            row(guard.name, f"{guard.managed_by}, nothing to install")
            continue
        status, lines = guard.run("enable")
        if status == "failed":
            failed = True
            row(guard.name, "failed")
            indent(lines + [f"Fix it, then run: {RUNNER} sf-harness-guards"])
            print()
        elif status == "unchanged":
            row(guard.name, "already installed")
        else:
            changed = True
            steps += [s for s in guard.next_steps if s not in steps]
            row(guard.name, "installed")
            indent(guard.description.splitlines() + lines[:1])
            print()
    print()
    if changed:
        steps.append("Restart your Claude Code and Codex sessions.")
        print("Next steps:")
        for i, step in enumerate(steps, 1):
            print(f"  {i}. {step}")
    elif not failed:
        print("Nothing changed.")
    return 1 if failed else 0


def uninstall():
    print("Removing the SparkFabrik agent guards\n")
    failed = False
    for guard in guards():
        if guard.script is None:
            row(guard.name, f"{guard.managed_by}, not removable here")
            continue
        status, lines = guard.run("disable")
        failed |= status == "failed"
        row(
            guard.name,
            {"changed": "removed", "unchanged": "not installed"}.get(status, status),
        )
        if status != "unchanged":
            indent(lines if status == "failed" else lines[:1])
    print(
        "\nRestart your Claude Code and Codex sessions. Provisioning installs the guards again."
    )
    return 1 if failed else 0


def info():
    failed = False
    for guard in guards():
        print(guard.name)
        if guard.script is None:
            indent([guard.description, guard.managed_by.capitalize() + "."])
        else:
            status, lines = guard.run("info")
            failed |= status == "failed"
            indent(lines)
        print()
    return 1 if failed else 0


def main(argv):
    if sys.version_info < (3, 11):
        print("sf-harness-guards needs Python 3.11 or later.", file=sys.stderr)
        return 1
    action = argv[1] if len(argv) > 1 else "install"
    actions = {"install": install, "uninstall": uninstall, "info": info}
    if action not in actions or len(argv) > 2:
        print("Usage: harness-guards.py [install|uninstall|info]", file=sys.stderr)
        return 2
    return actions[action]()
