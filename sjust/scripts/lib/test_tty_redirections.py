"""Tests for the /dev/tty handling in bin/common/utils.sh."""

from __future__ import annotations

import os
import pty
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
UTILS = REPO_ROOT / "bin" / "common" / "utils.sh"

# Replaces gum so run_with_spinner can run without it: drop the spinner
# options up to "--" and run the command.
FAKE_GUM = 'gum() { while [[ "$1" != "--" ]]; do shift; done; shift; "$@"; }'


def bash_script(body: str) -> str:
    return f'set -euo pipefail\nsource "{UTILS}"\n{body}\n'


class NoTerminalTest(unittest.TestCase):
    """Without a controlling terminal, opening /dev/tty fails."""

    def run_detached(self, body: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", "-c", bash_script(body)],
            stdin=subprocess.DEVNULL,
            start_new_session=True,
            env=os.environ | {"TERM": "dumb"},
            check=True,
            text=True,
            capture_output=True,
        )

    def test_spinner_prints_no_tty_error(self) -> None:
        result = self.run_detached(
            f'{FAKE_GUM}\nHAS_GUM=true\nrun_with_spinner "Working" true\n'
            "echo after-spinner >&2"
        )

        self.assertNotIn("/dev/tty", result.stderr)
        self.assertIn("after-spinner", result.stderr)

    def test_drain_prints_no_tty_error(self) -> None:
        result = self.run_detached("drain_tty_input\necho after-drain >&2")

        self.assertNotIn("/dev/tty", result.stderr)
        self.assertIn("after-drain", result.stderr)


class TerminalTest(unittest.TestCase):
    """With a controlling terminal, the shell keeps its stderr afterwards."""

    def test_stderr_survives_drain_tty_input(self) -> None:
        pid, master = pty.fork()
        if pid == 0:
            os.execvp(
                "bash",
                [
                    "bash",
                    "-c",
                    bash_script("drain_tty_input\necho stderr-after-drain >&2"),
                ],
            )

        output = b""
        while True:
            try:
                chunk = os.read(master, 1024)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
        os.waitpid(pid, 0)
        os.close(master)

        self.assertIn(b"stderr-after-drain", output)


if __name__ == "__main__":
    unittest.main()
