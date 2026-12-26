#!/usr/bin/env python3
"""Capture readme screenshots: demo data + invented logos (no real Logo.dev key).

Run from repo root after ``make install-browser``:

    python3 tools/capture_readme_screenshots.py

Writes PNGs under ``docs/assets/readme/screenshots/``. Application stages are
seeded in the browser via ``readme_shots.cjs`` (local marks, not server state).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

# Running as ``python3 tools/this.py`` puts ``tools/`` on sys.path and shadows stdlib ``queue``.
_TOOLS = Path(__file__).resolve().parent
sys.path = [p for p in sys.path if Path(p).resolve() != _TOOLS]

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
OUT = REPO / "docs/assets/readme/screenshots"
BRAND_LOGOS = REPO / "docs/assets/readme/brand-logos"
BROWSER_DIR = REPO / "tests/e2e/browser"
SCRIPT = BROWSER_DIR / "readme_shots.cjs"

# Invented key — only so cached logos are served; never call Logo.dev from this script.
os.environ.setdefault("MEDICI_LOGO_KEY", "pk-readme-screenshots-invented")


def _seed_logos(logos_dir: Path) -> None:
    from medici.logos.folder import Folder, file_name

    generate = REPO / "docs/assets/readme/generate_logos.py"
    subprocess.run([sys.executable, str(generate)], check=True, cwd=REPO)
    folder = Folder(logos_dir)
    logos_dir.mkdir(parents=True, exist_ok=True)
    for path in BRAND_LOGOS.glob("*.png"):
        company = path.stem.replace("-", " ").title().replace(" And ", " & ")
        # Match demo company names (slug is lossy); map by prefix
        name_map = {
            "brightloom-analytics": "Brightloom Analytics",
            "copperleaf-robotics": "Copperleaf Robotics",
            "saltmarsh-health": "Saltmarsh Health",
            "northquill-games": "Northquill Games",
            "pinegrove-energy": "Pinegrove Energy",
            "tidewater-mapping": "Tidewater Mapping",
            "ferngate-payments": "Ferngate Payments",
            "quillstone-press": "Quillstone Press",
            "amberfield-foods": "Amberfield Foods",
            "kestrel-vane-aerospace": "Kestrel & Vane Aerospace",
            "lanternfish-audio": "Lanternfish Audio",
            "harrowgate-rail": "Harrowgate Rail",
        }
        company = name_map.get(path.stem, company)
        hashed = file_name(company)
        if hashed:
            folder.write(hashed, path.read_bytes())


def _server(tmp: Path, port: int) -> tuple[object, str]:
    from medici.api.app import make_server
    from medici.api.demo import demo_stages

    tmp.mkdir(parents=True, exist_ok=True)
    logos_dir = tmp / "logos"
    keys_dir = tmp / "keys"
    keys_dir.mkdir(parents=True, exist_ok=True)
    os.environ["MEDICI_LOGOS_DIR"] = str(logos_dir)
    os.environ["MEDICI_KEYS_DIR"] = str(keys_dir)
    _seed_logos(logos_dir)

    stages = replace(demo_stages(delay=0), demo=False)
    server = make_server(stages, port=port)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    time.sleep(0.3)
    origin = f"http://127.0.0.1:{port}"
    return server, origin


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not SCRIPT.is_file():
        raise SystemExit(f"Missing {SCRIPT}")
    port = 18765
    server, origin = _server(Path("/tmp/medici-readme-capture"), port)
    try:
        done = subprocess.run(
            ["node", str(SCRIPT), origin, str(OUT)],
            cwd=BROWSER_DIR,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if done.returncode != 0:
            print(done.stderr, file=sys.stderr)
            raise SystemExit(done.returncode)
        print(done.stdout)
        summary = json.loads(done.stdout.splitlines()[-1])
        if summary.get("problems"):
            print("Warnings:", summary["problems"], file=sys.stderr)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()