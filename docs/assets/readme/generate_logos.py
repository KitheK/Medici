"""Build invented company logo PNGs for readme screenshots only (no external services)."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

# (company name, brand hex, symbol letter)
BRANDS: tuple[tuple[str, str, str], ...] = (
    ("Brightloom Analytics", "#1e4d8c", "B"),
    ("Copperleaf Robotics", "#b45309", "C"),
    ("Saltmarsh Health", "#0f766e", "S"),
    ("Northquill Games", "#7c3aed", "N"),
    ("Pinegrove Energy", "#15803d", "P"),
    ("Tidewater Mapping", "#0369a1", "T"),
    ("Ferngate Payments", "#be123c", "F"),
    ("Quillstone Press", "#4338ca", "Q"),
    ("Amberfield Foods", "#ca8a04", "A"),
    ("Kestrel & Vane Aerospace", "#64748b", "K"),
    ("Lanternfish Audio", "#db2777", "L"),
    ("Harrowgate Rail", "#0e7490", "H"),
)

OUT = Path(__file__).resolve().parent / "brand-logos"


def _png(w: int, h: int, rgba_rows: list[bytes]) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + row for row in rgba_rows)
    compressed = zlib.compress(raw, 9)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    header = b"\x89PNG\r\n\x1a\n"
    return header + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


def _hex_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def logo_pixels(hex_color: str, letter: str, size: int = 128) -> list[bytes]:
    r, g, b = _hex_rgb(hex_color)
    cx, cy, rad = size // 2, size // 2, int(size * 0.38)
    rows: list[bytes] = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            dx, dy = x - cx, y - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if dist <= rad:
                row.extend((r, g, b, 255))
            elif dist <= rad + 2:
                mix = 1 - (dist - rad) / 2
                fade = int(255 * (1 - mix))
                row.extend((fade + int(r * mix), fade + int(g * mix), fade + int(b * mix), 255))
            else:
                row.extend((255, 255, 255, 255))
        rows.append(bytes(row))
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for company, color, letter in BRANDS:
        slug = (
            company.lower()
            .replace(" & ", "-")
            .replace("&", "")
            .replace(" ", "-")
            .replace("--", "-")
        )
        path = OUT / f"{slug}.png"
        data = _png(128, 128, logo_pixels(color, letter))
        path.write_bytes(data)
        print(path.name, len(data), "bytes")


if __name__ == "__main__":
    main()