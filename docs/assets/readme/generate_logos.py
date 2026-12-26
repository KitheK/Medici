"""Build invented company logo PNGs for readme screenshots (vector emblems, no external APIs)."""

from __future__ import annotations

import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RENDER = REPO / "tests" / "e2e" / "browser" / "render_brand_logos.cjs"


def main() -> None:
    if not RENDER.is_file():
        raise SystemExit(f"Missing {RENDER}")
    done = subprocess.run(["node", str(RENDER)], cwd=RENDER.parent, check=False)
    raise SystemExit(done.returncode)


if __name__ == "__main__":
    main()