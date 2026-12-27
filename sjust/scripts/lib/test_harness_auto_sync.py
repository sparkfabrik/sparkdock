"""Integration tests for the automatic harness sync."""

from __future__ import annotations

import fcntl
import json
import subprocess
import unittest
from pathlib import Path

from test_skill_files import REPO_ROOT, STATUS_SCRIPT, SYNC_SCRIPT, SkillFilesFixture

CHECK_SCRIPT = REPO_ROOT / "bin" / "sparkdock-check-updates"


class HarnessAutoSyncTest(SkillFilesFixture):
    def setUp(self) -> None:
        super().setUp()
        self.cache = self.home / ".cache" / "sparkdock"
        self.log = self.cache / "harness-sync.log"
        self.environment |= {"SPARKDOCK_AGENTS_RETRY_DELAY": "0"}

    def record(self) -> dict:
        return json.loads((self.cache / "harness-sync.json").read_text())

    def publish(self, text: str) -> None:
        (self.source / "references" / "one.md").write_text(text)
        self.commit()

    def installed_text(self) -> str:
        return (self.installed / "references" / "one.md").read_text()

    def run_raw(self, script: Path, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(script), *arguments],
            env=self.environment,
            text=True,
            capture_output=True,
        )

    def configure(self, **settings: object) -> None:
        path = self.home / ".config" / "sparkdock" / "harness.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, **settings}))

    def test_auto_installs_updates_silently(self) -> None:
        self.publish("changed\n")
        self.assertEqual("", self.sync("--auto"))
        self.assertEqual("changed\n", self.installed_text())
        self.assertEqual("auto", self.record()["last_sync"]["mode"])
        self.assertIn("Skill updated: core", self.log.read_text())
        self.assertNotIn("\x1b", self.log.read_text())

    def test_auto_does_nothing_without_updates(self) -> None:
        before = self.record()["last_sync"]
        self.sync("--auto")
        self.assertEqual(before, self.record()["last_sync"])
        self.assertEqual("current", self.record()["last_run"]["result"])

    def test_auto_keeps_and_reports_local_changes(self) -> None:
        (self.installed / "SKILL.md").write_text("mine\n")
        self.publish("changed\n")
        self.sync("--auto")
        self.assertEqual("mine\n", (self.installed / "SKILL.md").read_text())
        self.assertEqual(["core"], self.record()["last_sync"]["skipped"])
        self.assertIn(
            "Skipped, locally modified: core", self.run_script(STATUS_SCRIPT)
        )

    def test_auto_can_be_turned_off(self) -> None:
        self.configure(auto_sync=False)
        self.publish("changed\n")
        self.sync("--auto")
        self.assertEqual("one\n", self.installed_text())
        self.assertIn("Automatic sync: off", self.run_script(STATUS_SCRIPT))
        self.sync()
        self.assertEqual("changed\n", self.installed_text())

    def test_auto_stops_on_an_invalid_setting(self) -> None:
        self.configure(auto_sync="no")
        self.publish("changed\n")
        self.assertEqual(2, self.run_raw(SYNC_SCRIPT, "--auto").returncode)
        self.assertEqual("one\n", self.installed_text())

    def test_auto_rejects_force(self) -> None:
        self.assertEqual(
            2, self.run_raw(SYNC_SCRIPT, "--auto", "--force").returncode
        )

    def test_auto_offline_is_not_a_failure(self) -> None:
        self.upstream.rename(self.upstream.with_name("gone"))
        self.sync("--auto")
        self.assertEqual("offline", self.record()["last_run"]["result"])

    def test_a_manual_offline_sync_reports_no_updates(self) -> None:
        gone = self.upstream.with_name("gone")
        self.upstream.rename(gone)
        self.assertEqual(1, self.run_raw(SYNC_SCRIPT).returncode)
        gone.rename(self.upstream)
        self.assertEqual("offline", self.record()["last_run"]["result"])
        self.assertEqual(1, self.run_raw(CHECK_SCRIPT, "agents").returncode)

    def test_a_broken_cache_is_a_failure_not_offline(self) -> None:
        for name in ("index.lock", "refs/remotes/origin/main.lock"):
            self.publish(name)
            lock = self.cache / "agent-skills" / ".git" / name
            lock.touch()
            self.assertEqual(1, self.run_raw(SYNC_SCRIPT, "--auto").returncode)
            self.assertEqual("failed", self.record()["last_run"]["result"])
            lock.unlink()
        self.assertIn("Last check:", self.run_script(STATUS_SCRIPT))

    def test_status_leaves_the_cache_alone_during_a_sync(self) -> None:
        self.publish("changed\n")
        head = self.cache / "agent-skills" / ".git" / "refs" / "heads" / "main"
        before = head.read_text()
        with (self.cache / "harness-sync.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.run_script(STATUS_SCRIPT)
            self.assertEqual(before, head.read_text())
        self.run_script(STATUS_SCRIPT)
        self.assertNotEqual(before, head.read_text())

    def test_an_interrupted_sync_is_retried(self) -> None:
        self.publish("changed\n")
        references = self.installed / "references"
        references.chmod(0o500)
        self.assertNotEqual(0, self.run_raw(SYNC_SCRIPT, "--auto").returncode)
        references.chmod(0o700)
        self.assertEqual("failed", self.record()["last_run"]["result"])
        self.assertEqual(0, self.run_raw(CHECK_SCRIPT, "agents").returncode)

        self.sync("--auto")
        self.assertEqual("changed\n", self.installed_text())
        self.assertEqual(1, self.run_raw(CHECK_SCRIPT, "agents").returncode)

    def test_status_does_not_hide_updates(self) -> None:
        self.publish("changed\n")
        self.run_script(STATUS_SCRIPT)
        self.assertEqual(0, self.run_raw(CHECK_SCRIPT, "agents").returncode)
        self.sync("--auto")
        self.assertEqual("changed\n", self.installed_text())

    def test_runs_do_not_overlap(self) -> None:
        self.publish("changed\n")
        with (self.cache / "harness-sync.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.sync("--auto")
            self.assertEqual("one\n", self.installed_text())
            self.environment |= {"SPARKDOCK_AGENTS_LOCK_WAIT": "0"}
            self.assertEqual(1, self.run_raw(SYNC_SCRIPT).returncode)
        self.sync()
        self.assertEqual("changed\n", self.installed_text())


if __name__ == "__main__":
    unittest.main()
