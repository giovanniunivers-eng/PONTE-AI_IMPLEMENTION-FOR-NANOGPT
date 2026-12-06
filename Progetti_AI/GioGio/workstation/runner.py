"""Bounded, non-interactive process execution for the Windows workstation."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


@dataclass(frozen=True)
class ProcessResult:
    """Result and diagnostics for one process invocation."""

    stdout: str
    stderr: str
    returncode: int | None
    execution_time: float
    timed_out: bool = False
    error: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0 and not self.timed_out and self.error is None


class WindowsRunner:
    """Run explicit process argument lists and PowerShell scripts without a shell."""

    def __init__(
        self,
        default_timeout: float = 30.0,
        powershell_executable: str = "powershell.exe",
    ) -> None:
        if default_timeout <= 0:
            raise ValueError("default_timeout must be greater than zero")
        if not powershell_executable.strip():
            raise ValueError("powershell_executable cannot be empty")
        self.default_timeout = default_timeout
        self.powershell_executable = powershell_executable

    @staticmethod
    def _output_text(value: str | bytes | None) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return value

    def run_process(
        self,
        command: Sequence[str],
        *,
        timeout: float | None = None,
        cwd: str | Path | None = None,
        input_text: str | None = None,
    ) -> ProcessResult:
        """Run a process with argument separation, captured output, and a time limit."""
        if isinstance(command, (str, bytes)) or not command:
            raise ValueError("command must be a non-empty sequence of arguments")
        if any(not isinstance(argument, str) or not argument for argument in command):
            raise ValueError("every command argument must be a non-empty string")

        effective_timeout = self.default_timeout if timeout is None else timeout
        if effective_timeout <= 0:
            raise ValueError("timeout must be greater than zero")

        started = time.perf_counter()
        try:
            completed = subprocess.run(
                list(command),
                cwd=str(cwd) if cwd is not None else None,
                input=input_text,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                check=False,
                shell=False,
            )
            return ProcessResult(
                stdout=self._output_text(completed.stdout),
                stderr=self._output_text(completed.stderr),
                returncode=completed.returncode,
                execution_time=time.perf_counter() - started,
            )
        except subprocess.TimeoutExpired as exc:
            return ProcessResult(
                stdout=self._output_text(exc.stdout),
                stderr=self._output_text(exc.stderr),
                returncode=None,
                execution_time=time.perf_counter() - started,
                timed_out=True,
                error=f"Process exceeded timeout of {effective_timeout} seconds",
            )
        except OSError as exc:
            return ProcessResult(
                stdout="",
                stderr=str(exc),
                returncode=None,
                execution_time=time.perf_counter() - started,
                error=f"Could not start process: {exc}",
            )

    def run_powershell(
        self,
        script: str,
        *,
        timeout: float | None = None,
        cwd: str | Path | None = None,
    ) -> ProcessResult:
        """Run one explicitly supplied script in a non-interactive PowerShell process."""
        if not isinstance(script, str) or not script.strip():
            raise ValueError("script must be a non-empty string")
        return self.run_process(
            [
                self.powershell_executable,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            timeout=timeout,
            cwd=cwd,
        )
