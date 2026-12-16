#!/usr/bin/env python3
import os
import subprocess
import unittest

from check_upstream_contract import ROOT

SCRIPT = ROOT / "scripts" / "repox-token-mount.sh"


def mount(repox_url):
    env = {**os.environ, "REPOX_URL": repox_url}
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)


class RepoxTokenMountTest(unittest.TestCase):
    def test_known_hosts_map_to_their_vault_mount(self):
        cases = {
            "https://repox.jfrog.io": "artifactory",
            "https://repox.jfrog.io/": "artifactory",
            "https://REPOX.JFrog.io/artifactory": "artifactory",
            "https://repox.sonar.build": "artifactory-edge-prod",
            "https://repox.sonar.build:443/artifactory": "artifactory-edge-prod",
            "https://repox.dev.sonar.build": "artifactory-edge-dev",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                result = mount(url)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f"mount={expected}\n")

    def test_unknown_and_look_alike_hosts_are_refused(self):
        for url in (
            "https://repox.jfrog.io.evil.example",
            "https://evil.example/repox.jfrog.io",
            "https://repox-internal.sonar.build",
            "https://sonar.build",
            "https://repox.sonar.build.evil.example",
        ):
            with self.subTest(url=url):
                result = mount(url)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("is not a known Repox host", result.stderr)

    def test_credentials_in_the_url_are_refused(self):
        for url in (
            "https://repox.sonar.build:x@evil.example",
            "https://repox.jfrog.io@evil.example/artifactory",
            "https://user:password@repox.sonar.build",
            "https://user@repox.jfrog.io",
        ):
            with self.subTest(url=url):
                result = mount(url)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("must not contain credentials", result.stderr)

    def test_bash_3_2_compatible(self):
        if not os.access("/bin/bash", os.X_OK):
            self.skipTest("/bin/bash not available")
        env = {**os.environ, "REPOX_URL": "https://Repox.Sonar.Build"}
        result = subprocess.run(["/bin/bash", str(SCRIPT)], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "mount=artifactory-edge-prod\n")


if __name__ == "__main__":
    unittest.main()
