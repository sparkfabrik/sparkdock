"""Sparkdock terminal callback: compact provisioning output for people.

It prints one line per finished task, debug messages, warnings and failures, and
shows the running task with its elapsed time. Skipped tasks are only counted.
A run without failures ends with a recap of the changes and ignored failures.
The full result of every task goes to ~/.cache/sparkdock/ansible.log, or to
the file in SPARKDOCK_ANSIBLE_LOG.

run_ansible_playbook (bin/common/utils.sh) enables it. The TUI uses the line
protocol in sparkdock.py instead.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import threading
import time

from ansible.plugins.callback import CallbackBase

DEBUG_ACTIONS = ("debug", "ansible.builtin.debug", "ansible.legacy.debug")
# sf-toolbox runs as root and sets the variable, so the log stays in the home
# of the user.
LOG_PATH = os.environ.get("SPARKDOCK_ANSIBLE_LOG") or os.path.join(
    "~", ".cache", "sparkdock", "ansible.log"
)
MAX_DETAIL_LINES = 40
# Only these result fields go to the log. Others can hold secrets, such as the
# exported environment in the facts or a whole file read by slurp.
LOGGED_KEYS = (
    "msg",
    "cmd",
    "rc",
    "stdout",
    "stderr",
    "module_stdout",
    "module_stderr",
    "path",
    "dest",
    "state",
    "changed",
    "false_condition",
    "skip_reason",
    "censored",
)
RECAP_MARKS = ("~", "!")
GENERIC_ERRORS = ("Task failed.", "Module failed.")
ANSI_CODES = re.compile(r"\x1b\[[0-9;]*m")
# Warnings that a script prints while it succeeds: log_warn or the emoji.
WARNING_LINE = re.compile(r"\s*(\[?WARN\b|⚠)")
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def format_elapsed(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m{seconds % 60:02d}s"


def flatten(value):
    """Return the text lines of a debug message, which can be a nested list."""
    if isinstance(value, (list, tuple)):
        return [line for item in value for line in flatten(item)]
    return str(value).splitlines()


def loggable(res):
    clean = {key: res[key] for key in LOGGED_KEYS if key in res}
    label = res.get("_ansible_item_label")
    if isinstance(label, str):
        clean["item"] = label
    if isinstance(res.get("results"), list):
        clean["results"] = [
            loggable(item) for item in res["results"] if isinstance(item, dict)
        ]
    return clean


def error_causes(result):
    """Return the messages of the exception chain, which ansible-core 2.19 and
    later keep outside the result."""
    causes = []
    # The exception is not censored for a no_log task.
    if not result._task.no_log and "censored" not in result._result:
        event = getattr(getattr(result, "exception", None), "event", None)
        while event is not None:
            if event.msg not in GENERIC_ERRORS:
                causes.append(event.msg)
            event = getattr(getattr(event, "chain", None), "event", None)
    return causes


class LiveLine:
    """The running task, redrawn in place on a terminal.

    It writes to the file descriptor, not to sys.stdout: Ansible forks its
    workers while this thread runs, and a fork that copies a held sys.stdout
    lock would block the worker.
    """

    def __init__(self):
        self.enabled = sys.stdout.isatty() and os.environ.get("TERM") != "dumb"
        self._thread = None
        self._stop = threading.Event()
        self.items = 0

    def start(self, name):
        self.stop()
        self.items = 0
        if not self.enabled:
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(name, self._stop), daemon=True
        )
        self._thread.start()

    def stop(self):
        if self._thread is None:
            return
        self._stop.set()
        self._thread.join()
        self._thread = None

    def _run(self, name, stop):
        started = time.monotonic()
        frame = 0
        while not stop.wait(0.2):
            spinner = SPINNER[frame % len(SPINNER)]
            elapsed = format_elapsed(time.monotonic() - started)
            text = f"  {spinner} {name}  {elapsed}"
            if self.items:
                text += f" ({self.items} done)"
            width = shutil.get_terminal_size().columns
            # The cursor goes back to column 0, so a warning printed meanwhile
            # overwrites this line.
            self._write("\r\x1b[K" + text[: max(width - 1, 1)] + "\r")
            frame += 1
        if frame:
            self._write("\r\x1b[K")

    @staticmethod
    def _write(text):
        try:
            os.write(sys.stdout.fileno(), text.encode("utf-8"))
        except OSError:
            pass


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "stdout"
    CALLBACK_NAME = "sparkdock_terminal"

    def __init__(self):
        super().__init__()
        self.live = LiveLine()
        self.run_started = self.task_started = time.monotonic()
        self.log = self._open_log()
        self.failed_items = []
        self.recap = []

    @staticmethod
    def _open_log():
        path = os.path.expanduser(LOG_PATH)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            # Root can write here in the home of a user: never follow a symlink.
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
            fd = os.open(path, flags, 0o600)
            os.fchmod(fd, 0o600)
        except OSError:
            return None
        return os.fdopen(fd, "w", encoding="utf-8", errors="replace", buffering=1)

    def _log(self, text):
        if self.log is None:
            return
        try:
            self.log.write(text + "\n")
        except OSError as error:
            # A full disk must not hide the task output.
            self.log = None
            self._print(f"  ! Log stopped: {error}", color="yellow")

    def _log_result(self, status, result):
        if self.log is None:
            return
        details = loggable(result._result)
        causes = [cause for _, item in self.failed_items for cause in item]
        causes = causes or error_causes(result)
        if causes:
            details["causes"] = causes
        elapsed = time.monotonic() - self.task_started
        dump = self._dump_results(details, indent=2)
        self._log(f"{status} ({elapsed:.1f}s) {dump}")

    def _print(self, text, color=None):
        self._display.display(text, color=color)

    def _line(self, mark, text, color):
        if mark in RECAP_MARKS:
            self.recap.append((f"  {mark} {text}", color))
        elapsed = time.monotonic() - self.task_started
        if elapsed >= 1:
            text += "  " + format_elapsed(elapsed)
        self._print(f"  {mark} {text}", color=color)

    def _finish(self, status, result):
        """Common work for a finished task. Returns its name and result."""
        self.live.stop()
        res = result._result
        self._log_result(status, result)
        self._handle_warnings(res)
        return result._task.get_name().strip(), res

    def _with_items(self, name, items):
        """Add the loop items to a task name, or their count if not text."""
        if not items:
            return name
        labels = [self._get_item_label(item) for item in items]
        if all(isinstance(label, str) for label in labels):
            return f"{name}: {', '.join(labels)}"
        return f"{name} ({len(items)} items)"

    def _print_warnings(self, res):
        for key in ("stderr", "stdout"):
            for line in flatten(res.get(key) or ""):
                line = ANSI_CODES.sub("", line)
                if WARNING_LINE.match(line):
                    self._print("    " + line.strip(), color="yellow")

    def _print_detail(self, res, causes):
        message = "\n".join(flatten(res.get("msg") or ""))
        res = dict(
            res, msg=[message, [cause for cause in causes if cause not in message]]
        )
        seen = []
        for key in ("msg", "module_stderr", "stderr", "module_stdout", "stdout"):
            lines = flatten(res.get(key) or "")
            if not any(line.strip() for line in lines) or lines in seen:
                continue
            seen.append(lines)
            hidden = len(lines) - MAX_DETAIL_LINES
            if hidden > 0:
                self._print(f"      ... {hidden} lines hidden")
                lines = lines[hidden:]
            for line in lines:
                self._print("      " + line)

    def v2_playbook_on_play_start(self, play):
        self.live.stop()
        name = (play.name or "").strip()
        self._log(f"\nPLAY [{name}]")
        if name:
            self._print(name, color="bright blue")

    def v2_playbook_on_task_start(self, task, is_conditional):
        name = task.get_name().strip()
        self.task_started = time.monotonic()
        self.failed_items = []
        self._log(f"\nTASK [{name}]")
        self.live.start(name)

    def v2_playbook_on_handler_task_start(self, task):
        self.v2_playbook_on_task_start(task, False)

    def _item_done(self, result):
        self.live.items += 1

    v2_runner_item_on_ok = _item_done
    v2_runner_item_on_skipped = _item_done

    def v2_runner_item_on_failed(self, result):
        self._item_done(result)
        self.failed_items.append((result._result, error_causes(result)))

    def v2_runner_on_ok(self, result):
        changed = result._result.get("changed", False)
        name, res = self._finish("changed" if changed else "ok", result)
        items = res.get("results") if result._task.loop else None
        if result._task.action in DEBUG_ACTIONS:
            for item in items or [res]:
                if item.get("skipped"):
                    continue
                for line in flatten(item.get("msg", "")):
                    self._print("    " + line)
        elif changed:
            changed_items = [item for item in items or [] if item.get("changed")]
            self._line("~", self._with_items(name, changed_items), "yellow")
        else:
            self._line("✓", name, "green")
        for item in items or [res]:
            self._print_warnings(item)

    def v2_runner_on_failed(self, result, ignore_errors=False):
        status = "ignored" if ignore_errors else "failed"
        name, res = self._finish(status, result)
        title = self._with_items(name, [item for item, _ in self.failed_items])
        if ignore_errors:
            # A failed item can be marked as changed too, without "failed".
            failed = [self._get_item_label(item) for item, _ in self.failed_items]
            changed_items = [
                item
                for item in res.get("results") or []
                if item.get("changed") and self._get_item_label(item) not in failed
            ]
            if changed_items:
                self._line("~", self._with_items(name, changed_items), "yellow")
            self._line("!", title + " (failed, ignored)", "yellow")
            return
        self._line("✗", title, "red")
        for item, causes in self.failed_items or [(res, error_causes(result))]:
            self._print_detail(item, causes)

    def v2_runner_on_unreachable(self, result):
        self.v2_runner_on_failed(result)

    def v2_runner_on_skipped(self, result):
        self._finish("skipped", result)

    def v2_playbook_on_stats(self, stats):
        self.live.stop()
        counts = [
            ("ok", sum(stats.ok.values()) - sum(stats.changed.values())),
            ("changed", sum(stats.changed.values())),
            ("skipped", sum(stats.skipped.values())),
            ("rescued", sum(stats.rescued.values())),
            ("ignored", sum(stats.ignored.values())),
            ("failed", sum(stats.failures.values()) + sum(stats.dark.values())),
        ]
        always = ("ok", "changed", "failed")
        summary = ", ".join(
            f"{count} {label}" for label, count in counts if count or label in always
        )
        summary += " in " + format_elapsed(time.monotonic() - self.run_started)
        self._log("\n" + summary)
        # After a failure, its reason must stay the last thing on screen.
        if self.recap and not counts[-1][1]:
            self._print("")
            self._print("Recap", color="bright blue")
            for text, color in self.recap:
                self._print(text, color=color)
        self._print("")
        self._print(summary, color="red" if counts[-1][1] else "green")
        if self.log is not None:
            self._print("Full log: " + LOG_PATH)
