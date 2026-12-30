"""What counts as a logo file: judged by its content, never by what a server calls it."""

from __future__ import annotations

import struct

MAX_IMAGE = 256 * 1024
_SMALLEST = 16  # pixels: anything less is a tracking dot, not an icon


def image_type(data: bytes) -> str | None:
    """The type of a small PNG, JPEG, WebP or ICO, or None. SVG can hold scripts: it is refused."""
    if len(data) > MAX_IMAGE:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) > 24:
        width, height = struct.unpack(">II", data[16:24])
        return "image/png" if min(width, height) >= _SMALLEST else None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"\0\0\1\0") and len(data) > 22 and data[4:6] != b"\0\0":
        width = data[6] or 256  # 0 stands for 256
        return "image/x-icon" if width >= _SMALLEST else None
    return None
