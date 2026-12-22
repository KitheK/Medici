"""Run one program with a time limit and a disk limit, then kill everything it started."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

Outcome = Literal["ok", "failed", "timeout", "too_much_output", "not_started"]

_POLL_S = 0.05


def run_limited(
    command: Sequence[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    timeout_s: float,
    max_bytes: int,
) -> Outcome:
    """Run *command* in *cwd*, discarding what it prints.

    Whatever the outcome, no process of its tree is left running: on Windows the tree lives in a
    job object, elsewhere in its own process group. (On POSIX a program that starts a new session
    for itself would escape the group.)
    """
    deadline = time.monotonic() + timeout_s
    try:
        tree = _WindowsTree() if sys.platform == "win32" else _PosixTree()
    except OSError:
        return "not_started"
    try:
        try:
            process = tree.start(command, cwd=cwd, env=env)
        except OSError:
            return "not_started"
        while (code := process.poll()) is None:
            if time.monotonic() >= deadline:
                return "timeout"
            if _folder_size(cwd) > max_bytes:
                return "too_much_output"
            time.sleep(_POLL_S)
        return "ok" if code == 0 else "failed"
    finally:
        tree.kill()


def _folder_size(folder: Path) -> int:
    total = 0
    for name in os.listdir(folder):
        try:
            # Not DirEntry.stat(): on Windows that is stale while a file is open for writing.
            total += os.stat(folder / name).st_size
        except OSError:
            continue  # removed or locked between listing and looking
    return total


class _PosixTree:
    _process: subprocess.Popen[bytes] | None = None

    def start(
        self, command: Sequence[str], *, cwd: Path, env: Mapping[str, str]
    ) -> subprocess.Popen[bytes]:
        self._process = subprocess.Popen(
            command,
            cwd=cwd,
            env=dict(env),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return self._process

    def kill(self) -> None:
        if self._process is None:
            return
        try:
            os.killpg(self._process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass  # the group is already empty
        self._process.wait()


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _CREATE_SUSPENDED = 0x00000004
    _KILL_ON_JOB_CLOSE = 0x00002000
    _EXTENDED_LIMIT_INFORMATION = 9

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", ctypes.c_ulonglong * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _ntdll = ctypes.WinDLL("ntdll")
    _ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
    _ntdll.NtResumeProcess.restype = ctypes.c_long

    class _WindowsTree:
        def __init__(self) -> None:
            self._process: subprocess.Popen[bytes] | None = None
            self._job = _kernel32.CreateJobObjectW(None, None)
            if not self._job:
                raise ctypes.WinError(ctypes.get_last_error())
            limits = _ExtendedLimits()
            # Also covers Medici itself being killed: Windows then closes the job for us.
            limits.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
            if not _kernel32.SetInformationJobObject(
                self._job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
            ):
                error = ctypes.get_last_error()
                _kernel32.CloseHandle(self._job)
                raise ctypes.WinError(error)

        def start(
            self, command: Sequence[str], *, cwd: Path, env: Mapping[str, str]
        ) -> subprocess.Popen[bytes]:
            # Suspended until it is in the job, so it cannot start a child outside it.
            self._process = subprocess.Popen(
                command,
                cwd=cwd,
                env=dict(env),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW,
            )
            handle = int(self._process._handle)  # type: ignore[attr-defined]
            if not _kernel32.AssignProcessToJobObject(self._job, handle):
                raise ctypes.WinError(ctypes.get_last_error())
            if _ntdll.NtResumeProcess(handle) != 0:
                raise OSError("could not resume the process")
            return self._process

        def kill(self) -> None:
            _kernel32.TerminateJobObject(self._job, 1)
            _kernel32.CloseHandle(self._job)
            if self._process is not None:
                self._process.kill()  # in case it never joined the job; harmless if it has ended
                self._process.wait()
