"""What ``python -m medici.batch`` and ``python -m medici.agent`` share: the cap, the keys and the
database, all checked before anything is fetched. Messages name a setting, never its value."""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import closing, contextmanager
from decimal import Decimal
from pathlib import Path

from medici.discovery.choose import search_from_env
from medici.listings.store import init_listings
from medici.model import ModelError
from medici.model.config import client_from_env
from medici.settings import choice
from medici.store.db import connect, init_schema
from medici.store.suppression import suppression_key_from_env

DATABASE_ENV = "MEDICI_DB"
DEFAULT_DATABASE = Path("data") / "medici.db"
ESTIMATE_NOTE = (
    "The cap is Medici's own estimate, not the real bill: tokens are counted from characters, at "
    "the list prices of the services you chose. Your account with each shows the real cost, which "
    "can be higher."
)
_DOLLARS = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,6})?")


class Refused(Exception):  # noqa: N818 - the name says what happened
    """The command cannot start. The message is safe to print."""


def dollars(text: str) -> Decimal:
    """An argparse type for the cap: a plain amount above zero."""
    if not _DOLLARS.fullmatch(text) or not Decimal(text):
        raise argparse.ArgumentTypeError("give an amount in dollars above zero, such as 2.50")
    return Decimal(text)


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--budget",
        type=dollars,
        required=True,
        metavar="DOLLARS",
        help="stop before spending more than this, by Medici's own estimate (not the real bill)",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get(DATABASE_ENV) or DEFAULT_DATABASE),
        help=f"database file (default: ${DATABASE_ENV} or {DEFAULT_DATABASE})",
    )


def allow_any_text() -> None:
    """An old Windows console cannot print every title: show "?" rather than fail."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


def check_keys() -> None:
    """Raise ``Refused`` naming every key research needs that is missing or unusable."""
    problems: dict[str, None] = {}
    for read in (client_from_env, search_from_env, suppression_key_from_env):
        try:
            read()
        except (ModelError, RuntimeError) as error:
            problems[str(error)] = None
    if problems:
        raise Refused(f"{'; '.join(problems)}. Nothing was fetched.")
    if choice.current().search is None:
        print("No web search is chosen, so only the companies' own sites are read.")


@contextmanager
def open_database(path: Path) -> Iterator[sqlite3.Connection]:
    """The app's database. It must exist: a mistyped path would otherwise start a new one, with
    no listings and an empty opt-out list."""
    if not path.is_file():
        raise Refused(
            f"No Medici database at {path}. Run this from the folder you run the app from, set "
            f"{DATABASE_ENV}, or pass --db."
        )
    with closing(connect(path)) as conn:
        try:
            init_schema(conn)
            init_listings(conn)
        except sqlite3.OperationalError as error:
            raise Refused(f"The database at {path} could not be opened ({error}).") from None
        except sqlite3.DatabaseError:
            raise Refused(f"The file at {path} is not a Medici database.") from None
        yield conn
