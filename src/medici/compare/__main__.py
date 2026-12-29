"""``python -m medici.compare PATH``: the same postings through every AI provider with a key.

PATH is a JSON list of ``{"company", "title"}``. Keys come from the Keys page of the app or from the
terminal; this command never asks for one. It shows counts, and writes them with one private page of
names to a folder outside any repository. Both files are saved after each posting and each piece of
writing, marked unfinished until the end, so a run that is stopped keeps what it paid for.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path

from medici.batch.budget import Budget, budget_for
from medici.batch.command import DATABASE_ENV, DEFAULT_DATABASE, allow_any_text
from medici.compare import rehearsal
from medici.compare.postings import NoPostings, read_postings
from medici.compare.report import UNFINISHED, counts, private_page
from medici.compare.run import Result, measure
from medici.contacts import Contact
from medici.logging.safe import install
from medici.model import ModelError
from medici.model.providers import IN_APP, PROVIDERS, Provider
from medici.posting import Posting
from medici.settings import choice, keys

COUNTS, PRIVATE = "compare-counts.txt", "compare-people-PRIVATE.html"


def _dollars(text: str) -> Decimal:
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("give an amount in US dollars, such as 1.50") from None
    if not amount.is_finite() or amount <= 0:
        raise argparse.ArgumentTypeError("give an amount in US dollars, such as 1.50")
    return amount


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m medici.compare",
        description="Run the same postings through each AI provider and compare the counts.",
    )
    parser.add_argument(
        "postings", type=Path, help='a JSON file: [{"company": "...", "title": "..."}]'
    )
    parser.add_argument(
        "--budget",
        type=_dollars,
        default=Decimal("1.50"),
        help="the most to spend in all, by Medici's estimate, shared equally (default: 1.50)",
    )
    parser.add_argument(
        "--only", help=f"providers to use, with commas between (default: {','.join(IN_APP)})"
    )
    parser.add_argument(
        "--rehearse", action="store_true", help="made-up answers: free, and no key is read"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path.home() / "medici-compare",
        help="folder for the two files, outside any repository (default: medici-compare in your"
        " home folder)",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get(DATABASE_ENV) or DEFAULT_DATABASE),
        help="Medici's database, for the opt-out list",
    )
    return parser


def _in_a_repository(folder: Path) -> bool:
    at = folder.resolve()
    return any((parent / ".git").exists() for parent in (at, *at.parents))


def _usable(wanted: Sequence[str]) -> tuple[list[Provider], list[str]]:
    """The providers that can run, and why each other one cannot."""
    ready, skipped = [], []
    agreed = choice.saved().agreed
    for name in wanted:
        provider = PROVIDERS[name]
        if not keys.current(name):
            skipped.append(f"{provider.label}: no key. Add it under Profile, then Keys.")
        elif provider.agreement and name not in agreed:
            skipped.append(
                f"{provider.label}: read and accept its note under Profile, then Keys first."
            )
        else:
            ready.append(provider)
    return ready, skipped


def _opt_outs(database: Path) -> Callable[[Contact, Posting], bool] | None:
    """The opt-out check, or None when the list cannot be read: then no name is written."""
    from medici.optout.service import is_person_suppressed
    from medici.store.db import connect
    from medici.store.identity import PersonKey
    from medici.store.suppression import suppression_key_from_env

    if not database.is_file():
        return None
    try:
        key = suppression_key_from_env()
    except RuntimeError:
        return None

    def check(contact: Contact, posting: Posting) -> bool:
        with closing(connect(database)) as conn:
            person = PersonKey(name=contact.name, company=posting.company or "")
            return is_person_suppressed(conn, person, key=key)

    return check


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    allow_any_text()
    wanted = [one.strip() for one in args.only.split(",")] if args.only else list(IN_APP)
    if not wanted or any(name not in IN_APP for name in wanted):
        parser.error(f"--only takes: {', '.join(IN_APP)}")
    if _in_a_repository(args.out):
        parser.error("--out is inside a repository, and one of the files names real people")
    try:
        postings = read_postings(args.postings)
    except NoPostings as error:
        print(f"medici: {error}", file=sys.stderr)
        return 1

    if args.rehearse:
        providers, skipped = [PROVIDERS[name] for name in wanted], []
        check = rehearsal.nobody_opted_out
    else:
        providers, skipped = _usable(wanted)
        check = _opt_outs(args.db)
    for line in skipped:
        print(f"Left out. {line}")
    if not providers:
        print("medici: no provider can be used, so nothing was run.", file=sys.stderr)
        return 1
    share = args.budget / len(providers)
    if not args.rehearse:
        print(
            f"{len(postings)} postings. Stopping at US${args.budget} in all, by Medici's estimate:"
            " the real bills can be higher. Each provider gets the company names and job titles."
        )
    return _compare(args, postings, providers, share, check)


class _Files:
    """The counts and the private page, as far as the run has come."""

    def __init__(self, args: argparse.Namespace, postings: Sequence[Posting], names: bool) -> None:
        self._folder: Path = args.out
        self._title = "REHEARSAL: made-up answers.\n" if args.rehearse else ""
        self._postings = postings
        self._names = names  # False when the opt-out list could not be read
        self._told = False
        self.counts, self.page = self._folder / COUNTS, self._folder / PRIVATE

    def table(
        self, results: Sequence[Result], budgets: dict[str, Budget], *, finished: bool
    ) -> str:
        mark = "" if finished else f"UNFINISHED: {UNFINISHED}\n"
        spent = {name: budget.spent for name, budget in budgets.items()}
        return f"{self._title}{mark}{counts(results, spent)}"

    def save(
        self, results: Sequence[Result], budgets: dict[str, Budget], *, finished: bool = False
    ) -> bool:
        """Whether both were saved. A failure does not end the run: it is paid for."""
        table = self.table(results, budgets, finished=finished)
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            _replace(self.counts, table)
            if self._names:
                _replace(self.page, private_page(self._postings, results, finished=finished))
            else:
                self.page.unlink(missing_ok=True)
        except OSError:
            if not self._told:
                print(f"The files in {self._folder} could not be saved. Is one of them open?")
            self._told = True
            return False
        return True


def _replace(path: Path, text: str) -> None:
    """Write beside the file and then swap, so that being stopped leaves the old one or the new."""
    part = path.with_name(f"{path.name}.part")
    try:
        part.write_text(text, encoding="utf-8")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def _compare(
    args: argparse.Namespace,
    postings: Sequence[Posting],
    providers: Sequence[Provider],
    share: Decimal,
    check: Callable[[Contact, Posting], bool] | None,
) -> int:
    results: list[Result] = []
    budgets: dict[str, Budget] = {}
    files = _Files(args, postings, names=check is not None)
    stopped = False
    try:
        for provider in providers:
            budget = budget_for(share, writing=provider.name, search=provider.name)
            if args.rehearse:
                client, make_search = rehearsal.clients(provider)
            else:
                key = keys.current(provider.name)
                try:
                    client = provider.build(key)
                except ModelError as error:
                    print(f"Left out. {provider.label}: {error}.")
                    continue
                make_search = (
                    (lambda p=provider, k=key: p.build_search(k)) if provider.search else None
                )
            budgets[provider.name] = budget

            def save(result: Result, before: tuple[Result, ...] = tuple(results)) -> None:
                results[:] = [*before, result]
                files.save(results, budgets)

            done = measure(
                provider.name,
                postings,
                client=client,
                make_search=make_search,
                budget=budget,
                is_suppressed=check or (lambda _contact, _posting: False),
                tell=lambda line: print(line, flush=True),
                save=save,
            )
            save(done)  # also when the cap stopped it before its first piece
    except KeyboardInterrupt:
        stopped = True
    if not results:
        return 130 if stopped else 1
    print(f"\n{files.table(results, budgets, finished=not stopped)}")
    if not files.save(results, budgets, finished=not stopped):
        return 1
    print(f"Counts, safe to share: {files.counts}")
    if check is None:
        print(
            "No names were written: the opt-out list could not be read. Give Medici's database with"
            " --db, and create the opt-out key under Profile, then Keys."
        )
    else:
        print(f"PRIVATE, names real people. Do not share it, and delete it when done: {files.page}")
    return 130 if stopped else 0


if __name__ == "__main__":
    install()
    raise SystemExit(main())
