"""Runs alone, as its own process: a PDF comes in, its text goes out (E5-9). See `read_pdf.py`.

It gets the limits as arguments, and may import only the standard library and pypdf.
"""

from __future__ import annotations

import io
import json
import re
import sys

# Fonts without real accented letters print the accent and then the letter.
_ACCENTS = {"\u00b4": "\u0301", "\u00a8": "\u0308", "\u02c7": "\u030c", "\u02c6": "\u0302"}
_LOOSE_ACCENT = re.compile(f"([{''.join(_ACCENTS)}])([A-Za-z])")


def main(folder: str, memory: str, pages: str, enough: str, seconds: str) -> None:
    limit(int(memory), int(seconds))
    data = sys.stdin.buffer.read()
    try:
        sys.path.append(folder)
        state, text, more = read(data, int(pages), int(enough))
    except MemoryError:
        state, text, more = "too_much", "", False
    except Exception as error:  # a broken file fails in many ways, and all mean the same here
        too_much = type(error).__name__ == "LimitReachedError"
        state, text, more = "too_much" if too_much else "damaged", "", False
    json.dump({"state": state, "text": text, "more": more}, sys.stdout)


def read(data: bytes, pages: int, enough: int) -> tuple[str, str, bool]:
    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    reader = PdfReader(io.BytesIO(data), strict=False)
    try:
        # Many files are only locked against changes, and open with an empty password.
        if reader.is_encrypted and not reader.decrypt(""):
            return "locked", "", False
    except DependencyError:  # opening it needs a library that Medici does not use
        return "locked", "", False
    found: list[str] = []
    size = 0
    for n, page in enumerate(reader.pages):
        if n >= pages or size > enough:
            return "ok", joined(found, enough), True
        # In the order of the file, not by place on the page: that would mix two columns.
        found.append(page.extract_text())
        size += len(found[-1])
    return "ok", joined(found, enough), size > enough


def joined(found: list[str], enough: int) -> str:
    text = "\n".join(found)[:enough]
    return _LOOSE_ACCENT.sub(lambda m: m[2] + _ACCENTS[m[1]], text)


# --- limits -------------------------------------------------------------------------------------


def limit(memory: int, seconds: int) -> None:
    """Whatever this system offers. The time limit outside holds in any case."""
    if sys.platform == "win32":
        try:
            _limit_windows(memory)
        except (OSError, AttributeError):
            pass
        return
    import resource

    limits = {
        "RLIMIT_AS": memory,  # macOS may ignore or refuse this one
        "RLIMIT_CPU": seconds,
        "RLIMIT_FSIZE": 0,  # it can write no file
        "RLIMIT_CORE": 0,  # and leaves none if it crashes
    }
    for name, most in limits.items():
        try:
            resource.setrlimit(getattr(resource, name), (most, most))
        except (ValueError, OSError, AttributeError):
            pass


def _limit_windows(memory: int) -> None:
    """Put this process in a job that may use so much memory and start no other process."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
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

    class Extended(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", Basic),
            ("IoInfo", ctypes.c_ulonglong * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    active_process, process_memory, extended_information = 0x0008, 0x0100, 9
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    limits = Extended()
    limits.BasicLimitInformation.LimitFlags = active_process | process_memory
    limits.BasicLimitInformation.ActiveProcessLimit = 1
    limits.ProcessMemoryLimit = memory
    job = kernel32.CreateJobObjectW(None, None)
    if job and kernel32.SetInformationJobObject(
        job, extended_information, ctypes.byref(limits), ctypes.sizeof(limits)
    ):
        kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())


if __name__ == "__main__":
    main(*sys.argv[1:])
