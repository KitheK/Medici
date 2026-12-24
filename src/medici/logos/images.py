"""What counts as a logo file: judged by its content, never by what a server calls it."""

from __future__ import annotations

MAX_IMAGE = 256 * 1024  # Logo.dev's 128-pixel JPEGs are far smaller


def image_type(data: bytes) -> str | None:
    """The type of a small PNG, JPEG or WebP, or None. SVG can hold scripts, so it is refused."""
    if len(data) > MAX_IMAGE:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None
