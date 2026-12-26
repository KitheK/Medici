#!/usr/bin/env python3
"""Capture full-page README previews: GitHub tree page, or GitHub-markdown CSS locally."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tests" / "e2e" / "browser" / "readme_github_preview.cjs"
OUT = REPO / "docs" / "assets" / "readme" / "previews"
ARTIFACTS = Path("/opt/cursor/artifacts/readme")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(REPO), **kwargs)


def _server(port: int) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _run(mode: str, origin: str) -> bool:
    readme = REPO / "README.md"
    done = subprocess.run(
        ["node", str(SCRIPT), str(readme), origin, str(OUT), mode],
        cwd=SCRIPT.parent,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if done.returncode != 0:
        print(done.stderr, file=sys.stderr)
        return False
    print(done.stdout.strip())
    return True


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    port = 18888
    httpd = _server(port)
    origin = f"http://127.0.0.1:{port}"
    time.sleep(0.2)
    try:
        ok_light = _run("github-light", origin)
        ok_dark = _run("github-dark", origin)
        if not ok_light:
            ok_light = _run("local-light", origin)
        if not ok_dark:
            ok_dark = _run("local-dark", origin)
        if not (ok_light and ok_dark):
            raise SystemExit(1)
        for name in ("readme-github-light.png", "readme-github-dark.png"):
            src = OUT / name
            if src.is_file():
                (ARTIFACTS / name).write_bytes(src.read_bytes())
        print(json.dumps({"ok": True, "out": str(OUT), "artifacts": str(ARTIFACTS)}))
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()