"""Windows' own encryption for the signed-in account (DPAPI), through ctypes."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Any

_NO_WINDOWS = 0x1  # CRYPTPROTECT_UI_FORBIDDEN: fail rather than ask the user anything


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _call(function_name: str, raw: bytes) -> bytes:
    function: Any = getattr(ctypes.WinDLL("crypt32"), function_name)
    function.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_Blob),
    ]
    function.restype = wintypes.BOOL
    free: Any = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes, free.restype = [ctypes.c_void_p], ctypes.c_void_p

    buffer = ctypes.create_string_buffer(raw, len(raw))
    given = _Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    answer = _Blob()
    if not function(ctypes.byref(given), None, None, None, None, _NO_WINDOWS, ctypes.byref(answer)):
        raise OSError(f"{function_name} failed")
    try:
        return ctypes.string_at(answer.data, answer.size)
    finally:
        free(answer.data)


def protect(raw: bytes) -> bytes:
    return _call("CryptProtectData", raw)


def unprotect(raw: bytes) -> bytes:
    return _call("CryptUnprotectData", raw)
