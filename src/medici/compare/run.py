"""Measure one provider on the postings: who it finds, and whether its writing passes the checks."""

from __future__ import annotations

import logging
import re
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

from medici.batch.budget import Budget, BudgetExhausted, MeteredClient, MeteredSearch
from medici.compare.reasons import NETWORK, NO_ANSWER, OTHER, kinds
from medici.contacts import Contact
from medici.discovery.people import doubted, find_people, suggestable
from medici.discovery.search import SearchClient
from medici.drafts import DraftRejectedError, draft_email
from medici.model import ModelClient, ModelError
from medici.model.client import TransportError
from medici.posting import Posting
from medici.resume.prompt.generate import generate_resume
from medici.resume.schema.facts import UserFacts
from medici.resume.schema.validate import ValidationError
from medici.scoring.score import ScoredContact, choose_people

WRITING_POSTINGS = 3  # an email and a resume for each of the first few
# Someone who does not exist, so the writing is compared without the user's own facts.
FACTS = UserFacts.from_dict(
    {
        "employers": [
            {
                "name": "Quillmark Logistics",
                "title": "Software Engineering Intern",
                "location": "Toronto, ON",
                "start": "May 2026",
                "end": "Aug 2026",
                "bullets": [
                    "Built a Python service that cut route planning time by a third",
                    "Moved 14 nightly reports from spreadsheets to PostgreSQL",
                ],
            }
        ],
        "schools": [
            {"name": "Example Lake University", "degree": "BSc", "start": "2023", "end": "2027"}
        ],
        "tools": ["Python", "Linux", "PostgreSQL"],
    }
)


@dataclass(slots=True)
class Row:
    """One posting. ``people`` names real people: only the private file may show them."""

    shown: int = 0
    recruiter: bool = False
    problem: str = ""
    seconds: float = 0.0
    people: list[ScoredContact] = field(default_factory=list, repr=False)


@dataclass(slots=True)
class Writing:
    """How often one kind of writing passed, was refused by the checks or failed, and why."""

    passed: int = 0
    refused: int = 0
    failed: int = 0
    reasons: Counter[str] = field(default_factory=Counter)  # kinds, each once for each piece

    def total(self) -> int:
        return self.passed + self.refused + self.failed


@dataclass(slots=True)
class Result:
    provider: str
    searched: bool
    rows: list[Row] = field(default_factory=list)
    why: Counter[str] = field(default_factory=Counter)  # what the people search logged
    emails: Writing = field(default_factory=Writing)
    resumes: Writing = field(default_factory=Writing)
    writing_seconds: float = 0.0
    stopped: bool = False  # the cost cap was reached


_COUNT = re.compile(r"\b([a-z_]+)=(\d+)")


@contextmanager
def _counted(why: Counter[str]) -> Iterator[None]:
    """Add up the line of counts the people search logs. It holds no names."""

    class Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            text = record.getMessage()
            if text.startswith("people search "):
                why.update({name: int(value) for name, value in _COUNT.findall(text)})

    logger, handler = logging.getLogger("medici.discovery.people"), Handler()
    level, spread = logger.level, logger.propagate
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        yield
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)
        logger.propagate = spread


def measure(
    provider: str,
    postings: Sequence[Posting],
    *,
    client: ModelClient,
    make_search: Callable[[], SearchClient] | None,
    budget: Budget,
    is_suppressed: Callable[[Contact, Posting], bool],
    tell: Callable[[str], None] = lambda _line: None,
    save: Callable[[Result], None] = lambda _result: None,
    clock: Callable[[], float] = time.monotonic,
) -> Result:
    """Everything is in counts, except ``Row.people``. ``make_search`` None: it cannot search.

    ``save`` is given the result so far after each posting and each piece of writing.
    """
    result = Result(provider, searched=make_search is not None)
    try:
        if make_search is not None:
            with _counted(result.why):
                for number, posting in enumerate(postings, 1):
                    tell(f"{provider}: searching, {number} of {len(postings)}")
                    result.rows.append(
                        _search(posting, make_search(), budget, is_suppressed, clock)
                    )
                    save(result)
        began = clock()
        metered = MeteredClient(client, budget)
        for number, posting in enumerate(postings[:WRITING_POSTINGS], 1):
            tell(f"{provider}: writing, {number} of {len(postings[:WRITING_POSTINGS])}")
            text = "\n".join(filter(None, (posting.title, posting.company)))
            for writing, write in (
                (
                    result.emails,
                    lambda p=posting: draft_email(p, "Robin Example", "Recruiter", FACTS, metered),
                ),
                (result.resumes, lambda t=text: generate_resume(FACTS, metered, t)),
            ):
                _add(writing, write)
                result.writing_seconds = clock() - began
                save(result)
    except BudgetExhausted:
        result.stopped = True
    return result


def _search(
    posting: Posting,
    search: SearchClient,
    budget: Budget,
    is_suppressed: Callable[[Contact, Posting], bool],
    clock: Callable[[], float],
) -> Row:
    began = clock()
    try:
        found = find_people(posting, MeteredSearch(search, budget))
        chosen = choose_people(
            posting,
            [],
            is_suppressed=lambda contact: is_suppressed(contact, posting),
            search_contacts=suggestable(found),
            doubted=doubted(found),
        )
    except ModelError as error:
        # Medici's own fixed words: a client never puts a key or an answer in its errors.
        return Row(problem=str(error)[:200], seconds=clock() - began)
    return Row(
        shown=len(chosen),
        recruiter=any(one.label == "recruiter" for one in chosen),
        seconds=clock() - began,
        people=chosen,
    )


def _add(writing: Writing, write: Callable[[], object]) -> None:
    """Write one piece and count how it went. No text of it is kept, only the kinds of problem."""
    try:
        write()
    except TransportError:
        writing.failed += 1
        writing.reasons[NETWORK] += 1
    except ModelError:
        writing.failed += 1
        writing.reasons[NO_ANSWER] += 1
    except (DraftRejectedError, ValidationError) as error:
        writing.refused += 1
        writing.reasons.update(kinds(error.problems))
    except ValueError:  # the posting itself cannot be written about
        writing.refused += 1
        writing.reasons[OTHER] += 1
    else:
        writing.passed += 1
