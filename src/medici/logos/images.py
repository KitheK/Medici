"""What counts as a logo file: judged by its content, never by what a server calls it."""

from __future__ import annotations

import re
import struct
from xml.etree import ElementTree

MAX_IMAGE = 256 * 1024
_SMALLEST = 16  # pixels: anything less is a tracking dot, not an icon

_SVG = "{http://www.w3.org/2000/svg}"
_XHTML = "{http://www.w3.org/1999/xhtml}"
_PARTS = frozenset(
    "svg g path rect circle ellipse line polyline polygon defs use symbol title desc metadata style"
    " linearGradient radialGradient stop clipPath mask text tspan filter feBlend"
    " feColorMatrix feComposite feDropShadow feFlood feGaussianBlur feMerge feMergeNode"
    " feOffset".split()
)
# Groups that each draw the next one twice double with every step: ten are no trouble.
_MOST_COPIES = 10
# In a style or a colour: anything from outside, and a backslash, which can spell the others.
_OUTSIDE = re.compile(r"\\|@import|image-set|url\((?!\s*[\"']?#)", re.IGNORECASE)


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
    if b"<svg" not in data or b"<!DOCTYPE" in data.upper() or b"<?xml-stylesheet" in data.lower():
        return False  # without a document type there are no entities, so the text cannot grow
    try:
        root = ElementTree.fromstring(data.decode("utf-8-sig"))
    except (ElementTree.ParseError, ValueError, RecursionError):
        return False
    parts = list(root.iter())
    copies = sum(part.tag == f"{_SVG}use" for part in parts)
    return root.tag == f"{_SVG}svg" and copies <= _MOST_COPIES and all(map(_only_draws, parts))


def _only_draws(part: ElementTree.Element) -> bool:
    if part.tag.startswith(_XHTML) or (
        part.tag.startswith(_SVG) and part.tag.removeprefix(_SVG) not in _PARTS
    ):
        return False  # notes of an editor, in a namespace of their own, are never drawn
    for name, value in part.items():
        name = name.rpartition("}")[2].lower()
        if name.startswith("on") or (name == "href" and not value.strip().startswith("#")):
            return False
        if _OUTSIDE.search(value):
            return False
    return not (part.tag == f"{_SVG}style" and _OUTSIDE.search("".join(part.itertext())))
