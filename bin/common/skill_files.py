#!/usr/bin/env python3
"""Compare and install the files of one managed skill.

Usage:
  skill_files.py sync <source> <target> <manifest> <section> <key> <commit> [--force]
  skill_files.py status <source> <target> <manifest> <section> <key>
  skill_files.py removal <target> <manifest> <section> <key>

`sync` prints added, updated, forced, unchanged or skipped.
`status` prints "up to date", "update available" or "locally modified". It accepts
an empty source, and then reports only local modifications.
`removal` prints "remove", or "keep" when the skill holds local edits or files that
the sync did not install.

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


def is_executable(path: Path) -> bool:
    return bool(path.lstat().st_mode & 0o100)


def is_directory(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()


def matches(source: Path, target: Path, digest: str) -> bool:
    return file_hash(target) == digest and is_executable(source) == is_executable(
        target
    )


def recorded_files(entry: dict) -> dict[str, str] | None:
    """Return the recorded hashes, or None when the entry predates them."""
    files = entry.get("files")
    if not isinstance(files, dict):
        return None
    return {name: digest for name, digest in files.items() if is_inside(name)}


def pending_files(entry: dict) -> dict[str, list[str]]:
    """Return the hashes that installs which never finished may have left behind."""
    pending = entry.get("pending", {})
    return {name: hashes for name, hashes in pending.items() if is_inside(name)}


def has_local_edits(target: Path, entry: dict, source: dict[str, str]) -> bool:
    """Tell whether a file that upstream owns, or now claims, was changed here."""
    recorded = recorded_files(entry)
    pending = pending_files(entry)
    names = source.keys() | pending.keys() | (recorded or {}).keys()
    if recorded is None:
        # Only the hash of SKILL.md is known.
        recorded = {SKILL_FILE: entry.get("sha256", "")}
        names = {SKILL_FILE}
    for name in names:
        current = file_hash(target / name)
        # A file that is gone, or already matches upstream, holds no local work.
        if current is None or current == source.get(name):
            continue
        if current != recorded.get(name) and current not in pending.get(name, []):
            return True
    return False


def unknown_files(target: Path, entry: dict) -> set[str]:
    """Return the files sparkdock did not install. Unknowable for an old entry."""
    recorded = recorded_files(entry)
    if recorded is None or not target.is_dir():
        return set()
    return list_files(target).keys() - recorded.keys() - pending_files(entry).keys()


def blocks_install(target: Path, entry: dict, source: dict[str, str]) -> bool:
    """Tell whether a user's file sits where upstream needs a directory, or inside
    a directory that upstream replaced with a file."""
    unknown = unknown_files(target, entry)
    for name in source:
        if any(parent.as_posix() in unknown for parent in Path(name).parents):
            return True
        if any(other.startswith(name + "/") for other in unknown):
            return True
    return False


def compare(source_dir: Path, source: dict[str, str], target: Path, entry: dict) -> str:
    """Return new, unchanged, update or modified."""
    present = [name for name in source if file_hash(target / name) is not None]
    current = len(present) == len(source) and all(
        matches(source_dir / name, target / name, digest)
        for name, digest in source.items()
    )
    if not entry:
        if not present:
            return "new"
        return "unchanged" if current else "modified"
    if has_local_edits(target, entry, source) or blocks_install(target, entry, source):
        return "modified"
    old = (recorded_files(entry) or {}).keys() | pending_files(entry).keys()
    leftover = any(file_hash(target / name) is not None for name in old - source.keys())
    return "unchanged" if current and not leftover else "update"


def clear_directory(directory: Path, root: Path) -> None:
    """Remove a directory, and its parents, once only ignored files are left."""
    while directory != root and is_directory(directory):
        if any(child.name not in IGNORED_NAMES for child in directory.iterdir()):
            return
        shutil.rmtree(directory)
        directory = directory.parent


def copy_file(source: Path, target: Path, digest: str) -> None:
    """Replace the target in one step, so a running agent never reads half a file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".sync-") as temporary:
        staged = Path(temporary) / "file"
        shutil.copy2(source, staged, follow_symlinks=False)
        if file_hash(staged) != digest:
            raise RuntimeError(f"{source} changed during the sync")
        os.replace(staged, target)


def install(
    source_dir: Path, source: dict[str, str], target: Path, entry: dict
) -> None:
    old = (recorded_files(entry) or {}).keys() | pending_files(entry).keys()
    for name in old - source.keys():
        path = target / name
        if file_hash(path) is not None:
            path.unlink()
        clear_directory(path.parent, target)
    for name, digest in source.items():
        path = target / name
        if file_hash(path) is not None and matches(source_dir / name, path, digest):
            continue
        # Only a forced sync finds local files in the way here.
        for parent in path.parents:
            if parent == target:
                break
            if parent.is_symlink() or parent.is_file():
                parent.unlink()
        if is_directory(path):
            shutil.rmtree(path)
        copy_file(source_dir / name, path, digest)


def find_entry(manifest: dict, section: str, key: str) -> dict:
    """Return the entry of a skill, also when it moved from another category."""
    if entry := manifest.get(section, {}).get(key):
        return entry
    name = key.rpartition("/")[2]
    for other in ("skills", "optional_skills"):
        for other_key, entry in manifest.get(other, {}).items():
            if other_key.rpartition("/")[2] == name:
                return entry
    return {}


def sync(arguments: list[str], force: bool) -> str:
    source_dir, target, manifest_path = (Path(value) for value in arguments[:3])
    section, key, commit = arguments[3:]
    source = list_files(source_dir)
    manifest = read_manifest(manifest_path)
    entry = find_entry(manifest, section, key)
    state = compare(source_dir, source, target, entry)

    def save(updated: dict) -> None:
        if manifest.get(section, {}).get(key) != updated:
            manifest["version"] = 3
            manifest.setdefault(section, {})[key] = updated
            write_manifest(manifest_path, manifest)

    if state == "modified" and not force:
        if entry:
            save(entry)
        return "skipped"

    updated = {**entry, "sha256": source[SKILL_FILE], "files": source}
    updated.pop("pending", None)
    if state != "unchanged":
        # If this install stops halfway, the next one must recognise its files.
        pending = pending_files(entry)
        for name, digest in source.items():
            pending[name] = sorted({*pending.get(name, []), digest})
        started = {**entry, "pending": pending}
        if not entry:
            started["files"] = {}
        save(started)
        install(source_dir, source, target, entry)
    # An unchanged skill keeps the date and commit of its installation.
    if state != "unchanged" or not entry:
        now = datetime.now(timezone.utc)
        updated["installed_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        updated["source_commit"] = commit
    save(updated)
    return {"new": "added", "update": "updated", "modified": "forced"}.get(state, state)


def status(arguments: list[str]) -> str:
    source_dir, target, manifest_path = (Path(value) for value in arguments[:3])
    section, key = arguments[3:]
    entry = read_manifest(manifest_path).get(section, {}).get(key, {})
    if not arguments[0]:
        edited = has_local_edits(target, entry, {})
        return "locally modified" if edited else "up to date"
    return {
        "new": "update available",
        "update": "update available",
        "modified": "locally modified",
        "unchanged": "up to date",
    }[compare(source_dir, list_files(source_dir), target, entry)]


def removal(arguments: list[str]) -> str:
    target, manifest_path = (Path(value) for value in arguments[:2])
    section, key = arguments[2:]
    entry = read_manifest(manifest_path).get(section, {}).get(key, {})
    local = has_local_edits(target, entry, {}) or unknown_files(target, entry)
    return "keep" if local else "remove"


def main() -> int:
    arguments = [value for value in sys.argv[1:] if value != "--force"]
    if len(arguments) == 7 and arguments[0] == "sync":
        print(sync(arguments[1:], "--force" in sys.argv))
        return 0
    if len(arguments) == 6 and arguments[0] == "status":
        print(status(arguments[1:]))
        return 0
    if len(arguments) == 5 and arguments[0] == "removal":
        print(removal(arguments[1:]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
