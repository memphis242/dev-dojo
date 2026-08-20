from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = {
    "linux-sysadmin": ("exercises/first-lab.sh", ["sh", "exercises/first-lab.sh"]),
    "networking": ("exercises/first-lab.py", [sys.executable, "exercises/first-lab.py"]),
    "containerization": ("exercises/first-lab.py", [sys.executable, "exercises/first-lab.py"]),
    "databases": ("exercises/first-lab.py", [sys.executable, "exercises/first-lab.py"]),
    "continuous-deployment": ("exercises/first-lab.py", [sys.executable, "exercises/first-lab.py"]),
    "infra-as-code": ("exercises/first_lab.py", [sys.executable, "exercises/first_lab.py"]),
    "distributed-infra": ("exercises/first_lab.py", [sys.executable, "exercises/first_lab.py"]),
    "ml-ops": ("exercises/first_lab.py", [sys.executable, "exercises/first_lab.py"]),
    "security-engineering": ("exercises/first_lab.py", [sys.executable, "exercises/first_lab.py"]),
    "deployment-operations": ("exercises/first_lab.py", [sys.executable, "exercises/first_lab.py"]),
}


class FirstLessonFixtureTests(unittest.TestCase):
    def run_fixture(self, dojo: str, command: list[str], mode: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*command, mode],
            cwd=ROOT / dojo,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_every_dojo_has_runnable_normal_failure_and_self_test_paths(self):
        for dojo, (relative_path, command) in FIXTURES.items():
            with self.subTest(dojo=dojo):
                fixture = ROOT / dojo / relative_path
                self.assertTrue(fixture.is_file(), fixture)
                normal = self.run_fixture(dojo, command, "normal")
                self.assertEqual(0, normal.returncode, normal.stdout + normal.stderr)
                failure = self.run_fixture(dojo, command, "failure")
                self.assertEqual(1, failure.returncode, failure.stdout + failure.stderr)
                self.assertTrue((failure.stdout + failure.stderr).strip())
                self_test = self.run_fixture(dojo, command, "self-test")
                self.assertEqual(0, self_test.returncode, self_test.stdout + self_test.stderr)

                curriculum = json.loads((ROOT / dojo / "data/curriculum.json").read_text())
                first = curriculum["phases"][0]["lessons"][0]
                self.assertTrue(first["exercises"])
                self.assertIn(relative_path, " ".join(first["required_checks"]))

    def test_fixture_metadata_is_valid_and_nonempty_when_present(self):
        for dojo in FIXTURES:
            metadata = ROOT / dojo / "exercises/first_lab.json"
            if not metadata.exists():
                continue
            with self.subTest(dojo=dojo):
                value = json.loads(metadata.read_text())
                self.assertIsInstance(value, dict)
                self.assertTrue(value)


if __name__ == "__main__":
    unittest.main()
