#!/usr/bin/env python3
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from check_upstream_contract import ROOT, load_yaml

SCRIPT = ROOT / "scripts" / "mise-cache-key.sh"
CACHE_STEPS = ("Compute mise cache key", "Restore mise tools cache")


class MiseCacheKeyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()

    def write(self, path, text="[tools]\n"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def fake_ldd(self, output):
        ldd = self.bin / "ldd"
        ldd.write_text(f"#!/bin/sh\necho '{output}' >&2\nexit 1\n")
        ldd.chmod(0o755)

    def key(self, cwd=None, **env):
        base = {k: v for k, v in os.environ.items() if k not in ("MISE_ENV", "ImageOS")}
        base.update(PATH=f"{self.bin}{os.pathsep}{base['PATH']}", GITHUB_WORKSPACE=str(self.workspace),
                    RUNNER_OS="Linux", RUNNER_ARCH="X64")
        base.update(env)
        out = subprocess.run([str(SCRIPT)], cwd=cwd or self.workspace, env=base,
                             capture_output=True, text=True, check=True).stdout
        return dict(line.split("=", 1) for line in out.splitlines())

    def digest_changes(self, change, cwd=None):
        before = self.key(cwd)["digest"]
        change()
        return before != self.key(cwd)["digest"]

    def test_platform_has_os_arch_and_image(self):
        self.assertEqual(self.key(RUNNER_ARCH="ARM64", ImageOS="ubuntu24")["platform"], "Linux-ARM64-ubuntu24")

    def test_platform_defaults_image_to_self_hosted(self):
        self.assertEqual(self.key()["platform"], "Linux-X64-self-hosted")

    def test_platform_marks_musl(self):
        self.fake_ldd("musl libc (x86_64)")
        self.assertEqual(self.key()["platform"], "Linux-X64-musl-self-hosted")

    def test_platform_ignores_glibc(self):
        self.fake_ldd("ldd (GNU libc) 2.39")
        self.assertEqual(self.key()["platform"], "Linux-X64-self-hosted")

    def test_platform_skips_libc_outside_linux(self):
        self.fake_ldd("musl libc (x86_64)")
        self.assertEqual(self.key(RUNNER_OS="macOS", RUNNER_ARCH="ARM64")["platform"], "macOS-ARM64-self-hosted")

    def test_digest_is_stable(self):
        self.write(self.workspace / "mise.toml")
        first, second = self.key()["digest"], self.key()["digest"]
        self.assertEqual(first, second)

    def test_digest_covers_root_config(self):
        self.write(self.workspace / "mise.toml")
        self.assertTrue(self.digest_changes(lambda: self.write(self.workspace / "mise.toml", "[tools]\njq = '1'\n")))

    def test_digest_covers_conf_d_fragments(self):
        self.assertTrue(self.digest_changes(lambda: self.write(self.workspace / ".mise/conf.d/java.toml")))

    def test_digest_covers_env_configs_and_locks(self):
        for name in ("mise.ci.toml", "mise.lock", ".config/mise/config.toml", ".tool-versions"):
            with self.subTest(name=name):
                self.assertTrue(self.digest_changes(lambda: self.write(self.workspace / name, name)))

    def test_digest_covers_parent_config_up_to_workspace(self):
        sub = self.workspace / "projects" / "app"
        sub.mkdir(parents=True)
        self.assertTrue(self.digest_changes(lambda: self.write(self.workspace / "mise.toml"), cwd=sub))

    def test_digest_ignores_config_above_workspace(self):
        self.assertFalse(self.digest_changes(lambda: self.write(self.root / "mise.toml")))

    def test_digest_covers_cwd_outside_workspace(self):
        outside = self.root / "action"
        outside.mkdir()
        self.assertTrue(self.digest_changes(lambda: self.write(outside / "mise.toml"), cwd=outside))

    def test_digest_ignores_unrelated_files(self):
        self.assertFalse(self.digest_changes(lambda: self.write(self.workspace / "README.md")))

    def test_digest_covers_mise_env_from_job_environment(self):
        self.assertNotEqual(self.key()["digest"], self.key(MISE_ENV="ci")["digest"])

    def test_mise_env_input_overrides_job_environment(self):
        self.assertEqual(self.key(MISE_ENV="ci")["digest"], self.key(MISE_ENV="dev", MISE_ENV_INPUT="ci")["digest"])

    def test_digest_covers_inputs(self):
        self.assertNotEqual(self.key()["digest"], self.key(INSTALL_INPUTS="yq")["digest"])
        self.assertNotEqual(self.key()["digest"], self.key(MONOREPO_INPUT="false")["digest"])


class ActionCacheStepsTest(unittest.TestCase):
    def setUp(self):
        self.steps = {s.get("name"): s for s in load_yaml((ROOT / "action.yaml").read_text())["runs"]["steps"]}

    def test_cache_steps_are_skipped_when_cache_is_false(self):
        for name in CACHE_STEPS:
            with self.subTest(step=name):
                self.assertEqual(self.steps[name].get("if"), "inputs.cache == 'true'")

    def test_cache_key_starts_with_platform_and_mise_version(self):
        restore = self.steps["Restore mise tools cache"]["with"]
        prefix = ("${{ inputs.cache_key_prefix }}-v3-${{ steps.mise-config.outputs.platform }}-"
                  "${{ inputs.version }}-")
        self.assertEqual(restore["key"], prefix + "${{ steps.mise-config.outputs.digest }}")
        self.assertEqual(restore["restore-keys"].strip(), prefix)


if __name__ == "__main__":
    unittest.main()
