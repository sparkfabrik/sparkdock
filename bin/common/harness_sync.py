#!/usr/bin/env python3
"""Lock, settings and result record of the AI harness sync.

Usage:
  harness_sync.py lock <auto|manual> <command> [argument...]
  harness_sync.py auto-enabled
  harness_sync.py last-commit
  harness_sync.py record <auto|manual> <synced|current|offline|failed> [commit] [skipped...]
  harness_sync.py summary

`lock` runs the command while no other sync runs. A manual run waits for the other
one; an automatic run gives way to it. The kernel drops the lock when the command
ends, so a crash never leaves it behind.

`auto-enabled` exits 0 when automatic sync is on, 1 when the user turned it off and
2 when the configuration cannot be read.

`last-commit` prints the upstream commit of the last completed sync, `incomplete` when
a later sync stopped halfway, or nothing when no sync was recorded.
"""

from __future__ import annotations

import fcntl
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

CACHE_DIR = Path.home() / ".cache" / "sparkdock"
LOCK_PATH = CACHE_DIR / "harness-sync.lock"
RECORD_PATH = CACHE_DIR / "harness-sync.json"
LOG_PATH = CACHE_DIR / "harness-sync.log"
CONFIG_PATH = (
    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    / "sparkdock"
    / "harness.json"
)
LOCK_WAIT_SECONDS = float(os.environ.get("SPARKDOCK_AGENTS_LOCK_WAIT", "120"))
# What starts the automatic sync: a LaunchAgent on macOS, a user timer on Linux.
SCHEDULES = (
    Path.home() / "Library/LaunchAgents/com.sparkfabrik.sparkdock.harness-sync.plist",
    Path("/etc/systemd/user/timers.target.wants/sf-harness-sync.timer"),
)
RESULTS = {
    "synced": "updates installed",
    "current": "no updates",
    "offline": "could not reach the upstream repository",
    "failed": "failed",
}


def run_locked(mode: str, command: list[str]) -> int:
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(LOCK_PATH, os.O_RDWR | os.O_CREAT, 0o600)
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    waiting = False
    while True:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if mode == "auto":
                return 0
            if time.monotonic() >= deadline:
                print("Another harness sync is still running.", file=sys.stderr)
                return 1
            if not waiting:
                print("Waiting for another harness sync to finish...", file=sys.stderr)
                waiting = True
            time.sleep(0.2)
    os.set_inheritable(descriptor, True)
    os.environ["SPARKDOCK_AGENTS_LOCKED"] = "1"
    os.execvp(command[0], command)


def auto_enabled() -> bool:
    if not CONFIG_PATH.exists():
        return True
    data = json.loads(CONFIG_PATH.read_text())
    if data.get("version") != 1:
        raise ValueError("unsupported config version")
    value = data.get("auto_sync", True)
    if not isinstance(value, bool):
        raise ValueError("auto_sync must be true or false")
    return value


def read_record() -> dict:
    try:
        data = json.loads(RECORD_PATH.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_record(mode: str, result: str, commit: str, skipped: list[str]) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    record = read_record()
    record.update(version=1, last_run={"at": now, "mode": mode, "result": result})
    if result in ("synced", "failed"):
        record["incomplete"] = result == "failed"
    if result == "synced":
        record["last_sync"] = {
            "at": now,
            "mode": mode,
            "commit": commit,
            "skipped": skipped,
        }
    RECORD_PATH.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=RECORD_PATH.parent, delete=False
    ) as temporary:
        json.dump(record, temporary, indent=2)
        temporary.write("\n")
    os.replace(temporary.name, RECORD_PATH)


def local_time(value: str) -> str:
    moment = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return (
        moment.replace(tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    )


def summary() -> str:
    try:
        enabled = auto_enabled()
    except (OSError, ValueError, AttributeError) as error:
        automatic = f"stopped, {CONFIG_PATH} is not valid: {error}"
    else:
        if not enabled:
            automatic = f"off in {CONFIG_PATH}"
        elif any(path.exists() for path in SCHEDULES):
            automatic = "on, every 4 hours"
        else:
            automatic = "not scheduled on this machine"
    lines = [f"Automatic sync: {automatic}"]

    record = read_record()
    modes = {"auto": "automatic", "manual": "manual"}
    if last_sync := record.get("last_sync"):
        lines.append(
            f"Last sync: {local_time(last_sync['at'])}, {modes[last_sync['mode']]}, "
            f"commit {last_sync['commit'][:7]}"
        )
        if last_sync["skipped"]:
            lines.append(
                "Skipped, locally modified: " + ", ".join(last_sync["skipped"])
            )
    if last_run := record.get("last_run"):
        line = f"Last check: {local_time(last_run['at'])}, {RESULTS[last_run['result']]}"
        if last_run["result"] == "failed" and last_run["mode"] == "auto":
            line += f", see {LOG_PATH}"
        lines.append(line)
    return "\n".join(lines)


def main() -> int:
    command, arguments = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    if command == "lock" and len(arguments) >= 2:
        return run_locked(arguments[0], arguments[1:])
    if command == "auto-enabled":
        try:
            return 0 if auto_enabled() else 1
        except (OSError, ValueError, AttributeError) as error:
            print(f"Invalid harness config: {error}", file=sys.stderr)
            return 2
    if command == "last-commit":
        record = read_record()
        commit = record.get("last_sync", {}).get("commit", "")
        print("incomplete" if record.get("incomplete") else commit)
        return 0
    if command == "record" and len(arguments) >= 2 and arguments[1] in RESULTS:
        commit = arguments[2] if len(arguments) > 2 else ""
        write_record(arguments[0], arguments[1], commit, arguments[3:])
        return 0
    if command == "summary":
        print(summary())
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
