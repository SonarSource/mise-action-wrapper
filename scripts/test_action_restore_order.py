#!/usr/bin/env python3
import copy
import re
import unittest

from check_upstream_contract import ROOT, load_yaml

UPSTREAM = "step-security/mise-action"
RESTORE_STEP = "Restore mise tools cache"
MISE_BINARY_USE = re.compile(r"MISE_BIN|bin/mise|^\s*(?:[A-Z_]+=\S+\s+)*mise(?:\s|$)", re.MULTILINE)


def order_errors(steps):
    names = [step.get("name") for step in steps]
    if RESTORE_STEP not in names:
        return [f"step {RESTORE_STEP!r} is missing"]
    restore = names.index(RESTORE_STEP)
    installs = [i for i, step in enumerate(steps) if str(step.get("uses", "")).startswith(UPSTREAM)]
    if not installs:
        return [f"no step uses {UPSTREAM}"]
    install = installs[0]
    if install <= restore:
        return [f"{UPSTREAM} must run after {RESTORE_STEP!r}"]
    errors = []
    for step in steps[restore + 1 : install]:
        if MISE_BINARY_USE.search(str(step.get("run", ""))):
            errors.append(
                f"step {step.get('name')!r} invokes mise before the install step"
            )
    return errors


def steps_of(action_text):
    return load_yaml(action_text)["runs"]["steps"]


class RestoreOrderTest(unittest.TestCase):
    def setUp(self):
        self.steps = steps_of((ROOT / "action.yaml").read_text())

    def test_action_yaml_runs_no_mise_between_restore_and_install(self):
        self.assertEqual(order_errors(self.steps), [])

    def test_mise_binary_run_before_install_is_reported(self):
        steps = copy.deepcopy(self.steps)
        restore = [s.get("name") for s in steps].index(RESTORE_STEP)
        steps.insert(restore + 1, {"name": "Check", "shell": "bash", "run": '"$MISE_BIN" --version'})
        self.assertEqual(
            order_errors(steps),
            ["step 'Check' invokes mise before the install step"],
        )

    def test_bare_mise_command_before_install_is_reported(self):
        steps = copy.deepcopy(self.steps)
        restore = [s.get("name") for s in steps].index(RESTORE_STEP)
        steps.insert(restore + 1, {"name": "Check", "shell": "bash", "run": "mise --version"})
        self.assertEqual(len(order_errors(steps)), 1)

    def test_benign_step_between_restore_and_install_is_allowed(self):
        steps = copy.deepcopy(self.steps)
        restore = [s.get("name") for s in steps].index(RESTORE_STEP)
        steps.insert(restore + 1, {"name": "Log", "shell": "bash", "run": 'echo "cache restored"'})
        self.assertEqual(order_errors(steps), [])

    def test_install_before_restore_is_reported(self):
        steps = list(reversed(self.steps))
        self.assertEqual(order_errors(steps), [f"{UPSTREAM} must run after {RESTORE_STEP!r}"])

    def test_missing_restore_step_is_reported(self):
        steps = [s for s in self.steps if s.get("name") != RESTORE_STEP]
        self.assertEqual(order_errors(steps), [f"step {RESTORE_STEP!r} is missing"])


if __name__ == "__main__":
    unittest.main()
