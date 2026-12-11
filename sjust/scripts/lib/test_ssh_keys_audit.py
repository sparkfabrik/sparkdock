"""ssh_keys_audit.py: discovery, classification, severity, output and the exit code.

Fixtures hold only fake public-key lines and fake private-key headers; ssh-keygen
and ssh-add are replaced by canned output. The integration test generates
throwaway keys in a temporary home directory.
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parent / "ssh_keys_audit.py"
spec = importlib.util.spec_from_file_location("ssh_keys_audit", SCRIPT)
ska = importlib.util.module_from_spec(spec)
# Dataclasses with postponed annotations look their module up in sys.modules.
sys.modules[spec.name] = ska
spec.loader.exec_module(ska)

PUBLIC_PREFIX = {
    "RSA": "ssh-rsa",
    "DSA": "ssh-dss",
    "ECDSA": "ecdsa-sha2-nistp256",
    "ED25519": "ssh-ed25519",
    "ED25519-SK": "sk-ssh-ed25519@openssh.com",
}
OPENSSH_HEADER = (
    "-----BEGIN OPENSSH PRIVATE KEY-----\nAAAA\n-----END OPENSSH PRIVATE KEY-----\n"
)
PEM_HEADER = "-----BEGIN RSA PRIVATE KEY-----\nProc-Type: 4,ENCRYPTED\n-----END RSA PRIVATE KEY-----\n"


class FakeRunner:
    """Answers ssh-keygen -l, ssh-keygen -y and ssh-add -l from tables."""

    def __init__(self):
        self.fingerprints = {}  # path -> "bits fp comment (TYPE)"
        self.passphrases = {}  # private path -> True (has one) / False
        self.agent = Result(1, "The agent has no identities.\n")
        self.calls = []
        self.fingerprinted = []  # (path given, file it resolved to at call time)

    def __call__(self, cmd, timeout=None):
        self.calls.append(cmd)
        if cmd[:2] == ["ssh-keygen", "-l"]:
            self.fingerprinted.append((cmd[-1], os.path.realpath(cmd[-1])))
            line = self.fingerprints.get(os.path.realpath(cmd[-1]))
            if line is None:
                return Result(255, "", f"{cmd[-1]} is not a key file.\n")
            return Result(0, line + "\n")
        if cmd[:2] == ["ssh-keygen", "-y"]:
            if self.passphrases.get(cmd[-1]):
                return Result(
                    255,
                    "",
                    f'Load key "{cmd[-1]}": incorrect passphrase supplied to decrypt private key\n',
                )
            return Result(0, "ssh-ed25519 AAAA public\n")
        if cmd == ["ssh-add", "-l"]:
            return self.agent
        raise AssertionError(f"unexpected command {cmd}")


Result = ska.Result


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.realpath(tmp.name)
        self.ssh = os.path.join(self.home, ".ssh")
        os.makedirs(self.ssh)
        self.runner = FakeRunner()
        self.env = {"HOME": self.home, "USER": "dev"}

    def key(
        self,
        name,
        key_type,
        bits,
        fp=None,
        pub_fp=None,
        passphrase=True,
        directory=None,
        private=True,
        public=True,
        comment="dev@host",
    ):
        directory = directory or self.ssh
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, name)
        fp = fp or "SHA256:" + name
        line = f"{bits} {fp} {comment} ({key_type})"
        if private:
            Path(path).write_text(OPENSSH_HEADER)
            self.runner.fingerprints[path] = line
            self.runner.passphrases[path] = passphrase
        if public:
            Path(path + ".pub").write_text(
                f"{PUBLIC_PREFIX[key_type]} AAAAC3Nza {comment}\n"
            )
            pub_line = line if pub_fp is None else pub_fp
            self.runner.fingerprints[path + ".pub"] = pub_line
        return path

    def report(self):
        return ska.audit(self.home, self.env, self.runner)

    def by_name(self, report, name):
        for key in report["keys"]:
            if name in key["names"]:
                return key
        raise AssertionError(f"{name} not in {report['keys']}")


class RunnerTest(unittest.TestCase):
    def test_runner_never_lets_a_tool_prompt(self):
        with (
            patch.dict(os.environ, {"SSH_ASKPASS": "/usr/bin/askpass"}),
            patch.object(ska.subprocess, "run") as run,
        ):
            run.return_value = subprocess.CompletedProcess([], 0, "out", "")
            ska.run_command(["ssh-keygen", "-l", "-f", "x"])
        kwargs = run.call_args.kwargs
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertTrue(kwargs["start_new_session"])
        self.assertEqual(kwargs["timeout"], ska.TIMEOUT)
        self.assertNotIn("SSH_ASKPASS", kwargs["env"])
        self.assertEqual(kwargs["env"]["SSH_ASKPASS_REQUIRE"], "never")

    def test_runner_reports_missing_command_and_timeout(self):
        self.assertEqual(ska.run_command(["no-such-command-xyz"]).returncode, 127)
        with patch.object(
            ska.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)
        ):
            self.assertEqual(ska.run_command(["ssh-add", "-l"]).returncode, 124)


class ParseTest(unittest.TestCase):
    def test_lines_from_macos_and_linux(self):
        cases = {
            "3072 SHA256:abc dev@host (RSA)": ("RSA", 3072, "RSA", "dev@host"),
            "1024 SHA256:abc dev@host (DSA)": ("DSA", 1024, "DSA", "dev@host"),
            "256 SHA256:abc  (ECDSA)": ("ECDSA", 256, "ECDSA P-256", ""),
            "384 SHA256:abc me (ECDSA)": ("ECDSA", 384, "ECDSA P-384", "me"),
            "521 SHA256:abc me (ECDSA)": ("ECDSA", 521, "ECDSA P-521", "me"),
            "256 SHA256:abc no comment (ED25519)": ("ED25519", 256, "Ed25519", ""),
            "256 SHA256:abc a (b) c (ED25519-SK)": (
                "ED25519-SK",
                256,
                "Ed25519-SK",
                "a (b) c",
            ),
            "256 SHA256:abc /home/dev/.ssh/id (ECDSA-SK)": (
                "ECDSA-SK",
                256,
                "ECDSA-SK P-256",
                "/home/dev/.ssh/id",
            ),
        }
        for line, (key_type, bits, label, comment) in cases.items():
            with self.subTest(line=line):
                parsed = ska.parse_fingerprint_line(line)
                self.assertEqual(parsed.key_type, key_type)
                self.assertEqual(parsed.bits, bits)
                self.assertEqual(parsed.comment, comment)
                self.assertEqual(
                    ska.algorithm_label(parsed.key_type, parsed.bits), label
                )

    def test_garbage_is_not_a_key(self):
        self.assertIsNone(ska.parse_fingerprint_line("The agent has no identities."))


class PassphraseTest(Base):
    def test_unprotected_and_protected(self):
        open_key = self.key("id_open", "ED25519", 256, passphrase=False)
        locked = self.key("id_locked", "ED25519", 256, passphrase=True)
        self.assertEqual(ska.passphrase_state(open_key, "ED25519", self.runner), "no")
        self.assertEqual(ska.passphrase_state(locked, "ED25519", self.runner), "yes")

    def test_command_uses_empty_passphrase(self):
        path = self.key("id_open", "ED25519", 256, passphrase=False)
        ska.passphrase_state(path, "ED25519", self.runner)
        self.assertIn(["ssh-keygen", "-y", "-P", "", "-f", path], self.runner.calls)

    def test_other_errors_are_unknown(self):
        runner = lambda cmd, timeout=None: Result(1, "", "invalid format")
        self.assertEqual(ska.passphrase_state("/x", "RSA", runner), "unknown")

    def test_hardware_key_is_not_tested(self):
        path = self.key("id_sk", "ED25519-SK", 256, passphrase=False)
        self.assertEqual(
            ska.passphrase_state(path, "ED25519-SK", self.runner), "hardware"
        )
        self.assertFalse(any(c[:2] == ["ssh-keygen", "-y"] for c in self.runner.calls))
        key = self.by_name(self.report(), "id_sk")
        self.assertEqual((key["passphrase"], key["status"]), ("hardware", "ok"))

    def test_agent_only_and_public_only_are_na(self):
        self.key("id_pub", "ED25519", 256, private=False)
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        self.runner.agent = Result(0, "256 SHA256:agentonly vault-key (ED25519)\n")
        report = self.report()
        self.assertEqual(self.by_name(report, "id_pub")["passphrase"], "n/a")
        self.assertEqual(self.by_name(report, "vault-key")["passphrase"], "n/a")


class SeverityTest(Base):
    def status(self, key_type, bits, passphrase=True):
        self.key("k", key_type, bits, passphrase=passphrase)
        key = self.by_name(self.report(), "k")
        return key["status"], [f["reason"] for f in key["findings"]]

    def test_short_rsa_is_critical(self):
        self.assertEqual(self.status("RSA", 1024)[0], "critical")

    def test_dsa_is_critical(self):
        self.assertEqual(self.status("DSA", 1024)[0], "critical")

    def test_rsa_below_3072_is_warning(self):
        self.assertEqual(self.status("RSA", 2048), ("warning", ["RSA below 3072 bits"]))

    def test_rsa_3072_or_more_is_info(self):
        self.assertEqual(self.status("RSA", 4096)[0], "info")

    def test_ed25519_with_passphrase_is_ok(self):
        self.assertEqual(self.status("ED25519", 256), ("ok", []))

    def test_ecdsa_with_passphrase_is_ok(self):
        self.assertEqual(self.status("ECDSA", 384), ("ok", []))

    def test_several_findings_keep_the_worst_and_every_reason(self):
        status, reasons = self.status("RSA", 2048, passphrase=False)
        self.assertEqual(status, "warning")
        self.assertEqual(reasons, ["RSA below 3072 bits", "no passphrase"])


class DiscoveryTest(Base):
    def test_key_in_ssh_dir(self):
        self.key("id_ed25519", "ED25519", 256)
        key = self.by_name(self.report(), "id_ed25519")
        self.assertEqual(key["locations"], ["~/.ssh"])

    def test_non_key_files_are_ignored(self):
        self.key("id_ed25519", "ED25519", 256)
        line = "ssh-ed25519 AAAAC3Nza someone\n"
        Path(self.ssh, "authorized_keys").write_text(line)
        Path(self.ssh, "known_hosts").write_text("github.com " + line)
        Path(self.ssh, "config").write_text("Host *\n  User dev\n")
        Path(self.ssh, "environment-host").write_text("SSH_AUTH_SOCK=/tmp/x\n")
        os.makedirs(os.path.join(self.ssh, "agent"))
        report = self.report()
        self.assertEqual([k["names"] for k in report["keys"]], [["id_ed25519"]])
        checked = {c[-1] for c in self.runner.calls if c[0] == "ssh-keygen"}
        self.assertFalse(
            {"authorized_keys", "known_hosts", "config"}
            & {os.path.basename(p) for p in checked}
        )

    def test_identity_file_outside_ssh_dir(self):
        keys_dir = os.path.join(self.home, "keys")
        self.key("work_key", "ECDSA", 256, directory=keys_dir, public=False)
        Path(self.ssh, "config").write_text(
            "Host work\n  IdentityFile ~/keys/work_key\n"
        )
        key = self.by_name(self.report(), "work_key")
        self.assertEqual(key["locations"], ["~/keys"])
        self.assertEqual(key["algorithm"], "ECDSA P-256")

    def test_identity_file_from_include_and_tokens(self):
        keys_dir = os.path.join(self.home, "keys")
        self.key("inc_key", "ED25519", 256, directory=keys_dir)
        self.key("d_key", "ED25519", 256, directory=keys_dir)
        os.makedirs(os.path.join(self.ssh, "conf.d"))
        Path(self.ssh, "conf.d", "work.conf").write_text(
            'Host inc\n  IdentityFile="~/keys/inc_key"\n'
        )
        Path(self.ssh, "config").write_text(
            "Include conf.d/*.conf\n"
            "Host d\n  IdentityFile %d/keys/d_key\n"
            "Host h\n  IdentityFile ~/keys/%h_key\n"
        )
        report = self.report()
        names = {n for k in report["keys"] for n in k["names"]}
        self.assertEqual(names, {"inc_key", "d_key"})
        self.assertIn(
            os.path.join(self.ssh, "conf.d", "work.conf"),
            report["sources"]["config_files"],
        )

    def test_unclassified_private_key(self):
        Path(self.ssh, "legacy").write_text(PEM_HEADER)
        self.runner.passphrases[os.path.join(self.ssh, "legacy")] = True
        key = self.by_name(self.report(), "legacy")
        self.assertEqual((key["algorithm"], key["status"]), ("unknown", "warning"))
        self.assertIn("legacy encrypted PEM", key["findings"][0]["reason"])

    def test_pub_file_classifies_encrypted_pem_key(self):
        path = self.key("pem", "RSA", 4096)
        Path(path).write_text(PEM_HEADER)
        del self.runner.fingerprints[path]
        key = self.by_name(self.report(), "pem")
        self.assertEqual((key["algorithm"], key["bits"]), ("RSA", 4096))
        self.assertEqual(key["status"], "warning")
        codes = [f["code"] for f in key["findings"]]
        self.assertEqual(codes, ["rsa-replace", "pub-unverified"])


class AgentTest(Base):
    def test_agent_not_set(self):
        self.key("id", "ED25519", 256)
        self.env.pop("SSH_AUTH_SOCK", None)
        report = self.report()
        self.assertFalse(report["sources"]["agent"]["checked"])
        self.assertIn("SSH_AUTH_SOCK", report["sources"]["agent"]["note"])
        self.assertNotIn(["ssh-add", "-l"], self.runner.calls)
        self.assertIn("Warning: SSH agent not checked", ska.render(report))

    def test_agent_without_keys(self):
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        report = self.report()
        self.assertTrue(report["sources"]["agent"]["checked"])
        self.assertEqual(report["keys"], [])

    def test_agent_unreachable(self):
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        self.runner.agent = Result(
            2, "", "Could not open a connection to your authentication agent.\n"
        )
        note = self.report()["sources"]["agent"]["note"]
        self.assertIn("did not answer", note)

    def test_agent_only_key(self):
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        self.runner.agent = Result(0, "256 SHA256:vault op-key (ED25519)\n")
        key = self.by_name(self.report(), "op-key")
        self.assertEqual(key["locations"], ["agent"])


class DedupTest(Base):
    def test_file_key_also_in_agent_is_one_row(self):
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        self.key("id_ed25519", "ED25519", 256, fp="SHA256:same")
        self.runner.agent = Result(0, "256 SHA256:same dev@host (ED25519)\n")
        report = self.report()
        self.assertEqual(len(report["keys"]), 1)
        self.assertEqual(report["keys"][0]["locations"], ["~/.ssh", "agent"])

    def test_config_path_into_ssh_dir_is_not_counted_twice(self):
        self.key("id_ed25519", "ED25519", 256)
        Path(self.ssh, "config").write_text("IdentityFile ~/.ssh/id_ed25519\n")
        self.assertEqual(len(self.report()["keys"]), 1)

    def test_unclassified_keys_stay_separate(self):
        for name in ("old1", "old2"):
            Path(self.ssh, name).write_text(PEM_HEADER)
            self.runner.passphrases[os.path.join(self.ssh, name)] = True
        self.assertEqual(len(self.report()["keys"]), 2)


class OutputTest(Base):
    def run_main(self, *argv, which=lambda name: "/usr/bin/" + name):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err):
            code = ska.main(list(argv), self.env, self.runner, which, out)
        return code, out.getvalue(), err.getvalue()

    def test_table_and_summary(self):
        self.key("id_rsa", "RSA", 2048, passphrase=True)
        self.key("id_open", "ED25519", 256, passphrase=False)
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(
            lines[0].split(),
            ["NAME", "LOCATION", "ALGORITHM", "BITS", "PASSPHRASE", "STATUS"],
        )
        self.assertIn("! 1 RSA key below 3072 bits", out)
        self.assertIn("! 1 private key without a passphrase", out)
        self.assertNotIn(" \n", out)

    def test_suggestion_only_with_rsa(self):
        self.key("id_rsa", "RSA", 4096)
        _, out, _ = self.run_main()
        self.assertIn("ssh-keygen -t ecdsa -b 384", out)
        self.assertIn("i 1 RSA key of 3072 bits or more", out)

    def test_no_suggestion_without_rsa(self):
        self.key("id_ed25519", "ED25519", 256)
        self.key("id_ecdsa", "ECDSA", 384)
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertNotIn("ECDSA P-384:", out)
        self.assertNotIn("ssh-keygen -t", out)

    def test_no_keys(self):
        code, out, _ = self.run_main()
        self.assertEqual((code, out.splitlines()[0]), (0, "No SSH keys found."))

    def test_json(self):
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        self.key("id_rsa", "RSA", 2048, passphrase=False)
        code, out, _ = self.run_main("--json")
        report = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "warning")
        key = report["keys"][0]
        for field_name in (
            "names",
            "locations",
            "algorithm",
            "bits",
            "fingerprint",
            "comment",
            "passphrase",
            "status",
            "findings",
        ):
            self.assertIn(field_name, key)
        self.assertEqual(
            {f["code"] for f in report["findings"]}, {"rsa-below-3072", "no-passphrase"}
        )
        self.assertTrue(report["sources"]["agent"]["checked"])
        self.assertIsNotNone(report["suggestion"])

    def test_always_exits_zero_even_with_critical_keys(self):
        self.key("id_dsa", "DSA", 1024)
        self.key("id_open", "ED25519", 256, passphrase=False)
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("!! 1 DSA key", out)

    def test_missing_ssh_keygen_is_a_warning(self):
        code, out, _ = self.run_main(which=lambda name: None)
        self.assertEqual(code, 0)
        self.assertIn("Warning: ssh-keygen not found", out)
        code, out, _ = self.run_main("--json", which=lambda name: None)
        self.assertEqual(code, 0)
        self.assertIn("ssh-keygen not found", json.loads(out)["warnings"][0])

    def test_unexpected_error_is_a_warning(self):
        def broken(cmd, timeout=None):
            raise RuntimeError("boom")

        self.key("id_ed25519", "ED25519", 256)
        self.runner = broken
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("Warning: the audit stopped early: boom", out)

    def test_unknown_arguments_are_ignored_with_a_warning(self):
        self.key("id_ed25519", "ED25519", 256)
        code, out, _ = self.run_main("--bogus")
        self.assertEqual(code, 0)
        self.assertIn("id_ed25519", out)
        self.assertIn("Warning: ignored unknown arguments: --bogus", out)


class ReviewFixesTest(Base):
    def test_private_key_is_fingerprinted_on_its_own(self):
        path = self.key("id_rsa", "RSA", 4096)
        self.report()
        private_calls = [
            given for given, real in self.runner.fingerprinted if real == path
        ]
        self.assertEqual(len(private_calls), 1)
        # Reached through a link with no .pub sibling, removed afterwards.
        self.assertNotEqual(private_calls[0], path)
        self.assertFalse(os.path.lexists(private_calls[0]))

    def test_mismatched_pub_file_does_not_hide_a_weak_private_key(self):
        self.key(
            "id_rsa",
            "RSA",
            1024,
            fp="SHA256:private",
            pub_fp="384 SHA256:other dev@host (ECDSA)",
        )
        report = self.report()
        private = self.by_name(report, "id_rsa")
        self.assertEqual((private["algorithm"], private["status"]), ("RSA", "critical"))
        public = self.by_name(report, "id_rsa.pub")
        self.assertEqual(public["status"], "warning")
        self.assertIn("pub-mismatch", [f["code"] for f in public["findings"]])

    def test_unreadable_configured_identity_is_reported(self):
        keys_dir = os.path.join(self.home, "keys")
        os.makedirs(keys_dir)
        Path(keys_dir, "work").write_text("not a key\n")
        Path(self.ssh, "config").write_text(
            "IdentityFile ~/keys/work\nIdentityFile ~/keys/missing\n"
        )
        report = self.report()
        self.assertEqual([k["names"] for k in report["keys"]], [["work"]])
        key = report["keys"][0]
        self.assertEqual(key["status"], "warning")
        self.assertEqual([f["code"] for f in key["findings"]], ["unreadable"])

    def test_unknown_passphrase_state_is_a_warning(self):
        path = self.key("id_ed25519", "ED25519", 256)
        self.runner.passphrases[path] = None
        runner = self.runner

        def broken_private(cmd, timeout=None):
            if cmd[:2] == ["ssh-keygen", "-y"]:
                return Result(255, "", "invalid format")
            return runner(cmd, timeout)

        key = self.by_name(ska.audit(self.home, self.env, broken_private), "id_ed25519")
        self.assertEqual((key["passphrase"], key["status"]), ("unknown", "warning"))
        self.assertEqual([f["code"] for f in key["findings"]], ["unreadable-private"])

    def test_unknown_passphrase_keeps_algorithm_findings(self):
        path = self.key("id_rsa", "RSA", 2048)
        runner = self.runner

        def broken_private(cmd, timeout=None):
            if cmd[:2] == ["ssh-keygen", "-y"]:
                return Result(255, "", "invalid format")
            return runner(cmd, timeout)

        key = self.by_name(ska.audit(self.home, self.env, broken_private), "id_rsa")
        codes = [f["code"] for f in key["findings"]]
        self.assertEqual(codes, ["rsa-below-3072", "unreadable-private"])
        self.assertTrue(path)

    def test_unparseable_public_key_is_reported(self):
        Path(self.ssh, "broken.pub").write_text("ssh-ed25519 AAAA truncated\n")
        report = self.report()
        key = self.by_name(report, "broken")
        self.assertEqual(key["status"], "warning")
        self.assertEqual([f["code"] for f in key["findings"]], ["unreadable"])


class SecondReviewTest(Base):
    def broken_private_runner(self):
        runner = self.runner

        def run(cmd, timeout=None):
            if cmd[:2] == ["ssh-keygen", "-y"]:
                return Result(255, "", "invalid format")
            return runner(cmd, timeout)

        return run

    @unittest.skipIf(os.geteuid() == 0, "root reads files without permission")
    def test_unreadable_config_is_a_warning(self):
        config = Path(self.ssh, "config")
        config.write_text("IdentityFile ~/keys/work\n")
        config.chmod(0)
        self.addCleanup(config.chmod, 0o600)
        report = self.report()
        config_warnings = [w for w in report["warnings"] if "could not read" in w]
        self.assertEqual(len(config_warnings), 1)
        self.assertIn("could not read ~/.ssh/config", config_warnings[0])
        self.assertIn("Warning: could not read ~/.ssh/config", ska.render(report))

    @unittest.skipIf(os.geteuid() == 0, "root reads files without permission")
    def test_unreadable_include_is_a_warning(self):
        include = Path(self.ssh, "work.conf")
        include.write_text("IdentityFile ~/keys/work\n")
        include.chmod(0)
        self.addCleanup(include.chmod, 0o600)
        Path(self.ssh, "config").write_text("Include work.conf\n")
        warnings = [w for w in self.report()["warnings"] if "could not read" in w]
        self.assertEqual(len(warnings), 1)
        self.assertIn("~/.ssh/work.conf", warnings[0])

    def test_empty_or_damaged_pub_files_are_reported(self):
        Path(self.ssh, "empty.pub").write_text("")
        Path(self.ssh, "garbage.pub").write_text("not a key\n")
        report = self.report()
        names = sorted(n for k in report["keys"] for n in k["names"])
        self.assertEqual(names, ["empty.pub", "garbage.pub"])
        for key in report["keys"]:
            self.assertEqual([f["code"] for f in key["findings"]], ["unreadable"])

    def test_damaged_pub_beside_a_private_key_is_reported(self):
        self.key("id_ed25519", "ED25519", 256, public=False)
        Path(self.ssh, "id_ed25519.pub").write_text("")
        report = self.report()
        self.assertEqual(self.by_name(report, "id_ed25519")["status"], "ok")
        broken = self.by_name(report, "id_ed25519.pub")
        self.assertEqual([f["code"] for f in broken["findings"]], ["unreadable"])

    def test_damaged_private_key_is_paired_with_its_pub_file(self):
        path = self.key("id_ed25519", "ED25519", 256)
        Path(path).write_text("garbage\n")
        del self.runner.fingerprints[path]
        report = ska.audit(self.home, self.env, self.broken_private_runner())
        self.assertEqual(len(report["keys"]), 1)
        key = report["keys"][0]
        self.assertEqual((key["passphrase"], key["status"]), ("unknown", "warning"))
        codes = [f["code"] for f in key["findings"]]
        self.assertEqual(codes, ["unreadable-private", "pub-unverified"])

    @unittest.skipIf(os.geteuid() == 0, "root reads files without permission")
    def test_unreadable_private_key_is_paired_with_its_pub_file(self):
        path = self.key("id_ed25519", "ED25519", 256)
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, 0o600)
        del self.runner.fingerprints[path]
        report = ska.audit(self.home, self.env, self.broken_private_runner())
        key = self.by_name(report, "id_ed25519")
        self.assertEqual(key["status"], "warning")
        self.assertIn("unreadable-private", [f["code"] for f in key["findings"]])


class ThirdReviewTest(Base):
    def test_damaged_configured_identity_outside_ssh_dir_is_reported(self):
        keys_dir = os.path.join(self.home, "keys")
        path = self.key("work", "ED25519", 256, directory=keys_dir)
        Path(path).write_text("garbage\n")
        del self.runner.fingerprints[path]
        Path(self.ssh, "config").write_text("Host work\n  IdentityFile ~/keys/work\n")
        runner = self.runner

        def broken_private(cmd, timeout=None):
            if cmd[:2] == ["ssh-keygen", "-y"]:
                return Result(255, "", "invalid format")
            return runner(cmd, timeout)

        report = ska.audit(self.home, self.env, broken_private)
        self.assertEqual(len(report["keys"]), 1)
        key = report["keys"][0]
        self.assertEqual((key["names"], key["locations"]), (["work"], ["~/keys"]))
        self.assertEqual(key["status"], "warning")
        codes = [f["code"] for f in key["findings"]]
        self.assertEqual(codes, ["unreadable-private", "pub-unverified"])

    def test_healthy_configured_identity_with_pub_is_one_row(self):
        keys_dir = os.path.join(self.home, "keys")
        self.key("work", "ED25519", 256, directory=keys_dir)
        Path(self.ssh, "config").write_text("IdentityFile ~/keys/work\n")
        report = self.report()
        self.assertEqual([k["names"] for k in report["keys"]], [["work"]])
        self.assertEqual(report["keys"][0]["status"], "ok")


class CertificateTest(Base):
    def test_certificate_types_are_graded_as_their_key(self):
        cases = {
            "1024 SHA256:c me (RSA-CERT)": ("RSA", "RSA"),
            "1024 SHA256:c me (DSA-CERT)": ("DSA", "DSA"),
            "256 SHA256:c me (ECDSA-CERT)": ("ECDSA", "ECDSA P-256"),
            "256 SHA256:c me (ED25519-CERT)": ("ED25519", "Ed25519"),
            "256 SHA256:c me (ED25519-SK-CERT)": ("ED25519-SK", "Ed25519-SK"),
        }
        for line, (key_type, label) in cases.items():
            with self.subTest(line=line):
                parsed = ska.parse_fingerprint_line(line)
                self.assertEqual(parsed.key_type, key_type)
                self.assertEqual(
                    ska.algorithm_label(parsed.key_type, parsed.bits), label
                )

    def test_agent_only_short_rsa_certificate_is_critical(self):
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        self.runner.agent = Result(0, "1024 SHA256:cert work-cert (RSA-CERT)\n")
        report = self.report()
        key = self.by_name(report, "work-cert")
        self.assertEqual((key["algorithm"], key["status"]), ("RSA", "critical"))
        self.assertIsNotNone(report["suggestion"])

    def test_certificate_in_agent_merges_with_its_key(self):
        self.env["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
        self.key("id_ed25519", "ED25519", 256, fp="SHA256:same")
        self.runner.agent = Result(0, "256 SHA256:same dev@host (ED25519-CERT)\n")
        report = self.report()
        self.assertEqual(len(report["keys"]), 1)
        self.assertEqual(report["keys"][0]["locations"], ["~/.ssh", "agent"])

    def test_hardware_certificate_keeps_hardware_handling(self):
        self.assertTrue(
            ska.is_hardware(
                ska.parse_fingerprint_line("256 SHA256:c me (ECDSA-SK-CERT)").key_type
            )
        )


@unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen not installed")
class RealSshKeygenTest(unittest.TestCase):
    """Throwaway keys and the real ssh-keygen: no prompt, files untouched."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.realpath(tmp.name)
        ssh = os.path.join(self.home, ".ssh")
        os.makedirs(ssh, mode=0o700)
        self.paths = []
        for name, args, passphrase in (
            ("id_locked", ["-t", "ed25519"], "secret-phrase"),
            ("id_open", ["-t", "ecdsa", "-b", "384"], ""),
            ("id_rsa", ["-t", "rsa", "-b", "2048"], ""),
        ):
            path = os.path.join(ssh, name)
            subprocess.run(
                ["ssh-keygen", "-q", "-N", passphrase, "-C", name, "-f", path, *args],
                check=True,
                stdin=subprocess.DEVNULL,
            )
            self.paths += [path, path + ".pub"]
        os.remove(os.path.join(ssh, "id_locked.pub"))
        self.paths.remove(os.path.join(ssh, "id_locked.pub"))

    def snapshot(self):
        state = {}
        for path in self.paths:
            st = os.stat(path)
            digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            state[path] = (digest, st.st_mode, st.st_mtime_ns)
        return state

    def test_audit_without_prompt_and_without_changes(self):
        before = self.snapshot()
        env = {"HOME": self.home, "USER": "dev"}
        report = ska.audit(self.home, env, ska.run_command)
        self.assertEqual(before, self.snapshot())
        keys = {k["names"][0]: k for k in report["keys"]}
        self.assertEqual(keys["id_locked"]["passphrase"], "yes")
        self.assertEqual(keys["id_locked"]["algorithm"], "Ed25519")
        self.assertEqual(keys["id_open"]["algorithm"], "ECDSA P-384")
        self.assertEqual(keys["id_open"]["passphrase"], "no")
        self.assertEqual(keys["id_rsa"]["status"], "warning")
        self.assertEqual(len(report["keys"]), 3)
        codes = {f["code"] for k in report["keys"] for f in k["findings"]}
        self.assertFalse(codes & {"pub-mismatch", "pub-unverified", "unreadable"})
        self.assertEqual(keys["id_open"]["status"], "warning")
        dump = json.dumps(report)
        self.assertNotIn("PRIVATE KEY", dump)
        self.assertNotIn("secret-phrase", dump)


if __name__ == "__main__":
    unittest.main()
