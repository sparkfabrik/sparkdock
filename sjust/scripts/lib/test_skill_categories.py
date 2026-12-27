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
        migrated = dict(manifest["skills"]["core"])
        self.assertEqual({"SKILL.md"}, set(migrated.pop("files")))
        self.assertEqual(system_entry, migrated)
        self.assertEqual(
            ["angular/angular-developer", "angular/angular-new-app"],
            sorted(manifest["optional_skills"]),
        )


if __name__ == "__main__":
    unittest.main()
