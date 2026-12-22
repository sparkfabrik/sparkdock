"""Integration tests for global optional skill category management."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SYNC_SCRIPT = REPO_ROOT / "bin" / "sparkdock-agents-sync"
STATUS_SCRIPT = REPO_ROOT / "bin" / "sparkdock-agents-status"
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class SkillCategoryIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.home = self.root / "home"
        self.upstream = self.root / "upstream"
        self.home.mkdir()
        self.upstream.mkdir()

        self.write_skill("system", "core")
        self.write_skill("angular", "angular-developer")
        self.write_skill("angular", "angular-new-app")
        self.write_skill("drupal", "drupal-development")
        (self.upstream / "config").mkdir()
        (self.upstream / "config" / "catalog.json").write_text(
            json.dumps(
                {
                    "skills": {
                        "core": {"description": "Required core skill"},
                        "angular-developer": {"description": "Angular development"},
                        "angular-new-app": {
                            "description": "Create Angular applications"
                        },
                        "drupal-development": {"description": "Drupal development"},
                    },
                    "agents": {},
                }
            )
            + "\n"
        )
        self.git("init", "-b", "main")
        self.git("config", "user.email", "tests@example.com")
        self.git("config", "user.name", "Sparkdock Tests")
        self.git("add", ".")
        self.git("commit", "-m", "test fixture")
        cache = self.home / ".cache" / "sparkdock" / "agent-skills"
        cache.parent.mkdir(parents=True)
        subprocess.run(
            ["git", "clone", str(self.upstream), str(cache)],
            check=True,
            text=True,
            capture_output=True,
        )

        self.environment = os.environ.copy()
        self.environment.update(
            {
                "HOME": str(self.home),
                "TERM": "dumb",
                "XDG_CONFIG_HOME": str(self.home / ".config"),
                "SPARKDOCK_AGENTS_UPSTREAM_REPO": str(self.upstream),
            }
        )

    def write_skill(self, category: str, name: str) -> None:
        skill_dir = self.upstream / "skills" / category / name
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Test skill\n---\n"
        )

    def git(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *arguments],
            cwd=self.upstream,
            check=True,
            text=True,
            capture_output=True,
        )

    def run_sync(
        self, *arguments: str, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(SYNC_SCRIPT), *arguments],
            env=self.environment,
            check=check,
            text=True,
            capture_output=True,
        )

    def read_manifest(self) -> dict[str, Any]:
        manifest_path = self.home / ".cache" / "sparkdock" / "sf-skills-manifest.json"
        return json.loads(manifest_path.read_text())

    def read_config(self) -> dict[str, Any]:
        config_path = self.home / ".config" / "sparkdock" / "harness.json"
        return json.loads(config_path.read_text())

    def test_default_sync_keeps_optional_categories_disabled(self) -> None:
        self.run_sync()

        self.assertTrue((self.home / ".agents" / "skills" / "core").is_dir())
        self.assertFalse(
            (self.home / ".agents" / "skills" / "angular-developer").exists()
        )
        manifest = self.read_manifest()
        self.assertEqual(3, manifest["version"])
        self.assertEqual(["core"], sorted(manifest["skills"]))
        self.assertNotIn("optional_skills", manifest)

        result = self.run_sync("category", "list")
        output = ANSI_ESCAPE.sub("", result.stdout).replace("│", " ")
        self.assertTrue(output.startswith("\nSkill Categories"), output)
        self.assertRegex(output, r"angular\s+optional\s+disabled\s+2")
        self.assertRegex(output, r"drupal\s+optional\s+disabled\s+1")
        self.assertRegex(output, r"system\s+required\s+always\s+1")
        self.assertIn("sf-harness-category enable <category>", output)

    def list_category(
        self, category: str, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        return self.run_sync("category", "list", category, check=check)

    @staticmethod
    def plain(result: subprocess.CompletedProcess[str]) -> str:
        return ANSI_ESCAPE.sub("", result.stdout).replace("│", " ")

    def test_category_list_shows_the_skills_of_a_disabled_category(self) -> None:
        self.run_sync()

        output = self.plain(self.list_category("angular"))

        self.assertIn("Skills in angular (disabled)", output)
        self.assertRegex(
            output, r"angular-developer\s+Angular development\s+not installed"
        )
        self.assertRegex(
            output, r"angular-new-app\s+Create Angular applications\s+not installed"
        )
        self.assertNotIn("drupal-development", output)
        self.assertIn("sf-harness-category enable angular", output)
        self.assertFalse(
            (self.home / ".config" / "sparkdock" / "harness.json").exists()
        )

    def test_category_list_shows_installed_and_disabled_skills(self) -> None:
        self.run_sync("category", "enable", "angular")
        self.run_sync("skill", "disable", "angular-new-app")

        output = self.plain(self.list_category("angular"))

        self.assertIn("Skills in angular (enabled)", output)
        self.assertRegex(output, r"angular-developer\s+Angular development\s+enabled")
        self.assertRegex(
            output, r"angular-new-app\s+Create Angular applications\s+disabled"
        )
        self.assertIn("sf-harness-skill disable <skill>", output)

    def test_category_list_shows_system_skills(self) -> None:
        self.run_sync()

        output = self.plain(self.list_category("system"))

        self.assertIn("Skills in system (always)", output)
        self.assertRegex(output, r"core\s+Required core skill\s+enabled")

    def test_category_list_counts_a_moved_skill_as_installed(self) -> None:
        self.run_sync()
        self.git("mv", "skills/system/core", "skills/angular/core")
        self.git("commit", "-m", "move core into angular")

        output = self.plain(self.list_category("angular"))

        self.assertRegex(output, r"core\s+Required core skill\s+enabled")

    def test_category_list_fails_on_a_malformed_configuration(self) -> None:
        self.run_sync()
        config = self.home / ".config" / "sparkdock" / "harness.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text('{"version": 1, "enabled_skill_categories": "angular"}\n')

        result = self.list_category("angular", check=False)

        self.assertNotEqual(0, result.returncode)
        self.assertNotIn("Skills in angular", result.stdout)

    def test_category_list_rejects_an_unknown_category(self) -> None:
        self.run_sync()

        result = self.list_category("unknown", check=False)

        self.assertEqual(2, result.returncode)
        self.assertIn("Unknown skill category: unknown", result.stderr)

    def test_status_lists_unmanaged_skill_paths(self) -> None:
        self.run_sync()
        skills_dir = self.home / ".agents" / "skills"
        unmanaged_skill = skills_dir / "custom-skill"
        unmanaged_skill.mkdir()
        (unmanaged_skill / "SKILL.md").write_text("---\nname: custom-skill\n---\n")

        external_skill = self.home / ".external" / "linked-skill"
        external_skill.mkdir(parents=True)
        (external_skill / "SKILL.md").write_text("---\nname: linked-skill\n---\n")
        (skills_dir / "linked-skill").symlink_to(
            external_skill, target_is_directory=True
        )
        (self.home / ".claude" / "skills" / "linked-skill").symlink_to(
            external_skill, target_is_directory=True
        )

        status_environment = self.environment | {"SPARKDOCK_SKIP_FETCH": "true"}
        status = subprocess.run(
            [str(STATUS_SCRIPT)],
            env=status_environment,
            check=True,
            text=True,
            capture_output=True,
        )
        output = ANSI_ESCAPE.sub("", status.stdout + status.stderr).replace("│", " ")
        self.assertIn("Unmanaged skills", output)
        # Tool columns are ordered alphabetically: claude, codex, copilot, opencode.
        self.assertRegex(
            output,
            r"custom-skill\s+-\s+~/.agents/skills/custom-skill\s+-\s+ok\s+-\s+ok",
        )
        self.assertRegex(
            output,
            r"linked-skill\s+-\s+~/.agents/skills/linked-skill"
            r"\s+->\s+~/.external/linked-skill\s+ok\s+ok\s+-\s+ok",
        )

    def add_system_skill(self, name: str) -> None:
        """Commit another system skill, so a relocation does not empty the category."""
        self.write_skill("system", name)
        self.git("add", ".")
        self.git("commit", "-m", f"add {name}")

    def relocate_skill(self, name: str, source: str, destination: str) -> None:
        """Move a skill between categories upstream, as a real reorganisation would."""
        destination_dir = self.upstream / "skills" / destination
        destination_dir.mkdir(parents=True, exist_ok=True)
        self.git(
            "mv",
            f"skills/{source}/{name}",
            f"skills/{destination}/{name}",
        )
        self.git("commit", "-m", f"move {name} to {destination}")

    def test_relocated_skill_is_reported_as_a_migration_not_an_orphan(self) -> None:
        self.add_system_skill("keeper")
        self.run_sync()
        self.assertTrue((self.home / ".agents" / "skills" / "core").is_dir())
        self.assertTrue((self.home / ".claude" / "skills" / "core").is_symlink())

        self.relocate_skill("core", "system", "security")
        result = self.run_sync()
        output = ANSI_ESCAPE.sub("", result.stdout + result.stderr)

        # Gone, which is right: the category is not enabled.
        self.assertFalse((self.home / ".agents" / "skills" / "core").exists())
        # lexists, not exists: a dangling symlink is not "gone", and exists()
        # follows the link and would report it as absent either way.
        for tool in ("claude", "copilot"):
            link = self.home / f".{tool}" / "skills" / "core"
            self.assertFalse(os.path.lexists(link), f"{tool} link survived")
        self.assertNotIn("core", self.read_manifest()["skills"])

        # Reported as what it is, with the way back.
        self.assertIn("Skill moved from system to the security category: core", output)
        self.assertIn("sf-harness-category enable security", output)
        self.assertNotIn("no longer in upstream", output)

    def test_a_modified_relocated_skill_is_kept_without_suggesting_force(self) -> None:
        self.add_system_skill("keeper")
        self.run_sync()
        skill_md = self.home / ".agents" / "skills" / "core" / "SKILL.md"
        skill_md.write_text(skill_md.read_text() + "\nlocal note\n")

        self.relocate_skill("core", "system", "security")
        result = self.run_sync()
        output = ANSI_ESCAPE.sub("", result.stdout + result.stderr)

        self.assertTrue(skill_md.is_file())
        self.assertIn("local note", skill_md.read_text())
        self.assertIn("locally modified, so it was kept: core", output)
        self.assertIn("kept, because you modified them locally", output)
        self.assertNotIn("--force", output)

    def test_a_skill_that_really_left_upstream_is_still_an_orphan(self) -> None:
        self.add_system_skill("keeper")
        self.run_sync()

        self.git("rm", "-rq", "skills/system/core")
        self.git("commit", "-m", "drop core")
        result = self.run_sync()
        output = ANSI_ESCAPE.sub("", result.stdout + result.stderr)

        self.assertIn("Orphan removed: core (no longer in upstream)", output)
        self.assertNotIn("moved from system", output)
        self.assertFalse((self.home / ".agents" / "skills" / "core").exists())

    def test_relocation_into_an_enabled_category_transfers_ownership(self) -> None:
        self.add_system_skill("keeper")
        self.run_sync("category", "enable", "angular")
        self.relocate_skill("core", "system", "angular")

        self.run_sync()

        # Still installed, now owned by the category rather than by system.
        self.assertTrue((self.home / ".agents" / "skills" / "core").is_dir())
        manifest = self.read_manifest()
        self.assertNotIn("core", manifest["skills"])
        self.assertIn("angular/core", manifest["optional_skills"])

    def test_status_reports_a_move_into_system_before_the_sync_applies_it(
        self,
    ) -> None:
        self.add_system_skill("keeper")
        self.run_sync("category", "enable", "angular")
        self.relocate_skill("angular-developer", "angular", "system")

        # Status refreshes the cache but does not sync, so this is the window
        # where the skill sits upstream in a different category than the
        # manifest records. run_status() pins the cache with SPARKDOCK_SKIP_FETCH,
        # which would hide the move, so let this one fetch as it does in real use.
        status = subprocess.run(
            [str(STATUS_SCRIPT)],
            env=self.environment,
            check=True,
            text=True,
            capture_output=True,
        )
        output = ANSI_ESCAPE.sub("", status.stdout + status.stderr).replace("│", " ")

        self.assertRegex(output, r"angular-developer\s+migrated\s+moved to system")
        self.assertNotIn("removed from upstream", output)

    def test_status_shows_a_relocated_skill_as_migrated(self) -> None:
        self.add_system_skill("keeper")
        self.run_sync()
        skill_md = self.home / ".agents" / "skills" / "core" / "SKILL.md"
        skill_md.write_text(skill_md.read_text() + "\nlocal note\n")
        self.relocate_skill("core", "system", "security")
        self.run_sync()

        output = self.run_status()

        self.assertRegex(output, r"core\s+migrated\s+moved to security")
        self.assertNotIn("removed from upstream", output)
        self.assertIn("Some skills moved to another category", output)

    def run_status(self) -> str:
        status = subprocess.run(
            [str(STATUS_SCRIPT)],
            env=self.environment | {"SPARKDOCK_SKIP_FETCH": "true"},
            check=True,
            text=True,
            capture_output=True,
        )
        return ANSI_ESCAPE.sub("", status.stdout + status.stderr).replace("│", " ")

    def test_codex_reads_skills_natively_and_old_links_are_removed(self) -> None:
        skills = self.home / ".codex" / "skills"
        skills.mkdir(parents=True)
        old = skills / "core"
        old.symlink_to(self.home / ".agents" / "skills" / "core")
        mine = skills / "mine"
        mine.symlink_to(self.home)

        self.run_sync()

        self.assertFalse(old.is_symlink())
        self.assertTrue(mine.is_symlink())
        self.assertRegex(self.run_status(), r"core\s+managed\s+up to date\s+.*\s+ok")
        self.assertIn("CODEX", self.run_status())

    def test_codex_bundled_skills_are_left_alone(self) -> None:
        bundled = self.home / ".codex" / "skills" / ".system" / "bundled"
        bundled.mkdir(parents=True)
        (bundled / "SKILL.md").write_text("---\nname: bundled\n---\n")

        self.run_sync()

        self.assertTrue((bundled / "SKILL.md").is_file())

    def test_enable_and_disable_are_idempotent(self) -> None:
        self.run_sync("category", "enable", "angular")
        self.run_sync("category", "enable", "angular")

        self.assertEqual(["angular"], self.read_config()["enabled_skill_categories"])
        manifest = self.read_manifest()
        self.assertEqual(
            ["angular/angular-developer", "angular/angular-new-app"],
            sorted(manifest["optional_skills"]),
        )
        for skill_name in ("angular-developer", "angular-new-app"):
            self.assertTrue((self.home / ".agents" / "skills" / skill_name).is_dir())
            self.assertTrue(
                (self.home / ".claude" / "skills" / skill_name).is_symlink()
            )
            self.assertTrue(
                (self.home / ".copilot" / "skills" / skill_name).is_symlink()
            )

        self.run_sync("category", "disable", "angular")
        self.run_sync("category", "disable", "angular")

        self.assertEqual([], self.read_config()["enabled_skill_categories"])
        self.assertEqual({}, self.read_manifest()["optional_skills"])
        self.assertFalse(
            (self.home / ".agents" / "skills" / "angular-developer").exists()
        )

    def test_disable_preserves_local_modifications_without_force(self) -> None:
        self.run_sync("category", "enable", "angular")
        skill_file = self.home / ".agents" / "skills" / "angular-developer" / "SKILL.md"
        skill_file.write_text(skill_file.read_text() + "\nLocal change\n")

        result = self.run_sync("category", "disable", "angular")
        self.assertIn("locally modified", result.stderr)
        self.assertTrue(skill_file.exists())
        self.assertIn(
            "angular/angular-developer", self.read_manifest()["optional_skills"]
        )

        status_environment = self.environment | {"SPARKDOCK_SKIP_FETCH": "true"}
        status = subprocess.run(
            [str(STATUS_SCRIPT)],
            env=status_environment,
            check=True,
            text=True,
            capture_output=True,
        )
        output = ANSI_ESCAPE.sub("", status.stdout + status.stderr).replace("│", " ")
        self.assertRegex(
            output,
            r"angular\s+optional\s+disabled\s+1/2\s+preserved conflict",
        )
        self.assertIn("Skills: angular (disabled, preserved)", output)

        self.run_sync("category", "disable", "angular", "--force")
        self.assertFalse(skill_file.exists())
        self.assertEqual({}, self.read_manifest()["optional_skills"])

    def test_invalid_actions_do_not_change_configuration(self) -> None:
        unknown = self.run_sync("category", "enable", "unknown", check=False)
        self.assertEqual(2, unknown.returncode)
        self.assertFalse(
            (self.home / ".config" / "sparkdock" / "harness.json").exists()
        )

        required = self.run_sync("category", "disable", "system", check=False)
        self.assertEqual(2, required.returncode)
        self.assertFalse(
            (self.home / ".config" / "sparkdock" / "harness.json").exists()
        )

    def test_name_collision_fails_before_configuration_change(self) -> None:
        self.write_skill("react", "core")
        self.git("add", ".")
        self.git("commit", "-m", "add collision")

        result = self.run_sync("category", "enable", "react", check=False)

        self.assertEqual(1, result.returncode)
        self.assertIn("Skill name collision", result.stderr)
        self.assertFalse(
            (self.home / ".config" / "sparkdock" / "harness.json").exists()
        )
        self.assertFalse((self.home / ".agents" / "skills").exists())

    def test_v2_system_manifest_is_preserved_during_migration(self) -> None:
        source = self.upstream / "skills" / "system" / "core" / "SKILL.md"
        target = self.home / ".agents" / "skills" / "core" / "SKILL.md"
        target.parent.mkdir(parents=True)
        target.write_text(source.read_text())
        sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
        manifest_path = self.home / ".cache" / "sparkdock" / "sf-skills-manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        system_entry = {
            "sha256": sha256,
            "installed_at": "2026-01-01T00:00:00Z",
            "source_commit": "legacy",
        }
        manifest_path.write_text(
            json.dumps({"version": 2, "skills": {"core": system_entry}, "agents": {}})
            + "\n"
        )

        self.run_sync("category", "enable", "angular")

        manifest = self.read_manifest()
        self.assertEqual(3, manifest["version"])
        self.assertEqual(system_entry, manifest["skills"]["core"])
        self.assertEqual(
            ["angular/angular-developer", "angular/angular-new-app"],
            sorted(manifest["optional_skills"]),
        )

    def commit_upstream(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-m", message)

    def write_upstream_file(self, relative_path: str, text: str) -> Path:
        """Write a file of the system skill `core` upstream, without committing."""
        path = self.upstream / "skills" / "system" / "core" / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def installed(self, relative_path: str) -> Path:
        return self.home / ".agents" / "skills" / "core" / relative_path

    def sync_output(self, *arguments: str) -> str:
        result = self.run_sync(*arguments)
        return result.stdout + result.stderr

    def install_core_with_a_reference(self) -> None:
        self.write_upstream_file("references/guide.md", "version 1\n")
        self.commit_upstream("add a reference")
        self.run_sync()

    def test_sync_installs_a_change_outside_skill_md(self) -> None:
        self.install_core_with_a_reference()
        installed_commit = self.read_manifest()["skills"]["core"]["source_commit"]

        self.write_upstream_file("references/guide.md", "version 2\n")
        self.commit_upstream("change the reference only")

        self.assertIn("Skill updated: core", self.sync_output())
        self.assertEqual(
            "version 2\n", self.installed("references/guide.md").read_text()
        )
        self.assertNotEqual(
            installed_commit, self.read_manifest()["skills"]["core"]["source_commit"]
        )
        self.assertNotIn("Skill updated", self.sync_output())

    def test_sync_installs_an_added_file_a_dotfile_and_an_executable_bit(self) -> None:
        script = self.write_upstream_file("scripts/run.sh", "#!/bin/sh\n")
        self.commit_upstream("add a script")
        self.run_sync()
        self.assertFalse(os.access(self.installed("scripts/run.sh"), os.X_OK))

        script.chmod(0o755)
        self.write_upstream_file("references/new.md", "new\n")
        self.write_upstream_file(".config", "dotfile\n")
        self.commit_upstream("add files and an executable bit")

        self.assertIn("Skill updated: core", self.sync_output())
        self.assertTrue(os.access(self.installed("scripts/run.sh"), os.X_OK))
        self.assertEqual("new\n", self.installed("references/new.md").read_text())
        self.assertEqual("dotfile\n", self.installed(".config").read_text())
        self.assertNotIn("Skill updated", self.sync_output())

    def test_sync_keeps_files_that_exist_only_locally(self) -> None:
        self.install_core_with_a_reference()
        local_files = [
            self.installed("notes.md"),
            self.installed("scripts/__pycache__/run.pyc"),
        ]
        for local_file in local_files:
            local_file.parent.mkdir(parents=True, exist_ok=True)
            local_file.write_text("local\n")

        self.assertNotIn("Skill updated", self.sync_output())

        self.write_upstream_file("references/guide.md", "version 2\n")
        self.commit_upstream("change the reference")
        self.assertIn("Skill updated: core", self.sync_output())
        for local_file in local_files:
            self.assertEqual("local\n", local_file.read_text())

    def test_sync_keeps_a_file_that_upstream_removed(self) -> None:
        self.install_core_with_a_reference()
        (
            self.upstream / "skills" / "system" / "core" / "references" / "guide.md"
        ).unlink()
        self.commit_upstream("remove the reference")

        self.assertNotIn("Skill updated", self.sync_output())
        self.assertTrue(self.installed("references/guide.md").exists())

    def test_modified_skill_md_blocks_the_update_of_the_other_files(self) -> None:
        self.install_core_with_a_reference()
        skill_file = self.installed("SKILL.md")
        skill_file.write_text(skill_file.read_text() + "\nLocal change\n")
        self.installed("references/guide.md").write_text("local\n")

        self.write_upstream_file("references/guide.md", "version 2\n")
        self.commit_upstream("change the reference")

        self.assertIn("locally modified", self.sync_output())
        self.assertEqual("local\n", self.installed("references/guide.md").read_text())

        self.run_sync("--force")
        self.assertEqual(
            "version 2\n", self.installed("references/guide.md").read_text()
        )

    def test_sync_completes_a_skill_copied_only_in_part(self) -> None:
        self.install_core_with_a_reference()
        skill_file = self.write_upstream_file(
            "SKILL.md", "---\nname: core\ndescription: Changed\n---\n"
        )
        self.write_upstream_file("references/guide.md", "version 2\n")
        self.commit_upstream("change both files")
        # An interrupted update: SKILL.md is the new one, the reference is not.
        self.installed("SKILL.md").write_text(skill_file.read_text())

        self.run_sync()
        self.assertEqual(
            "version 2\n", self.installed("references/guide.md").read_text()
        )

    def block_the_reference(self) -> Path:
        """Put a local directory where upstream ships a file, so a copy fails."""
        blocked = self.installed("references/guide.md")
        blocked.unlink()
        blocked.mkdir()
        (blocked / "keep.md").write_text("local\n")
        return blocked

    def assert_copy_failed_and_sync_went_on(self, output: str) -> None:
        self.assertIn("Skill copy failed: core", output)
        self.assertIn("1 failed", output)
        self.assertTrue((self.home / ".agents" / "skills" / "other").is_dir())

    def test_a_skill_that_cannot_be_copied_does_not_stop_the_sync(self) -> None:
        self.install_core_with_a_reference()
        blocked = self.block_the_reference()
        self.add_system_skill("other")

        self.assert_copy_failed_and_sync_went_on(self.sync_output())
        self.assertEqual("local\n", (blocked / "keep.md").read_text())

    def test_an_update_that_cannot_be_copied_does_not_stop_the_sync(self) -> None:
        self.install_core_with_a_reference()
        installed_sha = self.read_manifest()["skills"]["core"]["sha256"]
        blocked = self.block_the_reference()
        self.write_upstream_file(
            "SKILL.md", "---\nname: core\ndescription: Changed\n---\n"
        )
        self.commit_upstream("change SKILL.md")
        self.add_system_skill("other")

        self.assert_copy_failed_and_sync_went_on(self.sync_output())
        self.assertEqual(
            installed_sha, self.read_manifest()["skills"]["core"]["sha256"]
        )

        # Once the obstacle is gone, the next sync completes the update.
        (blocked / "keep.md").unlink()
        blocked.rmdir()
        self.run_sync()
        self.assertIn("Changed", self.installed("SKILL.md").read_text())
        self.assertEqual(
            "version 1\n", self.installed("references/guide.md").read_text()
        )
        self.assertNotEqual(
            installed_sha, self.read_manifest()["skills"]["core"]["sha256"]
        )
        self.assertNotIn("Skill updated", self.sync_output())

    def test_a_forced_update_that_cannot_be_copied_does_not_stop_the_sync(self) -> None:
        self.install_core_with_a_reference()
        self.block_the_reference()
        self.installed("SKILL.md").write_text("Local change\n")
        self.add_system_skill("other")

        self.assert_copy_failed_and_sync_went_on(self.sync_output("--force"))

    def test_a_first_install_that_cannot_be_copied_does_not_stop_the_sync(self) -> None:
        # A regular file sits where the skill directory belongs.
        skills_dir = self.home / ".agents" / "skills"
        skills_dir.mkdir(parents=True)
        (skills_dir / "core").write_text("not a directory\n")
        self.add_system_skill("other")

        self.assert_copy_failed_and_sync_went_on(self.sync_output())
        self.assertNotIn("core", self.read_manifest()["skills"])

        (skills_dir / "core").unlink()
        self.assertIn("Skill added: core", self.sync_output())

    def test_a_folder_without_skill_md_that_cannot_be_copied_does_not_stop_the_sync(
        self,
    ) -> None:
        # A directory sits where SKILL.md belongs.
        self.installed("SKILL.md").mkdir(parents=True)
        self.add_system_skill("other")

        self.assert_copy_failed_and_sync_went_on(self.sync_output())
        self.assertNotIn("core", self.read_manifest()["skills"])

    def test_optional_skill_gets_a_change_outside_skill_md(self) -> None:
        reference = (
            self.upstream / "skills" / "angular" / "angular-developer" / "guide.md"
        )
        reference.write_text("version 1\n")
        self.commit_upstream("add a reference to an optional skill")
        self.run_sync("category", "enable", "angular")

        reference.write_text("version 2\n")
        self.commit_upstream("change the reference only")

        self.assertIn("Skill updated: angular-developer", self.sync_output())
        installed = self.home / ".agents" / "skills" / "angular-developer" / "guide.md"
        self.assertEqual("version 2\n", installed.read_text())

    def test_sync_leaves_the_other_files_of_a_symlinked_skill_alone(self) -> None:
        self.install_core_with_a_reference()
        # The skill directory is a link to a copy kept elsewhere, such as a
        # checkout under development.
        skill_dir = self.home / ".agents" / "skills" / "core"
        checkout = self.home / "checkout" / "core"
        checkout.parent.mkdir()
        skill_dir.rename(checkout)
        skill_dir.symlink_to(checkout)
        (checkout / "references" / "guide.md").write_text("work in progress\n")

        self.assertNotIn("Skill updated", self.sync_output())
        self.assertEqual(
            "work in progress\n", (checkout / "references" / "guide.md").read_text()
        )
        self.assertTrue(skill_dir.is_symlink())

    def test_a_file_renamed_only_in_case_does_not_update_on_every_sync(self) -> None:
        self.install_core_with_a_reference()
        self.git(
            "mv",
            "skills/system/core/references/guide.md",
            "skills/system/core/references/GUIDE.md",
        )
        self.git("commit", "-m", "rename the reference only in case")

        # A file system that ignores case already has the file; one that does
        # not installs it under the new name once.
        self.run_sync()
        self.assertNotIn("Skill updated", self.sync_output())
        self.assertEqual(
            "version 1\n", self.installed("references/GUIDE.md").read_text()
        )

    def upstream_core(self, relative_path: str) -> Path:
        return self.upstream / "skills" / "system" / "core" / relative_path

    def test_sync_installs_a_new_and_a_retargeted_symlink(self) -> None:
        self.write_upstream_file("references/other.md", "other\n")
        self.install_core_with_a_reference()

        self.upstream_core("references/alias.md").symlink_to("guide.md")
        self.upstream_core("docs").symlink_to("references")
        self.commit_upstream("add symlinks only")
        self.assertIn("Skill updated: core", self.sync_output())
        self.assertEqual("guide.md", os.readlink(self.installed("references/alias.md")))
        self.assertEqual("references", os.readlink(self.installed("docs")))
        self.assertNotIn("Skill updated", self.sync_output())

        self.upstream_core("references/alias.md").unlink()
        self.upstream_core("references/alias.md").symlink_to("other.md")
        self.commit_upstream("retarget a symlink only")
        self.assertIn("Skill updated: core", self.sync_output())
        self.assertEqual("other.md", os.readlink(self.installed("references/alias.md")))
        self.assertNotIn("Skill updated", self.sync_output())

    def test_a_symlink_that_becomes_a_file_does_not_overwrite_its_target(self) -> None:
        self.upstream_core("references").mkdir()
        self.upstream_core("references/alias.md").symlink_to("guide.md")
        self.install_core_with_a_reference()

        self.upstream_core("references/alias.md").unlink()
        self.write_upstream_file("references/alias.md", "a file now\n")
        self.commit_upstream("turn the symlink into a file")

        self.assertIn("Skill updated: core", self.sync_output())
        self.assertFalse(self.installed("references/alias.md").is_symlink())
        self.assertEqual(
            "a file now\n", self.installed("references/alias.md").read_text()
        )
        self.assertEqual(
            "version 1\n", self.installed("references/guide.md").read_text()
        )
        self.assertNotIn("Skill updated", self.sync_output())

    def test_sync_does_not_write_through_a_symlink_in_the_install(self) -> None:
        self.install_core_with_a_reference()
        # The user replaced a file of the skill with a link to a file of theirs.
        own_file = self.home / "own.md"
        own_file.write_text("own\n")
        self.installed("references/guide.md").unlink()
        self.installed("references/guide.md").symlink_to(own_file)

        self.assertIn("Skill updated: core", self.sync_output())
        self.assertEqual("own\n", own_file.read_text())
        self.assertFalse(self.installed("references/guide.md").is_symlink())
        self.assertEqual(
            "version 1\n", self.installed("references/guide.md").read_text()
        )
        self.assertNotIn("Skill updated", self.sync_output())

    def test_a_symlink_that_becomes_a_file_with_the_same_content_is_replaced(
        self,
    ) -> None:
        self.upstream_core("references").mkdir()
        self.upstream_core("references/alias.md").symlink_to("guide.md")
        self.install_core_with_a_reference()

        self.upstream_core("references/alias.md").unlink()
        self.write_upstream_file("references/alias.md", "version 1\n")
        self.commit_upstream("turn the symlink into a copy of its target")

        self.assertIn("Skill updated: core", self.sync_output())
        self.assertFalse(self.installed("references/alias.md").is_symlink())
        self.assertEqual(
            "version 1\n", self.installed("references/alias.md").read_text()
        )
        self.assertNotIn("Skill updated", self.sync_output())

    def test_sync_replaces_a_symlinked_folder_without_writing_into_it(self) -> None:
        self.install_core_with_a_reference()
        # The user replaced a folder of the skill with a link to one of theirs.
        own_folder = self.home / "own"
        own_folder.mkdir()
        (own_folder / "guide.md").write_text("own\n")
        self.installed("references/guide.md").unlink()
        self.installed("references").rmdir()
        self.installed("references").symlink_to(own_folder)

        self.assertIn("Skill updated: core", self.sync_output())
        self.assertEqual("own\n", (own_folder / "guide.md").read_text())
        self.assertFalse(self.installed("references").is_symlink())
        self.assertEqual(
            "version 1\n", self.installed("references/guide.md").read_text()
        )
        self.assertNotIn("Skill updated", self.sync_output())

    def test_a_symlink_that_cannot_be_removed_is_not_written_through(self) -> None:
        self.install_core_with_a_reference()
        own_file = self.home / "own.md"
        own_file.write_text("own\n")
        self.installed("references/guide.md").unlink()
        self.installed("references/guide.md").symlink_to(own_file)
        # A read-only folder keeps the link from being removed. Root ignores
        # the mode and replaces the link, which leaves the file alone as well.
        references = self.installed("references")
        references.chmod(0o555)
        self.addCleanup(references.chmod, 0o755)

        self.run_sync()
        self.assertEqual("own\n", own_file.read_text())

    def manifest_entries_of(self, name: str) -> list[str]:
        """Return every manifest entry that holds the skill, as section/key."""
        manifest = self.read_manifest()
        found = [f"skills/{name}"] if name in manifest.get("skills", {}) else []
        found += [
            f"optional_skills/{key}"
            for key in sorted(manifest.get("optional_skills", {}))
            if key.split("/")[-1] == name
        ]
        return found

    def test_a_moved_skill_stays_managed_when_its_copy_fails(self) -> None:
        self.install_core_with_a_reference()
        self.run_sync("category", "enable", "angular")
        self.block_the_reference()
        self.add_system_skill("other")
        self.relocate_skill("core", "system", "angular")

        self.assert_copy_failed_and_sync_went_on(self.sync_output())
        self.assertEqual(
            ["optional_skills/angular/core"], self.manifest_entries_of("core")
        )

    def test_a_moved_skill_keeps_its_owner_when_its_forced_copy_fails(self) -> None:
        self.install_core_with_a_reference()
        self.run_sync("category", "enable", "angular")
        blocked = self.block_the_reference()
        self.installed("SKILL.md").write_text("Local change\n")
        self.add_system_skill("other")
        self.relocate_skill("core", "system", "angular")

        self.assert_copy_failed_and_sync_went_on(self.sync_output("--force"))
        self.assertEqual(["skills/core"], self.manifest_entries_of("core"))

        # Once the copy works, the ownership moves.
        (blocked / "keep.md").unlink()
        blocked.rmdir()
        self.run_sync("--force")
        self.assertEqual(
            ["optional_skills/angular/core"], self.manifest_entries_of("core")
        )
        self.assertEqual(
            "version 1\n", self.installed("references/guide.md").read_text()
        )

    def test_a_skill_moved_to_system_keeps_its_owner_when_its_forced_copy_fails(
        self,
    ) -> None:
        skills_dir = self.home / ".agents" / "skills"
        upstream_guide = (
            self.upstream / "skills" / "angular" / "angular-developer" / "guide.md"
        )
        upstream_guide.write_text("version 1\n")
        self.commit_upstream("add a reference to an optional skill")
        self.run_sync("category", "enable", "angular")
        # A local directory where upstream ships a file, and a local change.
        blocked = skills_dir / "angular-developer" / "guide.md"
        blocked.unlink()
        blocked.mkdir()
        (skills_dir / "angular-developer" / "SKILL.md").write_text("Local change\n")
        self.relocate_skill("angular-developer", "angular", "system")

        output = self.sync_output("--force")
        self.assertIn("Skill copy failed: angular-developer", output)
        self.assertEqual(
            ["optional_skills/angular/angular-developer"],
            self.manifest_entries_of("angular-developer"),
        )

        blocked.rmdir()
        self.run_sync("--force")
        self.assertEqual(
            ["skills/angular-developer"], self.manifest_entries_of("angular-developer")
        )

    def test_a_skill_without_a_manifest_entry_is_registered_when_its_copy_fails(
        self,
    ) -> None:
        self.install_core_with_a_reference()
        (self.home / ".cache" / "sparkdock" / "sf-skills-manifest.json").unlink()
        self.block_the_reference()
        self.add_system_skill("other")

        self.assert_copy_failed_and_sync_went_on(self.sync_output())
        self.assertEqual(["skills/core"], self.manifest_entries_of("core"))

    def make_core_private(self) -> dict[str, int]:
        """Restrict the installed skill to its owner and return the modes."""
        wanted = {
            "": 0o700,
            "references": 0o700,
            "references/guide.md": 0o600,
            "SKILL.md": 0o600,
        }
        for relative_path, mode in wanted.items():
            self.installed(relative_path).chmod(mode)
        return wanted

    def modes_of_core(self, relative_paths: Any) -> dict[str, int]:
        return {
            relative_path: self.installed(relative_path).stat().st_mode & 0o777
            for relative_path in relative_paths
        }

    def test_sync_keeps_the_modes_of_a_private_skill(self) -> None:
        self.install_core_with_a_reference()
        private = self.make_core_private()

        # A change outside SKILL.md.
        self.write_upstream_file("references/guide.md", "version 2\n")
        self.commit_upstream("change the reference only")
        self.assertIn("Skill updated: core", self.sync_output())
        self.assertEqual(
            "version 2\n", self.installed("references/guide.md").read_text()
        )
        self.assertEqual(private, self.modes_of_core(private))

        # A change of SKILL.md, with a new folder next to the private ones.
        self.write_upstream_file(
            "SKILL.md", "---\nname: core\ndescription: Changed\n---\n"
        )
        self.write_upstream_file("extra/new.md", "new\n")
        self.commit_upstream("change SKILL.md and add a folder")
        self.assertIn("Skill updated: core", self.sync_output())
        self.assertEqual("new\n", self.installed("extra/new.md").read_text())
        self.assertEqual(private, self.modes_of_core(private))
        self.assertNotIn("Skill updated", self.sync_output())

    def test_sync_adds_the_executable_bit_to_a_private_file(self) -> None:
        script = self.write_upstream_file("scripts/run.sh", "#!/bin/sh\n")
        self.commit_upstream("add a script")
        self.run_sync()
        installed = self.installed("scripts/run.sh")
        installed.chmod(0o600)

        script.chmod(0o755)
        self.commit_upstream("make the script executable")
        self.run_sync()
        mode = installed.stat().st_mode & 0o777
        self.assertTrue(mode & 0o100, oct(mode))
        # Still not readable or writable by anyone else.
        self.assertFalse(mode & 0o066, oct(mode))
        self.assertNotIn("Skill updated", self.sync_output())

    def test_sync_keeps_an_executable_bit_the_user_added(self) -> None:
        self.write_upstream_file("scripts/run.sh", "#!/bin/sh\n")
        self.commit_upstream("add a script that is not executable")
        self.run_sync()
        installed = self.installed("scripts/run.sh")
        installed.chmod(0o755)

        self.assertNotIn("Skill updated", self.sync_output())
        self.assertTrue(installed.stat().st_mode & 0o100)

        # Also when the skill is copied again for another reason.
        self.write_upstream_file("references/guide.md", "version 1\n")
        self.commit_upstream("add a reference")
        self.assertIn("Skill updated: core", self.sync_output())
        self.assertTrue(installed.stat().st_mode & 0o100)


if __name__ == "__main__":
    unittest.main()
