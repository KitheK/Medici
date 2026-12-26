"""``python -m medici.mcp``: Medici's tools for an AI app on this computer.

The app starts this and talks to it over standard input and output. No port is opened. Set it up
once in the app's own settings: see docs/mcp.md.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from threading import Lock
from typing import Any, BinaryIO

from medici.batch.command import DATABASE_ENV, DEFAULT_DATABASE
from medici.logging.names import saved_names
from medici.logging.safe import RedactingFilter, install
from medici.mcp.server import Message, Server

MAX_LINE = 2 * 1024 * 1024
_WORKERS = 4  # a search can take minutes, and the app may ask for something else meanwhile


def _dollars(text: str) -> Decimal:
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("give an amount in US dollars, such as 1.00") from None
    if not amount.is_finite() or amount < 0:
        raise argparse.ArgumentTypeError("give an amount in US dollars, such as 1.00")
    return amount


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m medici.mcp",
        description="Offer Medici's tools to an AI app on this computer (MCP over standard input).",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get(DATABASE_ENV) or DEFAULT_DATABASE),
        help=f"Medici's database, best as a full path (default: ${DATABASE_ENV} or"
        f" {DEFAULT_DATABASE})",
    )
    parser.add_argument(
        "--budget",
        type=_dollars,
        default=Decimal("1.00"),
        help="the most one run may spend on models and searches, by Medici's estimate"
        " (default: 1.00)",
    )
    parser.add_argument(
        "--show-setup",
        action="store_true",
        help="print what to paste into the app's settings, and stop. It holds no key",
    )
    return parser


def setup(database: Path, budget: Decimal) -> str:
    """The entry an app needs, with full paths: it may start this from any folder."""
    args = ["-m", "medici.mcp", "--budget", str(budget), "--db", str(database.resolve())]
    entry = {"type": "stdio", "command": sys.executable, "args": args}
    return json.dumps({"mcpServers": {"medici": entry}}, indent=2)


def serve(
    lines: BinaryIO, out: BinaryIO, make_server: Callable[[Callable[[Message], None]], Server]
) -> None:
    """Read messages until the app closes the input, then let running calls finish."""
    lock = Lock()

    def send(message: Message) -> None:
        data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        try:
            with lock:
                out.write(data)
                out.flush()
        except (OSError, ValueError):
            pass  # the app has gone

    server = make_server(send)
    with ThreadPoolExecutor(_WORKERS) as pool:
        while line := lines.readline(MAX_LINE + 1):
            if len(line) > MAX_LINE:
                send(_problem(-32600, "This message is too long."))
                while line and not line.endswith(b"\n"):
                    line = lines.readline(MAX_LINE)
                continue
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):
                send(_problem(-32700, "This is not JSON."))
                continue
            if _may_take_long(message):
                pool.submit(server.handle, message)
            else:  # quick, and the first ones must stay in order
                server.handle(message)


def _may_take_long(message: Any) -> bool:
    """A tool call, or the user's answer to a question, which runs one."""
    return isinstance(message, dict) and message.get("method", "tools/call") == "tools/call"


def _problem(code: int, text: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": None, "error": {"code": code, "message": text}}


def _version() -> str:
    try:
        return version("medici")
    except PackageNotFoundError:
        return "0"


def main(argv: Sequence[str] | None = None, *, mask: RedactingFilter | None = None) -> int:
    from medici.batch.budget import Budget
    from medici.tools import NeedsConfirmation, ToolProblem, build, database_at

    args = build_parser().parse_args(argv)
    # Only protocol messages may be on standard output, whatever a library prints.
    out_text, sys.stdout = sys.stdout, sys.stderr
    if not args.db.is_file():
        print(
            "medici: there is no Medici database there. Give the full path with --db, and open"
            " Medici once first.",
            file=sys.stderr,
        )
        return 1
    if args.show_setup:
        print(setup(args.db, args.budget), file=out_text)
        return 0
    if mask:
        mask.names_from(lambda: saved_names(args.db))
    tools = build(
        database_at(args.db),
        now=lambda: datetime.now(UTC),
        budget=Budget(args.budget),  # priced at each call, as the provider can change meanwhile
    )

    def make_server(send: Callable[[Message], None]) -> Server:
        return Server(tools, send, version=_version(), needs=(ToolProblem, NeedsConfirmation))

    serve(sys.stdin.buffer, out_text.buffer, make_server)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(mask=install()))
