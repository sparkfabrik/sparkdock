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

    def leave_stale_files(self) -> None:
        """Older syncs kept old reference files: changed, and deleted upstream."""
        (self.source / "references" / "one.md").write_text("newer\n")
        (self.source / "references" / "two.md").unlink()
        self.commit()
        (self.source / "references" / "one.md").write_text("one\n")
        self.commit()
        (self.installed / "references" / "one.md").write_text("newer\n")
        self.make_legacy_manifest()

    def test_stale_files_from_an_older_sync_are_repaired(self) -> None:
        self.leave_stale_files()
        self.assertIn("Skill updated: core", self.sync())
        installed = self.installed / "references" / "one.md"
        self.assertEqual("one\n", installed.read_text())
        self.assertFalse((self.installed / "references" / "two.md").exists())

    def test_stale_files_do_not_keep_a_removed_skill(self) -> None:
        self.leave_stale_files()
        self.remove_upstream()
        self.sync()
        self.assertFalse(self.installed.exists())

    def test_local_files_from_before_the_record_are_kept(self) -> None:
        reference = self.installed / "references" / "one.md"
        reference.write_text("mine\n")
        self.make_legacy_manifest()
        self.assertIn("Skill skipped: core", self.sync())
        self.assertEqual("mine\n", reference.read_text())

        reference.write_text("one\n")
        (self.installed / "notes.md").write_text("mine\n")
        self.make_legacy_manifest()
        self.remove_upstream()
        self.assertIn("Orphan skipped: core", self.sync())
        self.assertTrue((self.installed / "notes.md").is_file())

    def test_a_folder_of_the_user_is_not_taken_over(self) -> None:
        folder = self.home / ".agents" / "skills" / "fresh"
        (folder / "template").mkdir(parents=True)
        (folder / "docs").write_text("mine\n")
        (folder / "template" / "mine.md").write_text("mine\n")
        fresh = self.source.with_name("fresh")
        (fresh / "docs").mkdir(parents=True)
        (fresh / "SKILL.md").write_text("fresh\n")
        (fresh / "docs" / "a.md").write_text("a\n")
        (fresh / "template").write_text("template\n")
        self.commit()
        self.assertIn("Skill skipped: fresh", self.sync())
        self.assertEqual("mine\n", (folder / "docs").read_text())
        self.assertTrue((folder / "template" / "mine.md").is_file())

    def test_a_rename_in_case_with_an_edit_is_installed(self) -> None:
        self.git("mv", "skills/system/core/references/one.md", "one.tmp")
        self.git("mv", "one.tmp", "skills/system/core/references/One.md")
        (self.source / "references" / "One.md").write_text("changed\n")
        self.commit()
        self.assertIn("Skill updated: core", self.sync())
        self.assertEqual(
            ["One.md", "two.md"], sorted(os.listdir(self.installed / "references"))
        )
        self.assertIn("1 unchanged", self.sync())

    def test_files_behind_a_linked_directory_are_kept(self) -> None:
        checkout = self.home / "checkout"
        (self.installed / "references").rename(checkout)
        (self.installed / "references").symlink_to(checkout)
        self.git("rm", "-rq", "skills/system/core/references")
        self.commit()
        self.assertIn("Skill skipped: core", self.sync())
        self.assertEqual(["one.md", "two.md"], sorted(os.listdir(checkout)))

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_one_broken_skill_does_not_stop_the_others(self) -> None:
        reference = self.installed / "references" / "one.md"
        reference.chmod(0)
        self.write_other("system")
        broken = self.source.with_name("broken")
        broken.mkdir()
        (broken / "SKILL.md").write_text("broken\n")
        (self.installed.parent / "broken").symlink_to(self.home / "gone")
        self.commit()
        output = self.sync()
        for line in ("skipped: core", "skipped: broken", "added: other"):
            self.assertIn(line, output)

    def test_a_removed_skill_with_a_modified_reference_is_kept(self) -> None:
        (self.installed / "references" / "one.md").write_text("mine\n")
        other = self.upstream / "skills" / "system" / "other"
        other.mkdir()
        (other / "SKILL.md").write_text("---\nname: other\n---\n")
        self.git("rm", "-rq", "skills/system/core")
        self.commit()
        self.assertIn("Orphan skipped: core", self.sync())
        self.assertTrue((self.installed / "references" / "one.md").is_file())

    def remove_upstream(self) -> None:
        self.write_other("system")
        self.git("rm", "-rq", "skills/system/core")
        self.commit()

    def write_other(self, category: str) -> None:
        other = self.upstream / "skills" / category / "other"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text("---\nname: other\n---\n")

    def test_a_removed_skill_without_local_work_is_deleted(self) -> None:
        self.remove_upstream()
        self.sync()
        self.assertFalse(self.installed.exists())

    def test_a_removed_skill_with_a_user_file_is_kept(self) -> None:
        notes = self.installed / "references" / "notes.md"
        notes.write_text("mine\n")
        self.remove_upstream()
        self.assertIn("Orphan skipped: core", self.sync())
        self.assertTrue(notes.is_file())

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_removed_skill_is_kept_when_the_check_fails(self) -> None:
        reference = self.installed / "references" / "one.md"
        reference.write_text("mine\n")
        reference.chmod(0)
        self.remove_upstream()
        self.assertIn("Orphan skipped: core", self.sync())
        self.assertTrue(reference.is_file())

    def test_edits_are_kept_when_skill_md_is_missing(self) -> None:
        (self.installed / "SKILL.md").unlink()
        reference = self.installed / "references" / "one.md"
        reference.write_text("mine\n")
        self.assertIn("Skill skipped: core", self.sync())
        self.remove_upstream()
        self.sync()
        self.assertEqual("mine\n", reference.read_text())

    @unittest.skipIf(os.geteuid() == 0, "root writes everywhere")
    def test_an_interrupted_install_recovers_after_newer_changes(self) -> None:
        scripts = self.source / "scripts"
        scripts.mkdir()
        (scripts / "run.sh").write_text("1\n")
        self.commit()
        self.sync()
        for version in ("2", "3"):
            for path in ("SKILL.md", "references/one.md", "scripts/run.sh"):
                (self.source / path).write_text(version + path)
            self.commit()
            # Alternate the read-only directory, so each run installs other files.
            blocked = self.installed / ("scripts" if version == "2" else "references")
            blocked.chmod(0o500)
            result = subprocess.run(
                [str(SYNC_SCRIPT)], env=self.environment, capture_output=True
            )
            blocked.chmod(0o700)
            self.assertNotEqual(0, result.returncode)
        (self.source / "SKILL.md").write_text("4")
        self.commit()
        self.assertIn("Skill updated: core", self.sync())
        self.assertEqual("4", (self.installed / "SKILL.md").read_text())
        self.assertNotIn("pending", self.manifest.read_text())

    def test_a_moved_skill_keeps_its_record(self) -> None:
        config = self.home / ".config" / "sparkdock" / "harness.json"
        config.parent.mkdir(parents=True)
        config.write_text(
            json.dumps({"version": 1, "enabled_skill_categories": ["extra"]})
        )
        self.write_other("system")
        (self.upstream / "skills" / "extra").mkdir()
        self.git("mv", "skills/system/core", "skills/extra/core")
        moved = self.upstream / "skills" / "extra" / "core"
        (moved / "references" / "one.md").write_text("changed\n")
        self.commit()
        self.assertIn("Skill updated: core", self.sync())
        manifest = json.loads(self.manifest.read_text())
        self.assertNotIn("core", manifest["skills"])
        self.assertIn("extra/core", manifest["optional_skills"])

    def test_an_executable_bit_is_installed(self) -> None:
        (self.source / "references" / "one.md").chmod(0o755)
        self.commit()
        self.assertIn("Skill updated: core", self.sync())
        self.assertTrue(os.access(self.installed / "references" / "one.md", os.X_OK))
        self.assertIn("unchanged", self.sync())

    def replace_directory_with_file(self) -> None:
        self.git("rm", "-rq", "skills/system/core/references")
        (self.source / "references").write_text("now a file\n")
        self.commit()

    def test_a_directory_can_become_a_file(self) -> None:
        (self.installed / "references" / ".DS_Store").write_text("")
        self.replace_directory_with_file()
        self.assertIn("Skill updated: core", self.sync())
        self.assertTrue((self.installed / "references").is_file())

    def test_a_user_file_blocks_a_directory_becoming_a_file(self) -> None:
        notes = self.installed / "references" / "notes.md"
        notes.write_text("mine\n")
        self.replace_directory_with_file()
        self.assertIn("Skill skipped: core", self.sync())
        self.assertTrue(notes.is_file())
        self.sync("--force")
        self.assertTrue((self.installed / "references").is_file())


if __name__ == "__main__":
    unittest.main()
