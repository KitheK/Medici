"""Stages for ``--demo``: the fixture site on this computer and the fake model. All invented."""

from __future__ import annotations

import importlib.util
import json
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from types import ModuleType

from medici.cli.resume import resume_maker
from medici.cli.review import ReviewError, Stages
from medici.email.label import guess_email
from medici.fetch import Fetcher
from medici.model import FakeModelClient
from medici.optout.service import PersonKey, is_person_suppressed
from medici.resume.prompt.generate import facts_to_resume_document
from medici.resume.schema.facts import UserFacts
from medici.scoring.score import choose_people
from medici.store.db import connect, init_schema
from medici.store.suppression import suppression_key_from_env

BANNER = (
    "DEMO: invented people, a local test site and a fake model. Nothing here is real.\n"
    "The test site runs only during this command, so its source links stop working afterwards.\n"
    "Its opt-out list is empty unless you pass --database."
)

_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
_SITE_DOMAIN = "brightloom.example.test"
# What the fake model "finds" on the fixture team page; each is checked against the page as usual.
_TEAM = (
    ("Marisol Quenby", "Technical Recruiter"),
    ("Tobias Wrenfield", "Senior Software Engineer, Fleet Software"),
    ("Ines Calderbrook", "Software Engineer, Fleet Software"),
    ("Dov Harkness", "Engineering Manager, Perception"),
    ("Saskia Penhallow", "Head of Talent"),
)


# The demo user's own facts. Invented, like everything else in the demo.
DEMO_FACTS = UserFacts.from_dict(
    {
        "contact": {"name": "Robin Example", "email": "robin@example.test"},
        "employers": [
            {
                "name": "Quillmark Logistics",
                "title": "Software Engineering Intern",
                "location": "Toronto, ON",
                "start": "May 2026",
                "end": "Aug 2026",
                "bullets": ["Built a Python service that cut route planning time by a third"],
            }
        ],
        "schools": [
            {
                "name": "Example Lake University",
                "degree": "B.Sc. Computer Science",
                "start": "2023",
                "end": "2027",
            }
        ],
        "tools": ["Python", "Linux", "PostgreSQL"],
    }
)


def _load_fixture_server() -> ModuleType:
    spec = importlib.util.spec_from_file_location("medici_fixture_server", _FIXTURES / "serve.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _model_replies(posting_text: str) -> list[dict]:
    folder = _FIXTURES / "postings"
    for case in json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["cases"]:
        if (folder / case["file"]).read_text(encoding="utf-8").strip() == posting_text.strip():
            fields = {name: value or "" for name, value in case["expected"].items()}
            rows = [{"name": n, "role_text": r, "excerpt": f"{n} {r}"} for n, r in _TEAM]
            resume = facts_to_resume_document(DEMO_FACTS).to_dict()
            return [fields, {"contacts": rows}, resume, resume]
    raise ReviewError("The demo only knows the invented postings in fixtures/postings.")


@contextmanager
def _opt_out_list(database: Path | None) -> Iterator[Callable[[PersonKey], bool]]:
    """The user's opt-out list when a database is named; else an empty one for this run only."""
    if database is None:
        key = secrets.token_bytes(32)
    else:
        if not database.is_file():
            raise ReviewError(
                f"No Medici database at {database}, so the opt-out list cannot be checked."
            )
        try:
            key = suppression_key_from_env()
        except RuntimeError as error:
            raise ReviewError(f"{error}, to check the opt-out list. Nobody was shown.") from None
    conn = connect(":memory:" if database is None else str(database))
    try:
        init_schema(conn)
        yield partial(is_person_suppressed, conn, key=key)
    finally:
        conn.close()


@contextmanager
def demo_stages(
    posting_text: str, *, out_dir: Path, database: Path | None = None
) -> Iterator[Stages]:
    if not (_FIXTURES / "serve.py").is_file():
        raise ReviewError("The demo needs a clone of the Medici repository with its fixtures.")
    replies = _model_replies(posting_text)
    client = FakeModelClient(replies)
    with _opt_out_list(database) as opted_out, _fixture_site() as base:

        def start_url_for(domain: str) -> str:
            if domain != _SITE_DOMAIN and not domain.endswith("." + _SITE_DOMAIN):
                raise ReviewError("The demo site only covers Brightloom Robotics postings.")
            return f"{base}/team/"

        yield Stages(
            client=client,
            fetcher=Fetcher(allow_fixture_hosts=True),
            start_url_for=start_url_for,
            choose_people=choose_people,
            is_person_suppressed=opted_out,
            # No lookup on the demo: the invented domain takes no mail. None means "not checked".
            guess_email=partial(guess_email, mx_lookup=lambda _domain: None),
            make_resume=resume_maker(DEMO_FACTS, client, out_dir),
        )


@contextmanager
def _fixture_site() -> Iterator[str]:
    server, base = _load_fixture_server().start_in_thread()
    try:
        yield base
    finally:
        server.shutdown()
        server.server_close()
