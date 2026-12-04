#!/usr/bin/env python3
import copy
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from check_upstream_contract import ROOT
from test_action_restore_order import RESTORE_STEP, UPSTREAM, order_errors, steps_of

SCRIPT = ROOT / "scripts" / "clean-restored-shims.sh"
CLEAN_STEP = "Remove mise from restored shims"
MISE_NAMES = ("mise", "mise.exe", "mise.com", "mise.cmd", "mise.bat", "mise.ps1")


class CleanRestoredShimsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_dir = Path(tmp.name).resolve() / "mise"
        self.shims = self.data_dir / "shims"
        self.shims.mkdir(parents=True)

    def clean(self, data_dir=None, **extra_env):
        env = {**os.environ, "MISE_DATA_DIR": str(data_dir or self.data_dir), **extra_env}
        return subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True)

    def test_removes_only_mise_executables(self):
        for name in (*MISE_NAMES, "node", "node.exe", "mise-en-place", "xmise"):
            (self.shims / name).write_text("shim")
        result = self.clean()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(p.name for p in self.shims.iterdir()), ["mise-en-place", "node", "node.exe", "xmise"])

    def test_removes_mise_files_with_every_pathext_extension(self):
        for name in ("mise.vbs", "mise.js", "node.vbs", "mise.a/b"):
            (self.shims / name.replace("/", "_")).write_text("shim")
        result = self.clean(PATHEXT=".COM;.EXE;.VBS;.JS;;.a/b;noext")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(p.name for p in self.shims.iterdir()), ["mise.a_b", "node.vbs"])

    def test_works_without_pathext(self):
        (self.shims / "mise.com").write_text("shim")
        env = {k: v for k, v in os.environ.items() if k != "PATHEXT"}
        env["MISE_DATA_DIR"] = str(self.data_dir)
        result = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.shims.iterdir()), [])

    def test_works_with_an_empty_pathext_on_every_available_bash(self):
        (self.shims / "mise.com").write_text("shim")
        for bash in ("/bin/bash", shutil.which("bash")):
            if not bash or not os.access(bash, os.X_OK):
                continue
            with self.subTest(bash=bash):
                (self.shims / "mise.com").write_text("shim")
                env = {**os.environ, "MISE_DATA_DIR": str(self.data_dir), "PATHEXT": ""}
                result = subprocess.run([bash, str(SCRIPT)], env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(list(self.shims.iterdir()), [])

    def test_keeps_the_mise_binary_outside_shims(self):
        binary = self.data_dir / "bin" / "mise"
        binary.parent.mkdir()
        binary.write_text("binary")
        (self.shims / "mise").write_text("shim")
        self.assertEqual(self.clean().returncode, 0)
        self.assertTrue(binary.exists())

    def test_removes_a_symlink_without_touching_its_target(self):
        target = self.data_dir / "target"
        target.write_text("target")
        (self.shims / "mise").symlink_to(target)
        self.assertEqual(self.clean().returncode, 0)
        self.assertFalse((self.shims / "mise").is_symlink())
        self.assertTrue(target.exists())

    def test_missing_shims_directory_is_not_an_error(self):
        self.assertEqual(self.clean(self.data_dir / "absent").returncode, 0)

    def test_requires_the_data_directory(self):
        env = {k: v for k, v in os.environ.items() if k != "MISE_DATA_DIR"}
        result = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)


class CleanStepOrderTest(unittest.TestCase):
    def setUp(self):
        self.steps = steps_of((ROOT / "action.yaml").read_text())
        self.names = [step.get("name") for step in self.steps]

    def test_clean_step_sits_between_restore_and_install(self):
        install = next(i for i, s in enumerate(self.steps) if str(s.get("uses", "")).startswith(UPSTREAM))
        self.assertIn(CLEAN_STEP, self.names)
        self.assertEqual(self.names.index(CLEAN_STEP), self.names.index(RESTORE_STEP) + 1)
        self.assertLess(self.names.index(CLEAN_STEP), install)

    def test_clean_step_runs_only_when_the_cache_is_restored(self):
        step = self.steps[self.names.index(CLEAN_STEP)]
        self.assertEqual(step["if"], "inputs.cache == 'true'")

    def test_clean_step_uses_the_data_directory_of_the_restore(self):
        step = self.steps[self.names.index(CLEAN_STEP)]
        self.assertEqual(step["env"]["MISE_DATA_DIR"], "${{ steps.mise-dir.outputs.dir }}")
        self.assertIn("scripts/clean-restored-shims.sh", step["run"])

    def test_clean_step_does_not_run_mise(self):
        self.assertEqual(order_errors(self.steps), [])

    def test_removing_a_path_ending_in_mise_is_allowed_between_restore_and_install(self):
        steps = copy.deepcopy(self.steps)
        restore = self.names.index(RESTORE_STEP)
        run = 'rm -f "$dir/shims/mise" "$dir/shims/mise.exe"'
        steps.insert(restore + 1, {"name": "Remove", "shell": "bash", "run": run})
        self.assertEqual(order_errors(steps), [])

    def test_running_mise_after_removing_shims_is_still_reported(self):
        steps = copy.deepcopy(self.steps)
        restore = self.names.index(RESTORE_STEP)
        steps.insert(restore + 1, {"name": "Run", "shell": "bash", "run": 'rm -f "$dir/shims/mise"\nmise ls'})
        self.assertEqual(len(order_errors(steps)), 1)


if __name__ == "__main__":
    unittest.main()
