"""Windows Job Object cleanup; this is process supervision, NOT a sandbox.

The bootstrap cannot launch the requested command until it has been assigned
to the job. Failure to create or assign the job aborts before that command.
See Microsoft Learn: Job Objects; AssignProcessToJobObject;
JOBOBJECT_EXTENDED_LIMIT_INFORMATION; JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys


class BasicLimits(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                ("SchedulingClass", ctypes.c_uint32)]


class IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in
                ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                 "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", BasicLimits), ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class WindowsJob:
    def __init__(self):
        if os.name != "nt":
            raise RuntimeError("Windows Job Objects richiedono Windows.")
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        handle, boolean, dword = ctypes.c_void_p, ctypes.c_int32, ctypes.c_uint32
        api.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        api.CreateJobObjectW.restype = handle
        api.SetInformationJobObject.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, dword]
        api.SetInformationJobObject.restype = boolean
        api.OpenProcess.argtypes = [dword, boolean, dword]
        api.OpenProcess.restype = handle
        api.AssignProcessToJobObject.argtypes = [handle, handle]
        api.AssignProcessToJobObject.restype = boolean
        api.CloseHandle.argtypes = [handle]
        api.CloseHandle.restype = boolean
        self.api = api
        self.handle = api.CreateJobObjectW(None, None)  # unnamed, non-inheritable
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = 0x00002000  # KILL_ON_JOB_CLOSE
        if not api.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def assign(self, pid: int) -> None:
        # AssignProcessToJobObject requires SET_QUOTA | TERMINATE.
        process = self.api.OpenProcess(0x0100 | 0x0001, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not self.api.AssignProcessToJobObject(self.handle, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            self.api.CloseHandle(process)

    def close(self) -> None:
        if self.handle:
            if not self.api.CloseHandle(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
            self.handle = None


BOOTSTRAP = """import json, subprocess, sys
line = sys.stdin.buffer.readline(131072)
if not line or not line.endswith(b'\\n'):
    raise SystemExit(125)
command = json.loads(line)
if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
    raise SystemExit(125)
raise SystemExit(subprocess.call(command, stdin=subprocess.DEVNULL, close_fds=True))
"""


def launch_in_job(command: list[str], *, cwd, env) -> tuple[subprocess.Popen, WindowsJob]:
    job = WindowsJob()
    process = None
    try:
        # -S disables site initialization in the trusted waiting bootstrap.
        process = subprocess.Popen([sys.executable, "-I", "-S", "-u", "-X", "utf8", "-c", BOOTSTRAP],
                                   cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, close_fds=True,
                                   creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        job.assign(process.pid)
        # Only after successful assignment is the generated script reachable.
        process.stdin.write(json.dumps(command).encode("utf-8") + b"\n")
        process.stdin.close()
        return process, job
    except Exception:
        try:
            job.close()
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=2)
                for stream in (process.stdin, process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()
        raise
