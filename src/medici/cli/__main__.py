"""``python -m medici.cli review <posting-file>``: print a review card and make a resume PDF.

One command joins every stage: read the posting, read the company's page, rank at most three
people, check the opt-out list (before and after the address guess), guess each address, and
write a one-page resume from the user's facts. Nothing is ever sent.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from pathlib import Path

from medici.cli.card import format_card
from medici.cli.demo import BANNER, demo_stages
from medici.cli.resume import resume_maker
from medici.cli.review import ReviewError, Stages, run_review
from medici.email.label import guess_email
from medici.email.mx import lookup_mx
from medici.fetch import Fetcher
from medici.model import ModelError
from medici.model.anthropic_client import AnthropicModelClient
from medici.optout.service import is_person_suppressed
from medici.resume.schema.facts import UserFacts
from medici.scoring.score import choose_people
from medici.store.db import connect, init_schema
from medici.store.suppression import suppression_key_from_env

# The app's database, where its opt-out list lives (as in ``medici.api.__main__``).
DATABASE_ENV = "MEDICI_DB"
DEFAULT_DATABASE = Path("data") / "medici.db"
# Beside the database, which .gitignore keeps out of the repository: resumes hold personal data.
DEFAULT_OUT = Path("data") / "resumes"
NO_FACTS = "not made (pass --facts with your facts file to make one)"


def _read_facts(path: Path) -> UserFacts:
    try:
        return UserFacts.from_dict(json.loads(path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ReviewError("The facts file could not be read as Medici facts JSON.") from None


def opt_out_database(path: Path) -> Path:
    """The database holding the opt-out list. It must exist: a mistyped path, or the default
    looked up from another folder, would otherwise check a new, empty list and say it had."""
    if not path.is_file():
        raise ReviewError(
            f"No Medici database at {path}, so the opt-out list cannot be checked. Run this from "
            f"the folder you run the app from, set {DATABASE_ENV}, or pass --database."
        )
    return path


# Sites Medici never reads, whatever a posting names (as the fetcher's own rules say).
_NEVER_READ = ("linkedin.com",)


def company_fetcher(domain: str) -> Fetcher:
    """A fetcher allowed to read the company's own site, named by the posting, and nothing else.

    The posting is untrusted text, so its domain is checked first: an IP address, a local name or
    a site Medici never reads is refused. ``www.`` and the bare name count as the same site.
    """
    host = domain.strip().rstrip(".").lower()
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        pass
    else:
        raise ReviewError(
            "The posting names an IP address, not a company domain, so it is not read."
        )
    last = host.rsplit(".", 1)[-1]
    if last.isdigit() or re.fullmatch(r"0x[0-9a-f]+", last):  # 127.1, 0x7f.1: an address
        raise ReviewError(
            "The posting names an IP address, not a company domain, so it is not read."
        )
    if (
        "." not in host
        or host == "localhost"
        or host.endswith((".localhost", ".local", ".internal"))
    ):
        raise ReviewError(
            "The posting names a local address, not a company domain, so it is not read."
        )
    if any(host == site or host.endswith("." + site) for site in _NEVER_READ):
        raise ReviewError("Medici does not read that site.")
    bare = host.removeprefix("www.")
    return Fetcher(company_hosts=frozenset({bare, f"www.{bare}", host}))


@contextmanager
def default_stages(args: argparse.Namespace) -> Iterator[Stages]:
    """Stages for a normal run. They never fall back to fixtures or the fake model, and never
    show anyone without checking the opt-out list."""
    try:
        client = AnthropicModelClient.from_env()
    except ModelError:
        raise ReviewError(
            "No model is set up. Set ANTHROPIC_API_KEY, or add --demo to see an invented example."
        ) from None
    try:
        key = suppression_key_from_env()
    except RuntimeError as error:
        raise ReviewError(f"{error}, to check the opt-out list. Nobody was shown.") from None
    facts = _read_facts(args.facts) if args.facts else None
    database = opt_out_database(
        args.database or Path(os.environ.get(DATABASE_ENV) or DEFAULT_DATABASE)
    )
    conn = connect(str(database))
    try:
        init_schema(conn)
        yield Stages(
            client=client,
            fetcher=Fetcher(),
            fetcher_for=company_fetcher,
            choose_people=choose_people,
            is_person_suppressed=partial(is_person_suppressed, conn, key=key),
            guess_email=partial(guess_email, mx_lookup=lookup_mx),
            make_resume=resume_maker(facts, client, args.out) if facts else lambda _p: NO_FACTS,
        )
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="medici", description="Review people for one posting.")
    commands = parser.add_subparsers(dest="command", required=True)
    review = commands.add_parser("review", help="print a review card for one job posting")
    review.add_argument("posting_file", type=Path, help="text file holding the job posting")
    review.add_argument(
        "--facts", type=Path, help="your facts JSON, for the resume (the app's Your facts page)"
    )
    review.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"folder for the resume PDF (default: {DEFAULT_OUT})",
    )
    review.add_argument(
        "--database",
        type=Path,
        help=f"database holding the opt-out list (default: ${DATABASE_ENV} or {DEFAULT_DATABASE})",
    )
    review.add_argument(
        "--demo",
        action="store_true",
        help="use invented people, a local test site and a fake model (no key, no internet)",
    )
    return parser


def _read_posting(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        raise ReviewError("The posting file could not be read as a UTF-8 text file.") from None
    if not text.strip():
        raise ReviewError("The posting file is empty.")
    return text


def main(
    argv: Sequence[str] | None = None, *, make_stages: Callable[[], Stages] | None = None
) -> int:
    args = build_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # an old Windows console cannot print every name
    try:
        text = _read_posting(args.posting_file)
        if args.demo and args.facts is not None:
            raise ReviewError("--demo uses invented facts, so it cannot take --facts.")
        if args.demo:
            print(BANNER + "\n", flush=True)
            with demo_stages(text, out_dir=args.out, database=args.database) as stages:
                card = format_card(run_review(text, stages))
        elif make_stages is not None:
            card = format_card(run_review(text, make_stages()))
        else:
            with default_stages(args) as stages:
                card = format_card(run_review(text, stages))
    except ReviewError as err:
        print(f"medici: {err}", file=sys.stderr)
        return 1
    except Exception as err:  # noqa: BLE001 - a trace could print names from a page or posting
        print(f"medici: unexpected error ({type(err).__name__}).", file=sys.stderr)
        return 1
    print(card)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
