"""harness_guards: guard discovery and the shared status machinery."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness_guards import base  # noqa: E402


class HarnessGuardsTest(unittest.TestCase):
    def test_every_module_declares_a_guard_in_file_name_order(self):
        names = [g.name for g in base.guards()]
        self.assertEqual(
            names,
            [
                "Claude Code writing guard",
                "Codex writing guard",
                "Codex agent kubeconfig",
                "Claude Code agent kubeconfig",
            ],
        )

    def test_every_guard_script_exists(self):
        for guard in base.guards():
            if guard.script is not None:
                self.assertTrue((base.SCRIPTS / guard.script).is_file(), guard.script)
            else:
                self.assertTrue(guard.managed_by, guard.name)

    def test_unknown_action_prints_usage(self):
        self.assertEqual(base.main(["harness-guards.py", "nope"]), 2)


if __name__ == "__main__":
    unittest.main()
