"""Tests for run_parallel.py: whatever keeps a test from passing must fail the command."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_a_failure_beside_a_skip_is_marked_as_failed(self) -> None:
        code, out = self.run_with(test_a=HEAD + "        with self.subTest(1):\n            self.skipTest('x')\n"
                                                "        with self.subTest(2):\n            self.fail('y')\n")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^FAILED +[\d.]+s  test_a\.T\.test_other$")

    def test_a_class_that_skips_itself_passes(self) -> None:
        code, out = self.run_with(test_a=HEAD + "        pass\n\n    @classmethod\n    def setUpClass(cls):\n"
                                                "        raise unittest.SkipTest('no tool')\n")
        self.assertEqual(code, 0, out)
        self.assertIn("0 failed, 2 skipped", out)

    def test_a_process_that_dies_fails_the_command_and_keeps_the_other_failures(self) -> None:
        text = HEAD + "        os._exit(0)\n\n    def test_early(self):\n        self.fail('reason')\n"
        code, out = self.run_with("--jobs", "1", test_a=text)
        self.assertEqual(code, 1, out)
        self.assertIn("AssertionError: reason", out)
        self.assertIn("a process died while it ran one of these:\n  test_a.T.test_other\n", out)
        self.assertIn("1 failed, 0 skipped, 1 without a result", out)

    def test_tests_that_share_an_id_fail_the_command(self) -> None:
        text = HEAD + "        pass\n\n\ndef load_tests(loader, tests, pattern):\n    return unittest.TestSuite([T('test_fine'), T('test_fine')])\n"
        code, out = self.run_with(test_a=text)
        self.assertEqual(code, 1, out)
        self.assertIn("several tests share one id, so not each of them would run: test_a.T.test_fine\n", out)

    def test_warnings_are_shown_and_fail_when_the_user_makes_them_errors(self) -> None:
        text = HEAD + "        import warnings\n        warnings.warn('old call', DeprecationWarning)\n"
        for chosen, wanted in (("", 0), ("error", 1)):
            with self.subTest(chosen=chosen), mock.patch.dict(os.environ, {"PYTHONWARNINGS": chosen}):
                code, out = self.run_with(test_a=text)
                self.assertEqual(code, wanted, out)
                self.assertIn("DeprecationWarning: old call", out)

    def test_a_file_that_cannot_be_loaded_fails_the_command(self) -> None:
        code, out = self.run_with(test_a=HEAD + "        pass\n", test_b="import no_such_module\n")
        self.assertEqual(code, 1, out)
        self.assertIn("No module named 'no_such_module'", out)

    def test_nothing_to_run_fails_the_command(self) -> None:
        self.assertEqual(self.run_with()[0], 1)
        self.assertEqual(self.run_with("--jobs", "0", test_a=HEAD + "        pass\n")[0], 2)


if __name__ == "__main__":
    unittest.main()
