"""Integration tests for syncing every file of a skill, not only SKILL.md."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SYNC_SCRIPT = REPO_ROOT / "bin" / "sparkdock-agents-sync"
STATUS_SCRIPT = REPO_ROOT / "bin" / "sparkdock-agents-status"
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class SkillFilesFixture(unittest.TestCase):
    """A home directory with one synced skill, and the upstream it came from."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.upstream = Path(temporary.name) / "upstream"
        self.home.mkdir()
        self.source = self.upstream / "skills" / "system" / "core"
        (self.source / "references").mkdir(parents=True)
        (self.source / "SKILL.md").write_text("---\nname: core\n---\n")
        (self.source / "references" / "one.md").write_text("one\n")
        (self.source / "references" / "two.md").write_text("two\n")
        self.git("init", "-b", "main")
        self.git("config", "user.email", "tests@example.com")
        self.git("config", "user.name", "Sparkdock Tests")
        self.git("config", "commit.gpgsign", "false")
        self.commit()

        self.installed = self.home / ".agents" / "skills" / "core"
        self.manifest = (
            self.home / ".cache" / "sparkdock" / "sf-skills-manifest.json"
        )
        self.environment = os.environ | {
            "HOME": str(self.home),
            "TERM": "dumb",
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "SPARKDOCK_AGENTS_UPSTREAM_REPO": str(self.upstream),
        }
        self.sync()

    def git(self, *arguments: str) -> None:
        subprocess.run(
            ["git", *arguments], cwd=self.upstream, check=True, capture_output=True
        )

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-m", "change")

    def run_script(self, script: Path, *arguments: str) -> str:
        result = subprocess.run(
            [str(script), *arguments],
            env=self.environment,
            text=True,
            capture_output=True,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        return ANSI_ESCAPE.sub("", result.stdout + result.stderr)

    def sync(self, *arguments: str) -> str:
        return self.run_script(SYNC_SCRIPT, *arguments)


class SkillFilesTest(SkillFilesFixture):
    def make_legacy_manifest(self) -> None:
        data = json.loads(self.manifest.read_text())
        del data["skills"]["core"]["files"]
        self.manifest.write_text(json.dumps(data))

    def test_a_changed_reference_is_installed(self) -> None:
        (self.source / "references" / "one.md").write_text("changed\n")
        self.commit()

        self.assertIn("update available", self.run_script(STATUS_SCRIPT))
        self.assertIn("Skill updated: core", self.sync())

        installed = self.installed / "references" / "one.md"
        self.assertEqual("changed\n", installed.read_text())
        self.assertNotIn("update available", self.run_script(STATUS_SCRIPT))
        self.assertIn("1 unchanged", self.sync())

    def test_added_and_removed_files_follow_upstream(self) -> None:
        (self.source / "references" / "one.md").unlink()
        (self.source / "references" / "two.md").unlink()
        (self.source / "scripts").mkdir()
        script = self.source / "scripts" / "run.sh"
        script.write_text("#!/bin/sh\n")
        script.chmod(0o755)
        self.commit()
        self.sync()

        self.assertFalse((self.installed / "references").exists())
        self.assertTrue(os.access(self.installed / "scripts" / "run.sh", os.X_OK))

    def test_a_modified_reference_is_kept_unless_forced(self) -> None:
        installed = self.installed / "references" / "one.md"
        installed.write_text("mine\n")
        (self.source / "SKILL.md").write_text("---\nname: core\n---\nnew\n")
        self.commit()

        self.assertIn("Skill skipped: core", self.sync())
        self.assertEqual("mine\n", installed.read_text())
        self.assertNotIn("new", (self.installed / "SKILL.md").read_text())
        self.assertIn("locally modified", self.run_script(STATUS_SCRIPT))

        self.sync("--force")
        self.assertEqual("one\n", installed.read_text())

    def test_user_files_are_kept(self) -> None:
        notes = self.installed / "references" / "notes.md"
        notes.write_text("mine\n")
        (self.source / "references" / "one.md").write_text("changed\n")
        self.commit()
        self.assertIn("Skill updated: core", self.sync())
        self.assertEqual("mine\n", notes.read_text())

        # Upstream now ships a file with the same name.
        (self.source / "references" / "notes.md").write_text("upstream\n")
        self.commit()
        self.assertIn("Skill skipped: core", self.sync())
        self.assertEqual("mine\n", notes.read_text())

    def test_a_deleted_file_is_restored(self) -> None:
        (self.installed / "references" / "one.md").unlink()
        self.sync()
        self.assertTrue((self.installed / "references" / "one.md").is_file())

    def test_a_stale_reference_from_an_older_sync_is_repaired(self) -> None:
        (self.installed / "references" / "one.md").write_text("stale\n")
        self.make_legacy_manifest()
        self.assertIn("Skill updated: core", self.sync())
        installed = self.installed / "references" / "one.md"
        self.assertEqual("one\n", installed.read_text())

    def test_a_removed_skill_with_a_modified_reference_is_kept(self) -> None:
        (self.installed / "references" / "one.md").write_text("mine\n")
        other = self.upstream / "skills" / "system" / "other"
        other.mkdir()
        (other / "SKILL.md").write_text("---\nname: other\n---\n")
        self.git("rm", "-rq", "skills/system/core")
        self.commit()
        self.assertIn("Orphan skipped: core", self.sync())
        self.assertTrue((self.installed / "references" / "one.md").is_file())


if __name__ == "__main__":
    unittest.main()
