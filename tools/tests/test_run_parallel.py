"""Tests for run_parallel.py: whatever keeps a test from passing must fail the command."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parent / "run_parallel.py"
HEAD = "import os, unittest\n\nclass T(unittest.TestCase):\n    def test_fine(self):\n        pass\n\n    def test_other(self):\n"


class RunParallelTest(unittest.TestCase):
    def run_with(self, *args: str, **files: str) -> tuple[int, str]:
        """Run a copy of the runner on a folder of its own that holds the given test files."""
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(RUNNER, folder)
            for name, text in files.items():
                (Path(folder) / f"{name}.py").write_text(text, encoding="utf-8")
            result = subprocess.run([sys.executable, str(Path(folder) / RUNNER.name), *args], cwd=folder, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace")
        return result.returncode, result.stdout + result.stderr

    def test_passed_and_skipped_tests_are_counted(self) -> None:
        code, out = self.run_with("--jobs", "2", test_a=HEAD + "        self.skipTest('no tool')\n")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^ok +[\d.]+s  test_a\.T\.test_fine$")
        self.assertRegex(out, r"(?m)^skipped +[\d.]+s  test_a\.T\.test_other$")
        self.assertRegex(out, r"2 tests in [\d.]+s with 2 job\(s\): 0 failed, 1 skipped")

    def test_a_failure_is_shown_and_fails_the_command(self) -> None:
        for body, shown in (("        self.assertEqual(1, 2)\n", "AssertionError: 1 != 2"),
                            ("        with self.subTest(case='x'):\n            raise ValueError('broken')\n", "ValueError: broken")):
            with self.subTest(shown=shown):
                code, out = self.run_with("--jobs", "2", test_a=HEAD + body)
                self.assertEqual(code, 1, out)
                self.assertRegex(out, r"(?m)^FAILED +[\d.]+s  test_a\.T\.test_other$")
                self.assertIn(shown, out)
                self.assertIn("1 failed, 0 skipped", out)

    def test_a_process_that_dies_fails_the_command(self) -> None:
        code, out = self.run_with("--jobs", "2", test_a=HEAD + "        os._exit(0)\n")
        self.assertNotEqual(code, 0, out)

    def test_a_file_that_cannot_be_loaded_fails_the_command(self) -> None:
        code, out = self.run_with(test_a=HEAD + "        pass\n", test_b="import no_such_module\n")
        self.assertEqual(code, 1, out)
        self.assertIn("No module named 'no_such_module'", out)

    def test_nothing_to_run_fails_the_command(self) -> None:
        self.assertEqual(self.run_with()[0], 1)
        self.assertEqual(self.run_with("--jobs", "0", test_a=HEAD + "        pass\n")[0], 2)


if __name__ == "__main__":
    unittest.main()
