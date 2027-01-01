"""Tests for the terminal Ansible output and run_ansible_playbook."""

from __future__ import annotations

import os
import pty
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
UTILS = REPO_ROOT / "bin" / "common" / "utils.sh"

PLAYBOOK = """
- name: Test play
  hosts: localhost
  connection: local
  gather_facts: false
  tasks:
    - name: Unchanged task
      command: echo hidden-output
      changed_when: false
    - name: Skipped task
      command: echo never
      when: false
    - name: Slow change
      command: sleep 1.5
    - name: Loop change
      command: echo {{ item }}
      loop: [one, two]
      changed_when: item == 'two'
    - name: Show a message
      debug:
        msg: [first line, [nested line]]
    - name: Hidden secret
      command: echo top-secret
      no_log: true
    - name: Tolerated failure
      command: "false"
      ignore_errors: true
    - name: Broken task
      shell: echo the-reason >&2; exit 3
      when: break_it | default(false) | bool
"""


class AnsibleOutputTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.log = self.home / ".cache" / "sparkdock" / "ansible.log"
        (self.home / "play.yml").write_text(PLAYBOOK)
        drop = ("CI", "GITHUB_ACTIONS", "RUNNER_OS", "CIRRUS_CI", "SPARKDOCK_VERBOSE")
        self.env = {
            key: value
            for key, value in os.environ.items()
            if key not in drop and not key.startswith("ANSIBLE_")
        }
        self.env |= {"HOME": str(self.home), "TERM": "xterm-256color"}

    def command(self, *args: str) -> list[str]:
        body = f'set -euo pipefail\nsource "{UTILS}"\nrun_ansible_playbook "$@"'
        return ["bash", "-c", body, "bash", *args]


class WrapperTest(AnsibleOutputTestCase):
    """run_ansible_playbook, with a stub that prints what it received."""

    def setUp(self) -> None:
        super().setUp()
        stub = self.home / "bin" / "ansible-playbook"
        stub.parent.mkdir()
        stub.write_text(
            '#!/bin/sh\necho "callback=${ANSIBLE_STDOUT_CALLBACK:-none} args=$*"\n'
        )
        stub.chmod(0o755)
        self.env["PATH"] = f"{stub.parent}:{self.env['PATH']}"

    def run_stub(self, **env: str) -> str:
        return subprocess.run(
            self.command("play.yml"),
            env=self.env | env,
            stdin=subprocess.DEVNULL,
            check=True,
            text=True,
            capture_output=True,
        ).stdout.strip()

    def test_selects_the_terminal_output(self) -> None:
        self.assertEqual(self.run_stub(), "callback=sparkdock_terminal args=play.yml")

    def test_ci_and_verbose_use_the_standard_output(self) -> None:
        for env in ({"CI": "true"}, {"SPARKDOCK_VERBOSE": "1"}):
            with self.subTest(env=env):
                self.assertEqual(self.run_stub(**env), "callback=none args=-v play.yml")

    def test_keeps_the_callback_of_the_caller(self) -> None:
        self.assertEqual(
            self.run_stub(ANSIBLE_STDOUT_CALLBACK="sparkdock"),
            "callback=sparkdock args=play.yml",
        )


@unittest.skipUnless(shutil.which("ansible-playbook"), "ansible is not installed")
class TerminalOutputTest(AnsibleOutputTestCase):
    def play(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            self.command("-i", "localhost,", str(self.home / "play.yml"), *args),
            env=self.env,
            stdin=subprocess.DEVNULL,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

    def test_prints_only_what_matters(self) -> None:
        result = self.play()
        self.assertEqual(result.returncode, 0, result.stdout)
        for text in (
            "Test play",
            "~ Slow change  1s",
            "~ Loop change: two",
            "    first line\n    nested line",
            "! Tolerated failure (failed, ignored)",
            "0 failed in ",
            "Full log: ~/.cache/sparkdock/ansible.log",
        ):
            self.assertIn(text, result.stdout)
        for text in ("Unchanged task", "Skipped task", "hidden-output", "\x1b[K"):
            self.assertNotIn(text, result.stdout)

    def test_log_has_the_detail_but_no_secrets(self) -> None:
        self.play()
        log = self.log.read_text()
        self.assertIn("TASK [Unchanged task]", log)
        self.assertIn("hidden-output", log)
        self.assertNotIn("top-secret", log)
        self.assertEqual(stat.S_IMODE(self.log.stat().st_mode), 0o600)

    def test_failure_shows_the_reason(self) -> None:
        result = self.play("-e", "break_it=true")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("✗ Broken task", result.stdout)
        self.assertIn("      the-reason", result.stdout)
        self.assertIn("1 failed in ", result.stdout)

    def test_unwritable_log_does_not_stop_the_run(self) -> None:
        self.log.mkdir(parents=True)
        result = self.play()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("Full log", result.stdout)

    def test_terminal_shows_the_running_task(self) -> None:
        main, side = pty.openpty()
        self.addCleanup(os.close, main)
        process = subprocess.Popen(
            self.command("-i", "localhost,", str(self.home / "play.yml")),
            env=self.env,
            stdin=side,
            stdout=side,
            stderr=side,
        )
        os.close(side)
        output = b""
        while True:
            try:
                chunk = os.read(main, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
        self.assertEqual(process.wait(), 0)
        self.assertRegex(output.decode(), r"\r\x1b\[K  \S Slow change  1s\r")


if __name__ == "__main__":
    unittest.main()
