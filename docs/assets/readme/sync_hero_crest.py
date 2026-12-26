"""Embed ``web/assets/logo-96.png`` into hero banner SVGs (GitHub-safe data URI)."""

from __future__ import annotations

import base64
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CREST = REPO / "web" / "assets" / "logo-96.png"
HEROES = (HERE / "hero-banner-light.svg", HERE / "hero-banner-dark.svg")

# width/height match logo-96.png aspect in the header slot
_IMG_TAG = (
    '<image x="96" y="80" width="80" height="84" href="data:image/png;base64,{data}" '
    'preserveAspectRatio="xMidYMid meet">\n'
    '      <animate attributeName="opacity" values="1;0.94;1" dur="4s" repeatCount="indefinite"/>\n'
    "    </image>"
)
_OLD_CREST = re.compile(
    r"  <!-- Crest[^>]*-->.*?  </g>\n|  <g transform=\"translate\(96 92\)\">.*?  </g>\n",
    re.DOTALL,
)


def main() -> None:
    data = base64.b64encode(CREST.read_bytes()).decode("ascii")
    inner = _IMG_TAG.format(data=data)
    block = f"  <!-- Crest: web/assets/logo-96.png -->\n  <g>\n    {inner}\n  </g>\n"
    for path in HEROES:
        text = path.read_text(encoding="utf-8")
        new = _OLD_CREST.sub(block, text, count=1)
        path.write_text(new, encoding="utf-8")
        print("updated", path.name)


if __name__ == "__main__":
    main()