"""Unit tests for WindowsRunner without launching external programs."""

import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from workstation.runner import WindowsRunner


class WindowsRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = WindowsRunner(default_timeout=5.0)

    @patch("workstation.runner.subprocess.run")
    def test_runs_process_and_captures_output(self, run_mock) -> None:
        run_mock.return_value = SimpleNamespace(
            stdout="done",
            stderr="",
            returncode=0,
        )

        result = self.runner.run_process(["tool.exe", "argument"], timeout=2.0)

        self.assertTrue(result.succeeded)
        self.assertEqual(result.stdout, "done")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 0)
        self.assertGreaterEqual(result.execution_time, 0.0)
        run_mock.assert_called_once()
        self.assertFalse(run_mock.call_args.kwargs["shell"])
        self.assertEqual(run_mock.call_args.kwargs["timeout"], 2.0)

    @patch("workstation.runner.subprocess.run")
    def test_nonzero_process_exit_is_reported(self, run_mock) -> None:
        run_mock.return_value = SimpleNamespace(
            stdout="partial",
            stderr="failed",
            returncode=7,
        )

        result = self.runner.run_process(["tool.exe"])

        self.assertFalse(result.succeeded)
        self.assertEqual(result.stdout, "partial")
        self.assertEqual(result.stderr, "failed")
        self.assertEqual(result.returncode, 7)

    @patch("workstation.runner.subprocess.run")
    def test_timeout_preserves_partial_output(self, run_mock) -> None:
        run_mock.side_effect = subprocess.TimeoutExpired(
            cmd=["tool.exe"], timeout=1.0, output=b"partial", stderr=b"warning"
        )

        result = self.runner.run_process(["tool.exe"], timeout=1.0)

        self.assertTrue(result.timed_out)
        self.assertFalse(result.succeeded)
        self.assertIsNone(result.returncode)
        self.assertEqual(result.stdout, "partial")
        self.assertEqual(result.stderr, "warning")
        self.assertIn("timeout", result.error.lower())

    @patch("workstation.runner.subprocess.run")
    def test_missing_process_is_reported(self, run_mock) -> None:
        run_mock.side_effect = FileNotFoundError("not installed")

        result = self.runner.run_process(["missing.exe"])

        self.assertFalse(result.succeeded)
        self.assertIn("not installed", result.stderr)
        self.assertIn("Could not start process", result.error)

    @patch.object(WindowsRunner, "run_process")
    def test_powershell_uses_noninteractive_argument_list(self, run_mock) -> None:
        expected = WindowsRunner().run_process(["true"])
        run_mock.return_value = expected
        runner = WindowsRunner(powershell_executable="pwsh.exe")

        result = runner.run_powershell("Write-Output 'ready'")

        self.assertIs(result, expected)
        self.assertEqual(
            run_mock.call_args.args[0],
            [
                "pwsh.exe",
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Write-Output 'ready'",
            ],
        )

    def test_rejects_empty_command_and_invalid_timeout(self) -> None:
        with self.assertRaises(ValueError):
            self.runner.run_process([])
        with self.assertRaises(ValueError):
            self.runner.run_process(["tool.exe"], timeout=0)
        with self.assertRaises(ValueError):
            self.runner.run_powershell(" ")


if __name__ == "__main__":
    unittest.main()
