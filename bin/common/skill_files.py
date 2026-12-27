#!/usr/bin/env python3
"""Compare and install the files of one managed skill.

Usage:
  skill_files.py sync <source> <target> <manifest> <section> <key> <commit> [--force]
  skill_files.py status <source> <target> <manifest> <section> <key>

`sync` prints added, updated, forced, unchanged or skipped.
`status` prints "up to date", "update available" or "locally modified". It accepts
a missing source, and then reports only local modifications.

The manifest entry records the hash of every installed file. Entries written before
that hold only the hash of SKILL.md: their other files count as unmodified.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

IGNORED_NAMES = {"__pycache__", ".DS_Store"}
SKILL_FILE = "SKILL.md"


def file_hash(path: Path) -> str | None:
    """Hash a file, or a link by its target. None when nothing is there."""
    if path.is_symlink():
        return "link:" + os.readlink(path)
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def list_files(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for directory, names, filenames in os.walk(root):
        links = [name for name in names if (Path(directory) / name).is_symlink()]
        names[:] = [n for n in names if n not in IGNORED_NAMES and n not in links]
        for name in filenames + links:
            path = Path(directory) / name
            digest = file_hash(path)
            if name not in IGNORED_NAMES and digest is not None:
                files[path.relative_to(root).as_posix()] = digest
    return files


def is_inside(relative: str) -> bool:
    path = Path(relative)
    return not path.is_absolute() and ".." not in path.parts


def read_manifest(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def write_manifest(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as temporary:
        json.dump(data, temporary, indent=2)
        temporary.write("\n")
    os.replace(temporary.name, path)


def recorded_files(entry: dict) -> dict[str, str] | None:
    """Return the recorded hashes, or None when the entry predates them."""
    files = entry.get("files")
    if not isinstance(files, dict):
        return None
    return {name: digest for name, digest in files.items() if is_inside(name)}


def compare(source: dict[str, str], target: Path, entry: dict) -> str:
    """Return new, unchanged, update or modified."""
    if not (target / SKILL_FILE).is_file():
        return "new"

    installed = {name: file_hash(target / name) for name in source}
    recorded = recorded_files(entry)

    if recorded is None:
        if source and all(installed[name] == digest for name, digest in source.items()):
            return "unchanged"
        skill_hash = file_hash(target / SKILL_FILE)
        if entry.get("sha256") and skill_hash in (
            entry["sha256"],
            source.get(SKILL_FILE),
        ):
            return "update" if source else "unchanged"
        return "modified"

    for name in recorded.keys() | source.keys():
        current = file_hash(target / name)
        # A file that is gone, or already matches upstream, holds no local work.
        if current is None or current == source.get(name):
            continue
        if current != recorded.get(name):
            return "modified"

    if not source:
        return "unchanged"
    if any(installed[name] != digest for name, digest in source.items()):
        return "update"
    if any(
        file_hash(target / name) is not None for name in recorded.keys() - source.keys()
    ):
        return "update"
    return "unchanged"


def copy_file(source: Path, target: Path) -> None:
    """Replace the target in one step, so a running agent never reads half a file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".sync-") as temporary:
        staged = Path(temporary) / "file"
        shutil.copy2(source, staged, follow_symlinks=False)
        os.replace(staged, target)


def install(
    source_dir: Path, source: dict[str, str], target: Path, entry: dict
) -> None:
    for name in (recorded_files(entry) or {}).keys() - source.keys():
        path = target / name
        if file_hash(path) is None:
            continue
        path.unlink()
        for parent in path.parents:
            if parent == target or any(parent.iterdir()):
                break
            parent.rmdir()
    for name, digest in source.items():
        if file_hash(target / name) != digest:
            copy_file(source_dir / name, target / name)


def sync(arguments: list[str], force: bool) -> str:
    source_dir, target, manifest_path = (Path(value) for value in arguments[:3])
    section, key, commit = arguments[3:]
    source = list_files(source_dir)
    manifest = read_manifest(manifest_path)
    entry = manifest.get(section, {}).get(key, {})
    state = compare(source, target, entry)

    if state == "modified" and not force:
        return "skipped"
    if state != "unchanged":
        install(source_dir, source, target, entry)
    if state != "unchanged" or entry.get("files") != source:
        updated = {**entry, "sha256": source[SKILL_FILE], "files": source}
        # An unchanged skill keeps the date and commit of its installation.
        if state != "unchanged" or not entry:
            now = datetime.now(timezone.utc)
            updated["installed_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            updated["source_commit"] = commit
        manifest["version"] = 3
        manifest.setdefault(section, {})[key] = updated
        write_manifest(manifest_path, manifest)
    return {"new": "added", "update": "updated", "modified": "forced"}.get(state, state)


def status(arguments: list[str]) -> str:
    source_dir, target, manifest_path = (Path(value) for value in arguments[:3])
    section, key = arguments[3:]
    source = list_files(source_dir) if arguments[0] else {}
    entry = read_manifest(manifest_path).get(section, {}).get(key, {})
    return {
        "new": "update available",
        "update": "update available",
        "modified": "locally modified",
        "unchanged": "up to date",
    }[compare(source, target, entry)]


def main() -> int:
    arguments = [value for value in sys.argv[1:] if value != "--force"]
    if len(arguments) == 7 and arguments[0] == "sync":
        print(sync(arguments[1:], "--force" in sys.argv))
        return 0
    if len(arguments) == 6 and arguments[0] == "status":
        print(status(arguments[1:]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
