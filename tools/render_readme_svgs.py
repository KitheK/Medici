#!/usr/bin/env python3
"""Render readme SVG previews as PNG via Playwright (maintainer tool)."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ASSETS = REPO / "docs/assets/readme"
OUT = ASSETS / "previews"
SCRIPT = REPO / "tests/e2e/browser/readme_svg_preview.cjs"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    svgs = sorted(ASSETS.glob("*.svg"))
    done = subprocess.run(
        ["node", str(SCRIPT), str(ASSETS), str(OUT), *[str(p) for p in svgs]],
        cwd=SCRIPT.parent,
        check=False,
    )
    raise SystemExit(done.returncode)


if __name__ == "__main__":
    main()