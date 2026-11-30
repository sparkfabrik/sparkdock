"""agent-kubeconfig.py: Codex config edits that point KUBECONFIG at the agent file."""

import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "agent-kubeconfig.py"


class AgentKubeconfigTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "codex" / "config.toml"
        self.kubeconfig = str(
            self.root / "home" / ".local" / "state" / "agents" / "kube" / "config"
        )
        self.env = dict(
            os.environ, HOME=str(self.root / "home"), CODEX_HOME=str(self.config.parent)
        )

    def run_script(self, action):
        return subprocess.run(
            [sys.executable, str(SCRIPT), action],
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )

    def write_config(self, text):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(text)

    def parsed(self):
        return tomllib.loads(self.config.read_text())

    def test_enable_creates_config_and_private_directory(self):
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.parsed()["shell_environment_policy"]["set"]["KUBECONFIG"],
            self.kubeconfig,
        )
        mode = Path(self.kubeconfig).parent.stat().st_mode & 0o777
        self.assertEqual(mode, 0o700)

    def test_enable_keeps_other_settings_and_is_idempotent(self):
        self.write_config(
            'model = "gpt"\n\n[shell_environment_policy]\ninherit = "all"\n\n[tui]\ntheme = "x"\n'
        )
        self.assertEqual(self.run_script("enable").returncode, 0)
        first = self.config.read_text()
        self.assertIn("already enabled", self.run_script("enable").stdout)
        self.assertEqual(self.config.read_text(), first)
        data = self.parsed()
        self.assertEqual(data["model"], "gpt")
        self.assertEqual(data["tui"]["theme"], "x")
        self.assertEqual(data["shell_environment_policy"]["inherit"], "all")

    def test_enable_adds_key_to_an_existing_set_table(self):
        self.write_config('[shell_environment_policy.set]\nFOO = "bar"\n')
        self.assertEqual(self.run_script("enable").returncode, 0)
        values = self.parsed()["shell_environment_policy"]["set"]
        self.assertEqual(values, {"FOO": "bar", "KUBECONFIG": self.kubeconfig})

    def test_enable_skips_configs_it_cannot_edit(self):
        for text in (
            '[shell_environment_policy.set]\nKUBECONFIG = "/elsewhere"\n',
            '[shell_environment_policy]\nset = { FOO = "bar" }\n',
        ):
            with self.subTest(text=text):
                self.write_config(text)
                self.assertEqual(self.run_script("enable").returncode, 3)
                self.assertEqual(self.config.read_text(), text)

    def test_disable_removes_only_what_enable_added(self):
        self.write_config('model = "gpt"\n')
        self.run_script("enable")
        self.assertEqual(self.run_script("disable").returncode, 0)
        self.assertEqual(self.config.read_text(), 'model = "gpt"\n')

    def test_disable_keeps_keys_added_to_our_table_later(self):
        self.run_script("enable")
        self.config.write_text(self.config.read_text() + 'FOO = "bar"\n')
        self.assertEqual(self.run_script("disable").returncode, 0)
        self.assertEqual(
            self.parsed(), {"shell_environment_policy": {"set": {"FOO": "bar"}}}
        )
        self.assertIn("not configured", self.run_script("disable").stdout)

    def test_symlinked_config_is_edited_in_place(self):
        target = self.root / "dotfiles" / "config.toml"
        target.parent.mkdir()
        target.write_text('model = "gpt"\n')
        self.config.parent.mkdir(parents=True)
        self.config.symlink_to(target)
        self.assertEqual(self.run_script("enable").returncode, 0)
        self.assertTrue(self.config.is_symlink())
        self.assertIn(self.kubeconfig, target.read_text())


if __name__ == "__main__":
    unittest.main()
