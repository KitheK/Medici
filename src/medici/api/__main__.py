"""`python -m medici.api` opens Medici on this computer; `--demo` uses invented data."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from medici.api.app import DEFAULT_PORT, HOST, make_server

DATABASE_ENV = "MEDICI_DB"
DEFAULT_DATABASE = Path("data") / "medici.db"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m medici.api", description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--demo", action="store_true", help="invented listings and people, nothing is saved"
    )
    args = parser.parse_args(argv)
    if args.demo:
        from medici.api.demo import demo_stages

        stages = demo_stages()
    else:
        from medici.api.stages import load_stages

        stages = load_stages(Path(os.environ.get(DATABASE_ENV) or DEFAULT_DATABASE))
    try:
        server = make_server(stages, port=args.port)
    except OSError:
        print(f"Port {args.port} is in use. Medici may already be open, or pass --port.")
        return 1
    note = " with invented data" if args.demo else ""
    print(
        f"Medici is open{note} at http://{HOST}:{server.server_address[1]} (Ctrl+C stops it)",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
