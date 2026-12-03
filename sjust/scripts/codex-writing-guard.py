#!/usr/bin/env python3
"""Codex adapter for the shared platform and writing skill guard."""

import hashlib
import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import claude_settings as settings
import writing_guard as guard

SCRIPT_PATH = str(Path(__file__).resolve())
HOOK_COMMAND = f"python3 {shlex.quote(SCRIPT_PATH)} --hook"
HOOKS = {
    "PreToolUse": guard.MATCHER,
    "PostToolUse": "Bash",
    "SessionStart": "startup|clear|compact",
    "UserPromptSubmit": "*",
}


def config_dir():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def skill_path(name, cwd):
    try:
        import tomllib
    except ImportError:
        # Cannot safely check disabled skills on older Python installations.
        return None
    # Codex reads disabled entries from the user and project config layers.
    roots = [config_dir(), *(p / ".codex" for p in (cwd, *cwd.parents))]
    for root in roots:
        config = root / "config.toml"
        if config.is_file():
            data = tomllib.loads(config.read_text())
            for entry in data.get("skills", {}).get("config", []):
                if entry.get("enabled") is False:
                    disabled_path = Path(entry["path"]).expanduser()
                    if disabled_path.name == "SKILL.md":
                        disabled_path = disabled_path.parent
                    if disabled_path.name == name:
                        return None
    # Codex skill roots: the deprecated $CODEX_HOME/skills, ~/.agents/skills,
    # and project .codex/skills and .agents/skills folders up the tree.
    skill_roots = [
        config_dir() / "skills",
        Path.home() / ".agents" / "skills",
        *(p / d / "skills" for p in (cwd, *cwd.parents) for d in (".codex", ".agents")),
    ]
    for root in skill_roots:
        path = root / name / "SKILL.md"
        if path.is_file():
            content = path.read_text()
            if content.strip() and not any(
                re.search(r"(?m)^disable-model-invocation:\s*true\s*$", front)
                for front in content.split("---", 2)[1:2]
            ):
                return path
    return None


def reference_path(name, cwd):
    skill = skill_path("sf-writing-style", cwd)
    if skill is None:
        return None
    path = skill.parent / guard.REFERENCES[name]
    return path if path.is_file() else None


# Codex shows the model about 10,000 tokens of each command's output and cuts
# the middle of anything longer, and hooks receive the same cut text. Larger
# files are read in ranges that each fit well inside that limit.
CHUNK_BYTES = 24_000


def needed_lines(path):
    lines = path.read_text().splitlines()
    key = f"{path}:{hashlib.sha256(path.read_bytes()).hexdigest()[:16]}"
    return lines, key, [i for i, line in enumerate(lines) if line.strip()]


def record_read(path, command, output, state):
    """Record the lines of path this command returned; True once all have come back."""
    # SKILL.md alone does not say which skill was read.
    marker = f"{path.parent.name}/{path.name}" if path.name == "SKILL.md" else path.name
    if marker not in command:
        return False
    lines, key, needed = needed_lines(path)
    shown = {line.rstrip() for text in output for line in text.splitlines()}
    seen = set(state["seen"].get(key, []))
    seen.update(i for i in needed if lines[i].rstrip() in shown)
    state["seen"][key] = sorted(seen)
    return seen.issuperset(needed)


def read_commands(path, state):
    """Return sed commands for the lines of path that have not come back yet."""
    lines, key, needed = needed_lines(path)
    seen = set(state["seen"].get(key, []))
    ranges, start, end, size = [], None, None, 0
    for i in (i for i in needed if i not in seen):
        extra = (
            sum(len(line.encode()) + 1 for line in lines[end + 1 : i + 1])
            if start is not None
            else 0
        )
        if start is not None and size + extra <= CHUNK_BYTES:
            end, size = i, size + extra
            continue
        if start is not None:
            ranges.append((start, end))
        start, end, size = i, i, len(lines[i].encode()) + 1
    if start is not None:
        ranges.append((start, end))
    return [f"sed -n '{a + 1},{b + 1}p' {shlex.quote(str(path))}" for a, b in ranges]


def read_notice(paths, state, then):
    per_path = [read_commands(path, state) for path in paths]
    commands = [c for cmds in per_path for c in cmds]
    if any(len(cmds) > 1 for cmds in per_path):
        lead = (
            "Codex shows about 10,000 tokens of each command's output, so read these "
            "files in parts. Run each command once, on its own, and do not read the "
            "same lines again: "
        )
    else:
        lead = "Read with: " if len(commands) == 1 else "Run each command on its own: "
    return lead + "; ".join(commands) + ". " + then


def response_text(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from response_text(item)
    elif isinstance(value, list):
        for item in value:
            yield from response_text(item)


def process(payload, state):
    if guard.lifecycle(payload, state):
        return 0, [], []
    cwd = payload.get("cwd")
    args = payload.get("tool_input")
    if (
        not isinstance(cwd, str)
        or not Path(cwd).is_absolute()
        or not isinstance(args, dict)
    ):
        return 0, [], []
    cwd = Path(cwd)
    if (
        payload.get("hook_event_name") == "PostToolUse"
        and payload.get("tool_name") == "Bash"
    ):
        # Record only complete skill bodies actually returned to the model.
        # A successful exit or a command mentioning SKILL.md alone proves nothing.
        command = args.get("command", "")
        if not isinstance(command, str):
            return 0, [], []
        output = list(response_text(payload.get("tool_response")))
        # Every non-empty line must come back, across one or more commands, so a
        # head, a grep or a cut output does not count.
        for name in sorted(guard.SKILLS):
            path = skill_path(name, cwd)
            if path and name not in state["loaded"]:
                if record_read(path, command, output, state):
                    state["loaded"].append(name)
        for name in sorted(guard.REFERENCES):
            path = reference_path(name, cwd)
            if path and name not in state["read"]:
                if record_read(path, command, output, state):
                    state["read"].append(name)
        return 0, [], []
    if payload.get("hook_event_name") != "PreToolUse":
        return 0, [], []
    required = guard.requirements(payload)
    needed, notices = [], []
    for name in sorted(required - set(state["loaded"])):
        path = skill_path(name, cwd)
        if path is None or name in state["requested"]:
            if name not in state["warned"]:
                state["warned"].append(name)
                notices.append(
                    f"Writing guard: skipping {name}; unavailable or full read not confirmed."
                )
            continue
        needed.append((name, path))
    if needed:
        state["requested"].extend(name for name, _ in needed)
        if "sf-writing-style" in required:
            state["reviewed"] = ["sf-writing-style"]
        notices.append(
            "Read these skill files: "
            + ", ".join(str(path) for _, path in needed)
            + ". "
            + read_notice(
                [path for _, path in needed],
                state,
                "Read and apply any task-specific references required by those "
                "skills to the prepared text, then retry.",
            )
        )
        return 2, notices, []
    # Codex reads through the shell, where long output can be cut: ask twice for
    # a reference, then let the call through with a notice instead of looping.
    wanted = (
        guard.reference_requirements(payload)
        if "sf-writing-style" in state["loaded"]
        else set()
    )
    missing = []
    for name in sorted(wanted - set(state["read"])):
        path = reference_path(name, cwd)
        if path is None or state["ref_requests"].count(name) >= 2:
            if name not in state["warned"]:
                state["warned"].append(name)
                notices.append(
                    f"Writing guard: skipping the {name} reference; unavailable or full read not confirmed."
                )
            continue
        state["ref_requests"].append(name)
        missing.append(path)
    if missing:
        notices.append(
            "Read these sf-writing-style references before publishing: "
            + ", ".join(str(path) for path in missing)
            + ". "
            + read_notice(
                missing, state, "Apply them to the prepared text, then retry."
            )
        )
        return 2, notices, []
    rewrite = guard.rewrite_request(payload, state)
    if rewrite:
        return 2, notices + [rewrite], []
    return 0, notices, guard.reminder(required, state)


def manage(action):
    path = config_dir() / "hooks.json"
    # Never replace a malformed user file with defaults.
    data = json.loads(path.read_text()) if path.exists() else {}
    settings.validate_hooks(data, HOOKS)
    matches = {
        event: settings.registered_matchers(data, event, SCRIPT_PATH) for event in HOOKS
    }
    configured = all(matches[event] == {matcher} for event, matcher in HOOKS.items())
    if action == "info":
        status = (
            "enabled"
            if configured
            else "partial"
            if any(matches.values())
            else "disabled"
        )
        print(f"Configured: {status} in {path}")
        print(
            "Runtime activation requires Codex hook support and trust. Inspect /hooks; registration does not establish trust."
        )
        print(
            "Coverage: gh/glab writes and supported Slack/GitHub/GitLab MCP writes. Reads require nothing."
        )
        for variable in ("SPARKDOCK_GH_GATE", "SPARKDOCK_WRITING_GUARD"):
            print(f"{variable}: {'off' if guard.disabled(variable) else 'on'}")
        return 0
    if (action == "enable" and configured) or (
        action == "disable" and not any(matches.values())
    ):
        print(
            f"Codex writing guard already {'enabled' if configured else 'disabled'} in {path}"
        )
        return 0
    backup = settings.backup(path) if path.exists() else None
    for event, matcher in HOOKS.items():
        settings.unregister_hook(data, event, SCRIPT_PATH)
        if action == "enable":
            settings.register_hook(data, event, matcher, HOOK_COMMAND, SCRIPT_PATH)
    settings.atomic_write(data, path)
    verb = "added to" if action == "enable" else "removed from"
    print(f"Hooks {verb} {path}" + (f" (backup: {backup})" if backup else ""))
    if action == "enable":
        print(
            "Open /hooks in Codex and review/trust the new definitions. Existing hook trust is unchanged."
        )
    return 0


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--hook":
        return guard.run_hook(process, "codex")
    if arg in {"enable", "disable", "info"}:
        try:
            return manage(arg)
        except (OSError, ValueError, TypeError) as error:
            print(f"Codex writing guard: {error}", file=sys.stderr)
            return 1
    print("Usage: codex-writing-guard.py {--hook|enable|disable|info}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
