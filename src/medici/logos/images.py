"""What counts as a logo file: judged by its content, never by what a server calls it."""

from __future__ import annotations

import re
import struct
from xml.etree import ElementTree

MAX_IMAGE = 256 * 1024
DRAWING = "image/svg+xml"
_SMALLEST = 16  # pixels: anything less is a tracking dot, not an icon
_MOST_PICTURES = 32  # in one ICO
_PNG = b"\x89PNG\r\n\x1a\n"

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
    for start, kind, measure in _KINDS:
        if start.match(data):
            size = measure(data)
            return kind if size and min(size) >= _SMALLEST else None
    return DRAWING if _plain_drawing(data) else None


def image_size(data: bytes) -> tuple[int, int] | None:
    """Width and height, read from the image itself: the largest picture of an ICO, and for an SVG
    the sides it is drawn to. None when they cannot be told."""
    for start, _kind, measure in _KINDS:
        if start.match(data):
            return measure(data)
    return _drawing_size(data)


def sharpness(data: bytes) -> int | None:
    """The pixels along the longer side, or None for an SVG, which is sharp at any size."""
    size = None if image_type(data) == DRAWING else image_size(data)
    return max(size) if size else None


def about_square(data: bytes) -> bool:
    """A logo that is much wider than high is mostly a name, and unreadable in a small badge."""
    size = image_size(data)
    return size is not None and min(size) > 0 and 0.8 <= size[0] / size[1] <= 1.25


def _png(data: bytes) -> tuple[int, int] | None:
    return struct.unpack(">II", data[16:24]) if len(data) > 24 else None


def _jpeg(data: bytes) -> tuple[int, int] | None:
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        if data[at + 1] == 0xFF:  # a marker may be filled up
            at += 1
            continue
        kind, length = data[at + 1], int.from_bytes(data[at + 2 : at + 4])
        if 0xC0 <= kind <= 0xCF and kind not in {0xC4, 0xC8, 0xCC}:  # the frame, of any kind
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return width, height
        if length < 2:
            return None
        at += 2 + length
    return None


def _webp(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30:
        return None
    if data[12:16] == b"VP8X":
        return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
    if data[12:16] == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        return 1 + (bits & 0x3FFF), 1 + (bits >> 14 & 0x3FFF)
    width, height = struct.unpack("<HH", data[26:30])
    return width & 0x3FFF, height & 0x3FFF


def _ico(data: bytes) -> tuple[int, int] | None:
    """The largest picture: Chromium shows that one, whatever the order (tried 2026-12-30)."""
    found = []
    for number in range(min(int.from_bytes(data[4:6], "little"), _MOST_PICTURES)):
        start = int.from_bytes(data[18 + 16 * number : 22 + 16 * number], "little")
        picture = data[start : start + 25]
        if picture.startswith(_PNG):
            found.append(_png(picture))
        elif len(picture) >= 12 and picture[:4] == b"\x28\0\0\0":  # a BMP, with its mask below
            width, height = struct.unpack("<ii", picture[4:12])
            found.append((width, abs(height) // 2))
    return max((size for size in found if size and min(size) > 0), key=max, default=None)


def _drawing_size(data: bytes) -> tuple[int, int] | None:
    root = _drawing(data)
    if root is None:
        return None
    box = root.get("viewBox", "")[:200].replace(",", " ").split()
    sides = box[2:] if len(box) == 4 else [root.get("width", ""), root.get("height", "")]
    try:
        width, height = (float(side.removesuffix("px")) for side in sides)
        return round(width), round(height)
    except (OverflowError, ValueError):
        return None


def _plain_drawing(data: bytes) -> bool:
    """An SVG that only draws. One that could run, load, or grow is refused, not repaired: what a
    repair misses would stay. It is also served so that nothing in it can run (``api/app.py``)."""
    root = _drawing(data)
    if root is None:
        return False
    parts = list(root.iter())
    copies = sum(part.tag == f"{_SVG}use" for part in parts)
    return copies <= _MOST_COPIES and all(map(_only_draws, parts))


def _drawing(data: bytes) -> ElementTree.Element | None:
    if b"<svg" not in data or b"<!DOCTYPE" in data.upper() or b"<?xml-stylesheet" in data.lower():
        return None  # without a document type there are no entities, so the text cannot grow
    try:
        root = ElementTree.fromstring(data.decode("utf-8-sig"))
    except (ElementTree.ParseError, ValueError, RecursionError):
        return None
    return root if root.tag == f"{_SVG}svg" else None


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


# How each kind starts, and how it says its size.
_KINDS = (
    (re.compile(re.escape(_PNG)), "image/png", _png),
    (re.compile(rb"\xff\xd8\xff"), "image/jpeg", _jpeg),
    (re.compile(rb"RIFF....WEBPVP8[XL ]", re.DOTALL), "image/webp", _webp),
    (re.compile(b"\x00\x00\x01\x00"), "image/x-icon", _ico),
)
