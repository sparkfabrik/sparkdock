"""agent_workspaces.py: verdicts, dry run, keep marker and confirmed cleanup."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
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
REAL_DOCKER_USERS = aw.docker_users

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
        self.root = self.home / "sparkfabrik/agents-ws"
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
        extra = patch.object(aw, "EXTRA_ALIASES", [])
        extra.start()
        self.addCleanup(extra.stop)

    def workspace(self, name, pushed=True):
        repo = self.root / name / "repo"
        sh("git", "clone", "-q", str(self.remote), str(repo))
        (repo / "file.txt").write_text(name)
        sh("git", "add", ".", cwd=repo)
        sh("git", "commit", "-q", "-m", name, cwd=repo)
        if pushed:
            sh(
                "git",
                "push",
                "-q",
                "origin",
                f"HEAD:refs/heads/{name.replace(' ', '-')}",
                cwd=repo,
            )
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

    def commit(self, repo, msg):
        (repo / f"{msg}.txt").write_text(msg)
        sh("git", "add", ".", cwd=repo)
        sh("git", "commit", "-q", "-m", msg, cwd=repo)

    def test_bare_repo_with_unpushed_branch_is_unsafe(self):
        ws = self.workspace("bare")
        sh("git", "clone", "-q", "--bare", str(self.remote), str(ws / "mirror.git"))
        work = ws / "work"
        sh("git", "clone", "-q", str(ws / "mirror.git"), str(work))
        self.commit(work, "lost")
        sh("git", "push", "-q", "origin", "HEAD:refs/heads/lost", cwd=work)
        shutil.rmtree(work)
        age(ws)
        self.assertEqual(self.verdicts(), {"bare": aw.UNSAFE})

    def test_deep_repo_is_found(self):
        ws = self.workspace("deep")
        nested = ws / "a/b/c/d/e/repo"
        sh("git", "init", "-q", str(nested))
        self.commit(nested, "deep")
        age(ws)
        self.assertEqual(self.verdicts(), {"deep": aw.UNSAFE})

    def test_repo_inside_vendor_is_found(self):
        ws = self.workspace("vend")
        (ws / "repo/.gitignore").write_text("vendor/\n")
        sh("git", "add", ".", cwd=ws / "repo")
        sh("git", "commit", "-q", "-m", "ignore", cwd=ws / "repo")
        sh("git", "push", "-q", "origin", "HEAD:refs/heads/vend", cwd=ws / "repo")
        sh("git", "fetch", "-q", "origin", cwd=ws / "repo")
        pkg = ws / "repo/vendor/pkg"
        sh("git", "init", "-q", str(pkg))
        self.commit(pkg, "pkg")
        age(ws)
        self.assertEqual(self.verdicts(), {"vend": aw.UNSAFE})

    def test_submodule_branch_is_checked(self):
        ws = self.workspace("sub")
        repo = ws / "repo"
        source = self.remote.parent / "mod-source"
        sh("git", "init", "-q", str(source))
        self.commit(source, "base")
        sh(
            "git",
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            "-q",
            str(source),
            "mod",
            cwd=repo,
        )
        mod = repo / "mod"
        sh("git", "checkout", "-q", "-b", "side", cwd=mod)
        self.commit(mod, "side")
        sh("git", "checkout", "-q", "--detach", "HEAD~1", cwd=mod)
        sh("git", "add", ".", cwd=repo)
        sh("git", "commit", "-q", "-m", "sub", cwd=repo)
        sh("git", "push", "-q", "origin", "HEAD:refs/heads/sub", cwd=repo)
        sh("git", "fetch", "-q", "origin", cwd=repo)
        age(ws)
        self.assertEqual(self.verdicts(), {"sub": aw.UNSAFE})

    def test_untracked_file_hidden_by_config_is_seen(self):
        ws = self.workspace("untr")
        sh("git", "config", "status.showUntrackedFiles", "no", cwd=ws / "repo")
        (ws / "repo/notes.txt").write_text("x")
        age(ws)
        self.assertEqual(self.verdicts(), {"untr": aw.UNSAFE})

    def test_terraform_module_cache_is_ignored(self):
        ws = self.workspace("tfcache")
        (ws / "repo/.git/info/exclude").write_text(".terraform/\n")
        cached = ws / "repo/.terraform/modules/net"
        sh("git", "init", "-q", str(cached))
        self.commit(cached, "module")
        age(ws)
        self.assertEqual(self.verdicts(), {"tfcache": aw.DELETE})

    def test_transcript_mention_marks_busy(self):
        self.workspace("pushed")
        transcripts = self.home / ".claude/projects/p"
        transcripts.mkdir(parents=True)
        (transcripts / "s.jsonl").write_text(f'{{"cwd": "{self.root}/pushed/repo"}}')
        self.assertEqual(self.verdicts(), {"pushed": aw.BUSY})

    def test_transcript_names_with_spaces_match_whole(self):
        self.workspace("fix")
        self.workspace("fix login")
        transcripts = self.home / ".claude/projects/p"
        transcripts.mkdir(parents=True)
        (transcripts / "s.jsonl").write_text(f'{{"cwd": "{self.root}/fix login/repo"}}')
        self.assertEqual(self.verdicts(), {"fix": aw.DELETE, "fix login": aw.BUSY})

    def test_container_mounting_an_ancestor_marks_every_workspace_busy(self):
        def fake_run(cmd, timeout=60):
            if cmd[:2] == ["docker", "ps"]:
                return subprocess.CompletedProcess(cmd, 0, "abc\n", "")
            item = {
                "Name": "/dev",
                "State": {"Running": True},
                "Mounts": [{"Source": str(self.home)}],
            }
            return subprocess.CompletedProcess(cmd, 0, json.dumps([item]), "")

        with (
            patch.object(aw.shutil, "which", return_value="/usr/bin/docker"),
            patch.object(aw, "run", side_effect=fake_run),
        ):
            users, _count, _error = REAL_DOCKER_USERS(self.root)
        self.assertEqual(users, {aw.ALL_WORKSPACES: {"dev (running)"}})
        self.workspace("pushed")
        with patch.object(aw, "docker_users", return_value=(users, 1, None)):
            self.assertEqual(self.verdicts(), {"pushed": aw.BUSY})

    def confirm_then(self, action):
        def fake_confirm(_question):
            action()
            return True

        return patch.object(aw, "confirm", side_effect=fake_confirm)

    def test_cache_is_kept_when_workspace_is_marked_after_the_plan(self):
        ws = self.workspace("unpushed", pushed=False)
        (ws / "repo/.gitignore").write_text("node_modules/\n")
        cache = ws / "repo/node_modules"
        cache.mkdir()
        (cache / "blob").write_bytes(os.urandom(2 * 1024 * 1024))
        age(ws)
        with (
            patch.object(aw, "interactive", return_value=True),
            self.confirm_then(lambda: (ws / aw.KEEP_MARKER).touch()),
        ):
            out = self.run_main("--root", str(self.root), "cleanup", "--include-caches")
        self.assertIn("SKIP", out)
        self.assertTrue(cache.exists())

    def test_log_replaced_after_the_plan_is_kept(self):
        log = self.root / "agent.log"
        log.write_text("old")
        long_ago = time.time() - 40 * aw.DAY
        age(log, long_ago)

        def replace():
            log.unlink()
            log.write_text("new writer")
            age(log, long_ago)

        with (
            patch.object(aw, "LOG_MIN_BYTES", 1),
            patch.object(aw, "interactive", return_value=True),
            self.confirm_then(replace),
        ):
            out = self.run_main("--root", str(self.root), "cleanup", "--include-logs")
        self.assertIn("changed, replaced or open since the plan", out)
        self.assertEqual(log.read_text(), "new writer")

    def old_workspace_with_worktree(self):
        old = self.home / ".local/spark/agent-workspaces"
        main = old / "main-task" / "repo"
        sh("git", "clone", "-q", str(self.remote), str(main))
        self.commit(main, "base")
        sh(
            "git",
            "worktree",
            "add",
            "-q",
            "-b",
            "side",
            str(old / "side-task" / "wt"),
            cwd=main,
        )
        return old

    def test_migrate_moves_workspaces_and_repairs_worktrees(self):
        old = self.old_workspace_with_worktree()
        with (
            patch.object(aw, "interactive", return_value=True),
            patch("builtins.input", return_value="yes"),
        ):
            out = self.run_main("--root", str(self.root), "migrate")
        self.assertIn("MOVE   main-task", out)
        self.assertFalse(old.exists())
        wt = self.root / "side-task" / "wt"
        sh("git", "status", cwd=wt)
        listed = subprocess.run(
            ["git", "worktree", "list"],
            cwd=self.root / "main-task" / "repo",
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn(str(wt), listed)
        self.assertNotIn("prunable", listed)

    def test_migrate_skips_busy_workspace_and_keeps_old_root(self):
        old = self.old_workspace_with_worktree()
        busy = {str(old / "side-task" / "wt" / "file")}
        with (
            patch.object(aw, "busy_paths", return_value=busy),
            patch.object(aw, "interactive", return_value=True),
            patch("builtins.input", return_value="yes"),
        ):
            out = self.run_main("--root", str(self.root), "migrate")
        self.assertIn("SKIP   side-task", out)
        self.assertTrue((old / "side-task").exists())
        self.assertTrue((self.root / "main-task").exists())

    def test_migrate_dry_run_moves_nothing(self):
        old = self.old_workspace_with_worktree()
        out = self.run_main("--root", str(self.root), "migrate", "--dry-run")
        self.assertIn("Dry run: nothing moved.", out)
        self.assertTrue((old / "main-task").exists())

    def test_status_reports_previous_location(self):
        self.old_workspace_with_worktree()
        with patch.object(aw.platform, "system", return_value="Darwin"):
            out = self.run_main("--root", str(self.root), "status")
        self.assertIn("the previous location, still holds 2 entries", out)
        self.assertIn("sjust sf-harness-agent-workspaces migrate", out)

    def test_migrate_without_old_root(self):
        out = self.run_main("--root", str(self.root), "migrate")
        self.assertIn("Nothing to migrate", out)

    def alias(self):
        link = self.home / "webapps-agents"
        link.symlink_to(self.root)
        return link

    def test_transcript_naming_an_alias_marks_busy(self):
        self.workspace("pushed")
        link = self.alias()
        transcripts = self.home / ".claude/projects/p"
        transcripts.mkdir(parents=True)
        (transcripts / "s.jsonl").write_text(f'{{"cwd": "{link}/pushed/repo"}}')
        self.assertEqual(self.verdicts(), {"pushed": aw.BUSY})

    def test_symlink_root_is_accepted(self):
        self.workspace("pushed")
        link = self.alias()
        out = self.run_main("--root", str(link), "status")
        self.assertIn("pushed", out)
        self.assertIn(str(link), out)

    def test_container_mounting_an_alias_marks_workspace_busy(self):
        link = self.alias()

        def fake_run(cmd, timeout=60):
            if cmd[:2] == ["docker", "ps"]:
                return subprocess.CompletedProcess(cmd, 0, "abc\n", "")
            item = {
                "Name": "/app",
                "State": {"Running": True},
                "Mounts": [{"Source": f"{link}/pushed/repo"}],
            }
            return subprocess.CompletedProcess(cmd, 0, json.dumps([item]), "")

        with (
            patch.object(aw.shutil, "which", return_value="/usr/bin/docker"),
            patch.object(aw, "run", side_effect=fake_run),
        ):
            users, _count, _error = REAL_DOCKER_USERS(self.root, [str(link)])
        self.assertEqual(users, {"pushed": {"app (running)"}})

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

    def noindex(self, *argv, system="Darwin", busy=()):
        with (
            patch.object(aw.platform, "system", return_value=system),
            patch.object(aw, "busy_paths", return_value=set(busy)),
        ):
            return self.run_main(*argv, "noindex")

    def test_noindex_moves_root_and_keeps_worktrees_working(self):
        main = self.root / "main-task" / "repo"
        sh("git", "clone", "-q", str(self.remote), str(main))
        self.commit(main, "base")
        wt = self.root / "side-task" / "wt"
        sh("git", "worktree", "add", "-q", "-b", "side", str(wt), cwd=main)
        out = self.noindex("--root", str(self.root))
        data = self.root.with_name("agents-ws.noindex")
        self.assertIn("Moved", out)
        self.assertTrue(self.root.is_symlink())
        self.assertEqual(Path(os.path.realpath(self.root)), data)
        sh("git", "status", cwd=wt)
        sh("git", "status", cwd=data / "side-task" / "wt")
        self.assertIn("main-task", self.run_main("--root", str(self.root), "status"))

    def test_noindex_twice_changes_nothing(self):
        self.noindex("--root", str(self.root))
        out = self.noindex("--root", str(self.root))
        self.assertIn("already points to", out)

    def test_noindex_creates_missing_root(self):
        self.root.rmdir()
        out = self.noindex("--root", str(self.root))
        self.assertIn("Created", out)
        self.assertTrue(self.root.is_symlink())
        self.assertTrue(self.root.with_name("agents-ws.noindex").is_dir())

    def test_noindex_skips_busy_root(self):
        self.workspace("pushed")
        busy = {str(self.root / "pushed" / "repo" / "file.txt")}
        with self.assertRaises(aw.Refuse):
            self.noindex("--root", str(self.root), busy=busy)
        self.assertFalse(self.root.is_symlink())

    def test_noindex_skips_root_used_by_running_container(self):
        self.workspace("pushed")
        users = ({"pushed": {"web (running)"}}, 1, None)
        with (
            patch.object(aw, "docker_users", return_value=users),
            self.assertRaises(aw.Refuse),
        ):
            self.noindex("--root", str(self.root))
        self.assertFalse(self.root.is_symlink())

    def test_noindex_ignores_stopped_container(self):
        self.workspace("pushed")
        users = ({"pushed": {"web (stopped)"}}, 1, None)
        with patch.object(aw, "docker_users", return_value=users):
            self.noindex("--root", str(self.root))
        self.assertTrue(self.root.is_symlink())

    def test_noindex_refuses_symlink_to_another_directory(self):
        self.root.rmdir()
        other = self.home / "other"
        other.mkdir()
        self.root.symlink_to(other)
        with self.assertRaises(aw.Refuse):
            self.noindex("--root", str(self.root))

    def test_noindex_does_nothing_on_linux(self):
        out = self.noindex("--root", str(self.root), system="Linux")
        self.assertIn("only on macOS", out)
        self.assertFalse(self.root.is_symlink())

    def test_noindex_leaves_directory_set_by_environment(self):
        with patch.dict(os.environ, {aw.ROOT_ENV: str(self.root)}):
            out = self.noindex()
        self.assertIn("left as it is", out)
        self.assertFalse(self.root.is_symlink())

    def test_migrate_into_noindex_root(self):
        old = self.old_workspace_with_worktree()
        self.root.rmdir()
        self.noindex("--root", str(self.root))
        out = self.run_main("--root", str(self.root), "migrate")
        self.assertIn("MOVE   main-task", out)
        self.assertFalse(old.exists())
        sh("git", "status", cwd=self.root / "side-task" / "wt")

    def test_noindex_recreates_missing_data_directory(self):
        self.noindex("--root", str(self.root))
        data = self.root.with_name("agents-ws.noindex")
        data.rmdir()
        out = self.noindex("--root", str(self.root))
        self.assertIn("Created", out)
        self.assertTrue(data.is_dir())

    def test_noindex_recreates_missing_symlink(self):
        self.root.rename(self.root.with_name("agents-ws.noindex"))
        self.noindex("--root", str(self.root))
        self.assertTrue(self.root.is_symlink())

    def test_noindex_refuses_when_both_directories_exist(self):
        self.root.with_name("agents-ws.noindex").mkdir()
        with self.assertRaises(aw.Refuse):
            self.noindex("--root", str(self.root))
        self.assertFalse(self.root.is_symlink())

    def test_noindex_refuses_file_root(self):
        self.root.rmdir()
        self.root.write_text("")
        with self.assertRaises(aw.Refuse):
            self.noindex("--root", str(self.root))

    def test_noindex_waits_when_docker_does_not_answer(self):
        self.workspace("pushed")
        users = ({}, 0, "docker did not answer within 20s")
        with (
            patch.object(aw, "docker_users", return_value=users),
            self.assertRaises(aw.Refuse),
        ):
            self.noindex("--root", str(self.root))
        self.assertFalse(self.root.is_symlink())

    def test_noindex_waits_when_docker_inspect_fails(self):
        self.workspace("pushed")
        with (
            patch.object(
                aw, "docker_users", return_value=({}, 1, "docker inspect failed")
            ),
            self.assertRaises(aw.Refuse),
        ):
            self.noindex("--root", str(self.root))
        self.assertFalse(self.root.is_symlink())

    def test_noindex_moves_when_docker_is_not_running(self):
        self.workspace("pushed")
        users = ({}, 0, "Cannot connect to the Docker daemon")
        with patch.object(aw, "docker_users", return_value=users):
            self.noindex("--root", str(self.root))
        self.assertTrue(self.root.is_symlink())

    def test_noindex_resolves_symlinked_parent(self):
        link = self.home / "sf"
        link.symlink_to(self.root.parent)
        busy = {str(self.root / "x" / "file")}
        with self.assertRaises(aw.Refuse):
            self.noindex("--root", str(link / "agents-ws"), busy=busy)

    def test_noindex_replaces_empty_root_recreated_during_move(self):
        self.workspace("pushed")
        real_rename = os.rename

        def rename_then_recreate(src, dst):
            real_rename(src, dst)
            os.mkdir(src)

        with patch.object(aw.os, "rename", rename_then_recreate):
            self.noindex("--root", str(self.root))
        self.assertTrue(self.root.is_symlink())
        self.assertTrue((self.root / "pushed").is_dir())

    def test_noindex_refuses_root_refilled_during_move(self):
        self.workspace("pushed")
        real_rename = os.rename

        def rename_then_refill(src, dst):
            real_rename(src, dst)
            os.makedirs(os.path.join(src, "new"))

        with (
            patch.object(aw.os, "rename", rename_then_refill),
            self.assertRaises(aw.Refuse),
        ):
            self.noindex("--root", str(self.root))
        self.assertTrue((self.root.with_name("agents-ws.noindex") / "pushed").is_dir())

    def test_worktrees_created_before_noindex_can_be_cleaned(self):
        main = self.root / "task" / "repo"
        sh("git", "clone", "-q", str(self.remote), str(main))
        self.commit(main, "base")
        sh("git", "push", "-q", "origin", "HEAD:refs/heads/base", cwd=main)
        sh("git", "fetch", "-q", "origin", cwd=main)
        sh(
            "git",
            "worktree",
            "add",
            "-q",
            "--detach",
            str(self.root / "task" / "wt"),
            cwd=main,
        )
        self.noindex("--root", str(self.root))
        age(self.root.with_name("agents-ws.noindex") / "task")
        entries, _plan, _signals, _now = aw.scan(
            Path(os.path.realpath(self.root)), 3, strict=False
        )
        verdicts = {e["name"]: (e["verdict"], e["reason"]) for e in entries}
        self.assertEqual(verdicts["task"][0], aw.DELETE, verdicts)


if __name__ == "__main__":
    unittest.main()
