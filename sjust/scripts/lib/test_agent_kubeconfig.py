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
        self.state = self.root / "home" / ".local" / "state"
        self.kubeconfig = str(self.state / "agents" / "kube" / "config")
        self.env = dict(
            os.environ,
            HOME=str(self.root / "home"),
            CODEX_HOME=str(self.config.parent),
            XDG_STATE_HOME=str(self.root / "ignored"),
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
        mode = (self.state / "agents" / "kube").stat().st_mode & 0o777
        self.assertEqual(mode, 0o700)

    def test_enable_keeps_other_settings_and_is_idempotent(self):
        self.write_config(
            'model = "gpt"\n\n[shell_environment_policy]\ninherit = "all"\n\n[tui]\ntheme = "x"\n'
        )
        self.assertEqual(self.run_script("enable").returncode, 0)
        first = self.config.read_text()
        second = self.run_script("enable")
        self.assertIn("already enabled", second.stdout)
        self.assertEqual(self.config.read_text(), first)
        data = self.parsed()
        self.assertEqual(data["model"], "gpt")
        self.assertEqual(data["tui"]["theme"], "x")
        self.assertEqual(data["shell_environment_policy"]["inherit"], "all")
        self.assertEqual(
            data["shell_environment_policy"]["set"]["KUBECONFIG"], self.kubeconfig
        )

    def test_enable_adds_key_to_an_existing_set_table(self):
        self.write_config(
            '[shell_environment_policy.set]\nFOO = "bar"\n\n[tui]\ntheme = "x"\n'
        )
        self.assertEqual(self.run_script("enable").returncode, 0)
        values = self.parsed()["shell_environment_policy"]["set"]
        self.assertEqual(values, {"FOO": "bar", "KUBECONFIG": self.kubeconfig})
        self.assertEqual(self.parsed()["tui"]["theme"], "x")

    def test_enable_refuses_conflicts_without_writing(self):
        cases = [
            '[shell_environment_policy.set]\nKUBECONFIG = "/elsewhere"\n',
            'shell_environment_policy = { inherit = "all" }\n',
            '[shell_environment_policy]\nset = { FOO = "bar" }\n',
        ]
        for text in cases:
            with self.subTest(text=text):
                self.write_config(text)
                result = self.run_script("enable")
                self.assertEqual(result.returncode, 3)
                self.assertIn("Remove that setting", result.stdout)
                self.assertEqual(self.config.read_text(), text)
                info = self.run_script("info")
                self.assertEqual(info.returncode, 3)
                self.assertIn("conflict", info.stdout)

    def test_disable_removes_only_what_enable_added(self):
        original = 'model = "gpt"\n'
        self.write_config(original)
        self.run_script("enable")
        self.assertEqual(self.run_script("disable").returncode, 0)
        self.assertEqual(self.parsed(), {"model": "gpt"})
        self.assertNotIn("agent-kubeconfig", self.config.read_text())

    def test_disable_keeps_keys_added_to_our_table_later(self):
        self.run_script("enable")
        self.config.write_text(self.config.read_text() + 'FOO = "bar"\n')
        self.assertEqual(self.run_script("disable").returncode, 0)
        self.assertEqual(
            self.parsed(), {"shell_environment_policy": {"set": {"FOO": "bar"}}}
        )

    def test_disable_leaves_a_hand_set_value_alone(self):
        text = f'[shell_environment_policy.set]\nKUBECONFIG = "{self.kubeconfig}"\n'
        self.write_config(text)
        self.assertIn("not configured by sparkdock", self.run_script("disable").stdout)
        self.assertEqual(self.config.read_text(), text)

    def test_enable_refuses_a_symlinked_directory(self):
        target = self.root / "elsewhere"
        target.mkdir()
        (self.state / "agents").mkdir(parents=True)
        (self.state / "agents" / "kube").symlink_to(target)
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a symlink", result.stderr)
        self.assertFalse(self.config.exists())

    def test_symlinked_config_is_edited_in_place(self):
        target = self.root / "dotfiles" / "config.toml"
        target.parent.mkdir()
        target.write_text('model = "gpt"\n')
        self.config.parent.mkdir(parents=True)
        self.config.symlink_to(target)
        self.assertEqual(self.run_script("enable").returncode, 0)
        self.assertTrue(self.config.is_symlink())
        self.assertIn(self.kubeconfig, target.read_text())
        self.assertEqual(self.run_script("disable").returncode, 0)
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(target.read_text(), 'model = "gpt"\n')

    def test_crlf_line_endings_are_kept(self):
        original = 'model = "gpt"\r\n'
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(original.encode())
        self.run_script("enable")
        self.assertNotIn(b"\n", self.config.read_bytes().replace(b"\r\n", b""))
        self.run_script("disable")
        self.assertEqual(self.config.read_bytes(), original.encode())

    def test_disable_after_enable_on_an_empty_user_set_table(self):
        self.write_config("[shell_environment_policy.set]\n")
        self.assertEqual(self.run_script("enable").returncode, 0)
        result = self.run_script("disable")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.config.read_text(), "[shell_environment_policy.set]\n")

    def test_enable_replaces_a_value_it_wrote_earlier(self):
        self.write_config(
            "[shell_environment_policy.set] # managed by sparkdock agent-kubeconfig\n"
            'KUBECONFIG = "/old/path" # managed by sparkdock agent-kubeconfig\n'
        )
        self.assertEqual(self.run_script("enable").returncode, 0)
        values = self.parsed()["shell_environment_policy"]["set"]
        self.assertEqual(values, {"KUBECONFIG": self.kubeconfig})

    def test_backup_is_never_wider_than_the_config(self):
        self.write_config('model = "gpt"\n')
        self.config.chmod(0o600)
        self.run_script("enable")
        backup = self.config.with_name("config.toml.bak.agent-kubeconfig")
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)

    def test_enable_refuses_a_hard_linked_agent_kubeconfig(self):
        personal = self.root / "home" / ".kube" / "config"
        personal.parent.mkdir(parents=True)
        personal.write_text("apiVersion: v1\n")
        agent = Path(self.kubeconfig)
        agent.parent.mkdir(parents=True)
        os.link(personal, agent)
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a link to another file", result.stderr)

    def test_include_only_must_keep_kubeconfig(self):
        self.write_config('[shell_environment_policy]\ninclude_only = ["PATH"]\n')
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 3)
        self.assertIn("include allowlist", result.stdout)
        self.write_config(
            '[shell_environment_policy]\ninclude_only = ["PATH", "KUBE*"]\n'
        )
        self.assertEqual(self.run_script("enable").returncode, 0)

    def test_second_uninstall_keeps_the_backup(self):
        self.run_script("enable")
        self.config.write_text(self.config.read_text() + 'FOO = "bar"\n')
        self.run_script("disable")
        backup = self.config.with_name("config.toml.bak.agent-kubeconfig")
        saved = backup.read_text()
        self.assertNotIn("agent-kubeconfig", self.config.read_text())
        self.assertIn("not configured by sparkdock", self.run_script("disable").stdout)
        self.assertEqual(backup.read_text(), saved)

    def test_enable_refuses_an_agent_directory_that_is_kube(self):
        personal = self.root / "home" / ".kube"
        self.state.joinpath("agents").mkdir(parents=True)
        self.state.joinpath("agents", "kube").mkdir()
        personal.symlink_to(self.state / "agents" / "kube")
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 1)
        self.assertIn("same directory", result.stderr)
        self.assertEqual(self.run_script("info").returncode, 3)

    def test_non_ascii_home_gives_valid_toml(self):
        self.env["HOME"] = str(self.root / "home-\U0001f600")
        self.kubeconfig = str(
            Path(self.env["HOME"]) / ".local" / "state" / "agents" / "kube" / "config"
        )
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.parsed()["shell_environment_policy"]["set"]["KUBECONFIG"],
            self.kubeconfig,
        )

    def test_filters_conflict_only_on_an_include_allowlist(self):
        self.write_config('[shell_environment_policy.filters]\n"AWS_*" = "exclude"\n')
        self.assertEqual(self.run_script("enable").returncode, 0)
        self.write_config('[shell_environment_policy.filters]\nPATH = "include"\n')
        self.assertEqual(self.run_script("enable").returncode, 3)

    def test_enable_refuses_a_personal_kubeconfig_linked_to_the_agent_file(self):
        agent = Path(self.kubeconfig)
        agent.parent.mkdir(parents=True)
        agent.write_text("apiVersion: v1\n")
        personal = self.root / "home" / ".kube"
        personal.mkdir()
        (personal / "config").symlink_to(agent)
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 1)
        self.assertIn("points to", result.stderr)

    def test_allowlist_matching_follows_codex_rules(self):
        cases = {
            "include_only = []": 0,
            'include_only = ["kube*"]': 0,
            'include_only = ["KUBE?ONFIG"]': 0,
            'include_only = ["KUBE[CQ]ONFIG"]': 3,
        }
        for line, code in cases.items():
            with self.subTest(line=line):
                self.write_config(f"[shell_environment_policy]\n{line}\n")
                self.assertEqual(self.run_script("enable").returncode, code)

    def test_profiles_that_drop_kubeconfig_are_conflicts(self):
        self.write_config(
            '[profiles.ops.shell_environment_policy]\ninclude_only = ["PATH"]\n'
        )
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 3)
        self.assertIn("profile ops", result.stdout)
        self.write_config('model = "gpt"\n')
        (self.config.parent / "ops.config.toml").write_text(
            '[shell_environment_policy]\ninclude_only = ["HOME"]\n'
        )
        result = self.run_script("enable")
        self.assertEqual(result.returncode, 3)
        self.assertIn("ops.config.toml", result.stdout)
        (self.config.parent / "ops.config.toml").write_text('model = "x"\n')
        self.assertEqual(self.run_script("enable").returncode, 0)


if __name__ == "__main__":
    unittest.main()
