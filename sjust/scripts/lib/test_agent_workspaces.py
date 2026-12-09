"""agent_workspaces.py: verdicts, dry run, keep marker and confirmed cleanup."""

import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parent / "agent_workspaces.py"
spec = importlib.util.spec_from_file_location("agent_workspaces", SCRIPT)
aw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aw)

OLD = time.time() - 10 * aw.DAY


def sh(*cmd, cwd=None):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True)


def age(path, when=OLD):
    for cur, dirs, files in os.walk(path):
        for name in dirs + files:
            os.utime(os.path.join(cur, name), (when, when), follow_symlinks=False)
    os.utime(path, (when, when))


class AgentWorkspacesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(os.path.realpath(tmp.name))
        self.home = base / "home"
        self.root = self.home / ".local/spark/agent-workspaces"
        self.root.mkdir(parents=True)
        self.remote = base / "remote.git"
        sh("git", "init", "-q", "--bare", str(self.remote))
        env = {
            "HOME": str(self.home),
            "GIT_CONFIG_GLOBAL": str(base / "gitconfig"),
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Docker on the test machine is not part of what these tests check.
        docker = patch.object(aw, "docker_users", return_value=({}, 0, None))
        docker.start()
        self.addCleanup(docker.stop)

    def workspace(self, name, pushed=True):
        repo = self.root / name / "repo"
        sh("git", "clone", "-q", str(self.remote), str(repo))
        (repo / "file.txt").write_text(name)
        sh("git", "add", ".", cwd=repo)
        sh("git", "commit", "-q", "-m", name, cwd=repo)
        if pushed:
            sh("git", "push", "-q", "origin", f"HEAD:refs/heads/{name}", cwd=repo)
            sh("git", "fetch", "-q", "origin", cwd=repo)
        age(self.root / name)
        return self.root / name

    def verdicts(self):
        entries, _plan, _signals, _now = aw.scan(self.root, 3, strict=False)
        return {e["name"]: e["verdict"] for e in entries}

    def run_main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            aw.main(list(argv))
        return out.getvalue()

    def test_verdicts(self):
        self.workspace("pushed")
        self.workspace("unpushed", pushed=False)
        kept = self.workspace("kept")
        (kept / aw.KEEP_MARKER).touch()
        age(kept)
        self.workspace("fresh")
        os.utime(self.root / "fresh" / "repo" / "file.txt")
        scratch = self.root / "scratch"
        scratch.mkdir()
        (scratch / "notes.txt").write_text("x")
        age(scratch)
        self.assertEqual(
            self.verdicts(),
            {
                "pushed": aw.DELETE,
                "unpushed": aw.UNSAFE,
                "kept": aw.PROTECTED,
                "fresh": aw.RECENT,
                "scratch": aw.PROTECTED,
            },
        )

    def test_transcript_mention_marks_busy(self):
        self.workspace("pushed")
        transcripts = self.home / ".claude/projects/p"
        transcripts.mkdir(parents=True)
        (transcripts / "s.jsonl").write_text(f'{{"cwd": "{self.root}/pushed/repo"}}')
        self.assertEqual(self.verdicts(), {"pushed": aw.BUSY})

    def test_stash_is_unsafe(self):
        ws = self.workspace("stashed")
        repo = ws / "repo"
        (repo / "file.txt").write_text("changed")
        sh("git", "stash", "-q", cwd=repo)
        age(ws)
        self.assertEqual(self.verdicts(), {"stashed": aw.UNSAFE})

    def test_dry_run_deletes_nothing(self):
        ws = self.workspace("pushed")
        out = self.run_main("--root", str(self.root), "cleanup", "--dry-run")
        self.assertIn("Dry run: nothing deleted.", out)
        self.assertTrue(ws.exists())

    def test_cleanup_without_terminal_refuses(self):
        ws = self.workspace("pushed")
        with patch.object(aw, "interactive", return_value=False):
            with self.assertRaises(aw.Refuse):
                self.run_main("--root", str(self.root), "cleanup")
        self.assertTrue(ws.exists())

    def test_confirmed_cleanup_removes_only_safe_workspaces(self):
        pushed = self.workspace("pushed")
        unpushed = self.workspace("unpushed", pushed=False)
        with (
            patch.object(aw, "interactive", return_value=True),
            patch("builtins.input", return_value="yes"),
        ):
            out = self.run_main("--root", str(self.root), "cleanup")
        self.assertIn("DEL    pushed", out)
        self.assertFalse(pushed.exists())
        self.assertTrue(unpushed.exists())

    def test_declined_cleanup_deletes_nothing(self):
        pushed = self.workspace("pushed")
        with (
            patch.object(aw, "interactive", return_value=True),
            patch("builtins.input", return_value="no"),
        ):
            out = self.run_main("--root", str(self.root), "cleanup")
        self.assertIn("Nothing deleted.", out)
        self.assertTrue(pushed.exists())

    def test_keep_marks_workspace(self):
        ws = self.workspace("pushed")
        self.run_main("--root", str(self.root), "keep", "pushed")
        self.assertTrue((ws / aw.KEEP_MARKER).exists())
        self.assertEqual(self.verdicts(), {"pushed": aw.PROTECTED})

    def test_keep_rejects_paths_outside_root(self):
        for name in ("../escape", "missing", "a/b"):
            with self.assertRaises(aw.Refuse):
                self.run_main("--root", str(self.root), "keep", name)

    def test_missing_root_is_not_an_error(self):
        out = self.run_main("--root", str(self.home / "nowhere"), "status")
        self.assertIn("No agent workspaces yet", out)

    def test_root_from_environment(self):
        with patch.dict(os.environ, {aw.ROOT_ENV: str(self.home / "elsewhere")}):
            self.assertEqual(aw.default_root(), self.home / "elsewhere")


if __name__ == "__main__":
    unittest.main()
