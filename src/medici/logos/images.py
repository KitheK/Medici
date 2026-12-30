"""What counts as a logo file: judged by its content, never by what a server calls it."""

from __future__ import annotations

import re
import struct

MAX_IMAGE = 256 * 1024
_SMALLEST = 16  # pixels: anything less is a tracking dot, not an icon

_DRAWING = re.compile(r"\s*(?:<\?xml[^>]*\?>\s*)?(?:<!--.*?-->\s*)*<svg[\s>]", re.DOTALL)
_DOES_MORE = re.compile(
    r"<!DOCTYPE|<!ENTITY|<\?xml-stylesheet"
    r"|<\s*(?:\w+:)?(?:script|foreignObject|iframe|embed|object|audio|video|animate|set|handler)\b"
    r"|[\s\"'/]on\w+\s*="
    r"|href\s*=\s*[\"']?\s*(?!#|[\"'\s])"  # only parts of itself
    r"|@import|url\(\s*[\"']?\s*(?!#|[\"'\s])|javascript:|&#",
    re.IGNORECASE,
)


def image_type(data: bytes) -> str | None:
    """The type of a small PNG, JPEG, WebP, ICO or plain SVG, or None."""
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
    return "image/svg+xml" if _plain_drawing(data) else None


def _plain_drawing(data: bytes) -> bool:
    """An SVG that only draws. One that could run, load, or grow is refused, not repaired: what a
    repair misses would stay. It is also served so that nothing in it can run (``api/app.py``)."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return (
        bool(_DRAWING.match(text))
        and "http://www.w3.org/2000/svg" in text
        and not _DOES_MORE.search(text)
    )
