#!/usr/bin/env python3
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from check_upstream_contract import ROOT
from test_action_restore_order import steps_of

SCRIPT = ROOT / "scripts" / "refresh-restored-tools.sh"

# Stands in for mise: `outdated` prints $OUTDATED (or fails when $OUTDATED_RC is set),
# `install` records its arguments and fails for the versions listed in $FAIL_INSTALL.
FAKE_MISE = """#!/usr/bin/env bash
case "$1" in
  outdated)
    [[ -n "${OUTDATED_RC:-}" ]] && { echo "boom" >&2; exit "$OUTDATED_RC"; }
    printf '%s' "${OUTDATED:-}"
    ;;
  install)
    shift
    echo "$*" >> "$INSTALLS"
    [[ " ${FAIL_INSTALL:-} " == *" $1 "* ]] && exit 1
    exit 0
    ;;
esac
"""


class RefreshRestoredToolsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        mise = bin_dir / "mise"
        mise.write_text(FAKE_MISE)
        mise.chmod(0o755)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "mise.toml").write_text('[tools]\nnode = "26"\n')
        self.installs = self.root / "installs.txt"
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "INSTALLS": str(self.installs),
            "HOME": str(self.root),
        }

    def refresh(self, outdated="", **extra_env):
        env = {**self.env, "OUTDATED": outdated, **extra_env}
        return subprocess.run([str(SCRIPT)], cwd=self.project, env=env, capture_output=True, text=True)

    def installed(self):
        return self.installs.read_text().splitlines() if self.installs.exists() else []

    def test_installs_the_newest_release_in_range_for_a_restored_tool(self):
        result = self.refresh(f"node  26  26.13.1  26.15.1  {self.project}/mise.toml\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), ["node@26.15.1"])
        self.assertIn("Restored node@26.13.1 for request 26; installing node@26.15.1", result.stdout)

    def test_does_nothing_when_tools_are_up_to_date(self):
        result = self.refresh("")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), [])

    def test_ignores_lines_that_are_not_table_rows(self):
        result = self.refresh("mise All tools are up to date\nnode 26 26.13.1 26.15.1 /no/such/mise.toml\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), [])

    def test_leaves_missing_tools_to_mise_install(self):
        result = self.refresh(f"pipx:black  24  [MISSING]  24.10.0  {self.project}/mise.toml\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), [])

    def test_keeps_tools_pinned_by_a_lock_file(self):
        (self.project / "mise.lock").write_text("")
        result = self.refresh(f"node  26  26.13.1  26.15.1  {self.project}/mise.toml\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), [])
        self.assertIn("it is locked in", result.stdout)

    def test_finds_the_lock_file_of_a_home_relative_env_config(self):
        (self.root / ".mise.ci.toml").write_text("")
        (self.root / ".mise.ci.lock").write_text("")
        result = self.refresh("node  26  26.13.1  26.15.1  ~/.mise.ci.toml\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), [])

    def test_keeps_a_source_path_with_spaces_intact(self):
        spaced = self.root / "my project"
        spaced.mkdir()
        (spaced / "mise.toml").write_text("")
        (spaced / "mise.lock").write_text("")
        result = self.refresh(f"node  26  26.13.1  26.15.1  {spaced}/mise.toml\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), [])

    def test_refreshes_only_the_tools_named_in_install_args(self):
        outdated = (
            f"node    26    26.13.1  26.15.1  {self.project}/mise.toml\n"
            f"python  3.13  3.13.1   3.13.9   {self.project}/mise.toml\n"
        )
        result = self.refresh(outdated, INSTALL_ARGS="--verbose python@3.13")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), ["python@3.13.9"])

    def test_refreshes_every_outdated_tool_without_install_args(self):
        outdated = (
            f"node    26    26.13.1  26.15.1  {self.project}/mise.toml\n"
            f"python  3.13  3.13.1   3.13.9   {self.project}/mise.toml\n"
        )
        result = self.refresh(outdated)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.installed(), ["node@26.15.1", "python@3.13.9"])

    def test_warns_and_succeeds_when_mise_outdated_fails(self):
        result = self.refresh(OUTDATED_RC="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("::warning title=mise-action-wrapper::Could not check restored tools", result.stdout)
        self.assertEqual(self.installed(), [])

    def test_warns_and_continues_when_an_install_fails(self):
        outdated = (
            f"node    26    26.13.1  26.15.1  {self.project}/mise.toml\n"
            f"python  3.13  3.13.1   3.13.9   {self.project}/mise.toml\n"
        )
        result = self.refresh(outdated, FAIL_INSTALL="node@26.15.1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Could not install node@26.15.1, keeping the restored node@26.13.1", result.stdout)
        self.assertEqual(self.installed(), ["node@26.15.1", "python@3.13.9"])


class ActionWiringTest(unittest.TestCase):
    def setUp(self):
        self.steps = {s.get("id") or s.get("name"): s for s in steps_of((ROOT / "action.yaml").read_text())}
        self.order = list(self.steps)

    def test_refresh_runs_after_the_setup_and_before_the_install(self):
        self.assertLess(self.order.index("Remove mise from restored shims"), self.order.index("mise-setup"))
        self.assertLess(self.order.index("mise-setup"), self.order.index("Refresh restored tools"))
        self.assertLess(self.order.index("Refresh restored tools"), self.order.index("mise"))

    def test_setup_only_installs_the_mise_binary(self):
        setup = self.steps["mise-setup"]["with"]
        for name in ("cache", "install", "env", "export_path", "add_shims_to_path", "persist_github_token"):
            self.assertEqual(str(setup[name]).lower(), "false", name)

    def test_refresh_never_fails_the_job_through_the_setup(self):
        setup = self.steps["mise-setup"]
        self.assertIs(setup["continue-on-error"], True)
        self.assertIn("cache-matched-key", setup["if"])
        self.assertEqual(self.steps["Refresh restored tools"]["if"], "steps.mise-setup.outcome == 'success'")

    def test_refresh_sees_the_same_mise_env_as_the_install(self):
        env = self.steps["Refresh restored tools"]["env"]
        self.assertEqual(env["MISE_ENV"], "${{ inputs.mise_env || env.MISE_ENV }}")


if __name__ == "__main__":
    unittest.main()
