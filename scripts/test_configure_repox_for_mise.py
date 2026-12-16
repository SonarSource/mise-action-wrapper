#!/usr/bin/env python3
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from check_upstream_contract import ROOT

SCRIPT = ROOT / "scripts" / "configure-repox-for-mise.sh"
ARTIFACTORY_URL = "https://repox.example.com/artifactory"
CENTRAL = f"{ARTIFACTORY_URL}/central/"
MAVEN_DIST = f"{CENTRAL}org/apache/maven/apache-maven/"


def rewrite(rules, url):
    """Apply mise url_replacements semantics: first regex rule that changes the URL wins."""
    for key, replacement in rules.items():
        pattern = key.removeprefix("regex:")
        new = re.sub(pattern, re.sub(r"\$(\d+)", r"\\\1", replacement), url, count=1)
        if new != url:
            return new
    return url


class ConfigureRepoxForMiseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        github_env = home / "github_env"
        # mise shims resolve tools from HOME, which is replaced below, so use the system jq.
        path = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if "mise" not in p)
        env = {
            **os.environ,
            "PATH": path,
            "HOME": str(home),
            "GITHUB_ENV": str(github_env),
            "ARTIFACTORY_URL": ARTIFACTORY_URL,
            "ARTIFACTORY_USERNAME": "user",
            "ARTIFACTORY_ACCESS_TOKEN": "token",
        }
        result = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = dict(line.split("=", 1) for line in github_env.read_text().splitlines())
        self.rules = json.loads(lines["MISE_URL_REPLACEMENTS"])

    def test_maven_distribution_goes_to_repox_central(self):
        cases = {
            "https://archive.apache.org/dist/maven/maven-3/3.9.16/binaries/apache-maven-3.9.16-bin.tar.gz":
                f"{MAVEN_DIST}3.9.16/apache-maven-3.9.16-bin.tar.gz",
            "https://archive.apache.org/dist/maven/maven-3/3.9.16/binaries/apache-maven-3.9.16-bin.tar.gz.sha512":
                f"{MAVEN_DIST}3.9.16/apache-maven-3.9.16-bin.tar.gz.sha512",
            "https://archive.apache.org/dist/maven/maven-3/3.2.5/binaries/apache-maven-3.2.5-bin.tar.gz.sha1":
                f"{MAVEN_DIST}3.2.5/apache-maven-3.2.5-bin.tar.gz.sha1",
            "https://dlcdn.apache.org/maven/maven-4/4.0.0/binaries/apache-maven-4.0.0-bin.zip":
                f"{MAVEN_DIST}4.0.0/apache-maven-4.0.0-bin.zip",
            "https://downloads.apache.org/maven/maven-3/3.9.16/binaries/apache-maven-3.9.16-bin.tar.gz":
                f"{MAVEN_DIST}3.9.16/apache-maven-3.9.16-bin.tar.gz",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(rewrite(self.rules, url), expected)

    def test_maven_central_goes_to_repox_central(self):
        for host in ("repo.maven.apache.org", "repo1.maven.org"):
            with self.subTest(host=host):
                self.assertEqual(
                    rewrite(self.rules, f"https://{host}/maven2/org/foo/bar/1.0/bar-1.0.jar"),
                    f"{CENTRAL}org/foo/bar/1.0/bar-1.0.jar",
                )

    def test_other_apache_downloads_are_untouched(self):
        for url in (
            "https://archive.apache.org/dist/ant/binaries/apache-ant-1.10.15-bin.tar.gz",
            "https://archive.apache.org/dist/maven/maven-3/3.9.16/source/apache-maven-3.9.16-src.tar.gz",
            "https://archive.apache.org.evil.example/dist/maven/maven-3/3.9.16/binaries/apache-maven-3.9.16-bin.tar.gz",
        ):
            with self.subTest(url=url):
                self.assertEqual(rewrite(self.rules, url), url)


if __name__ == "__main__":
    unittest.main()
