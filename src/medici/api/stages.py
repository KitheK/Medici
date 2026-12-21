"""The parts of Medici the server calls, passed in so tests and the demo can use fakes.

`load_stages` imports the real ones lazily. One that is not built yet is None, and the server then
answers "not available yet" for it alone.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Protocol, TypeVar

from medici.api.schemas import ApiError
from medici.model.client import ModelError
from medici.posting.models import Posting
from medici.resume.schema.facts import ResumeDocument, UserFacts

T = TypeVar("T")


class RefreshStage(Protocol):
    def is_due(self, conn: Any, *, now: datetime) -> bool: ...

    def last_run(self, conn: Any) -> datetime | None: ...

    def run(self, conn: Any, *, now: datetime) -> dict[str, Any]:
        """Return {"added": int, "removed": int, "failed": [source names]}."""
        ...


@dataclass(frozen=True)
class Stages:
    connect: Callable[[], AbstractContextManager[Any]]
    # The functions of `medici.listings.store`, plus `RawListing` and `listing_key`.
    store: Any | None = None
    research: Callable[..., Any] | None = None  # (conn, listing_id, *, now)
    draft_email: Callable[[Posting, str, str, UserFacts], Any] | None = None
    draft_resume: Callable[[UserFacts, str], ResumeDocument] | None = None
    # document_from_edits, check_edits, edited_pdf, and the errors edited_pdf raises
    resume: Any | None = None
    refresh: RefreshStage | None = None
    opt_out: Callable[[Any, Any, str], None] | None = None  # (conn, person, company)
    parse_posting: Callable[[str], Posting] | None = None


def load_stages(database: Path) -> Stages:
    """Everything real that is installed, on the user's own database."""
    return Stages(
        connect=_connector(database),
        store=_optional(_store),
        research=_optional(_research),
        draft_email=_optional(_draft_email),
        draft_resume=_optional(_draft_resume),
        resume=_optional(_resume),
        refresh=_optional(_refresh),
        opt_out=_optional(_opt_out),
        parse_posting=_optional(_parse_posting),
    )


def _optional(load: Callable[[], T]) -> T | None:
    try:
        return load()
    except ImportError:
        return None


def _connector(database: Path) -> Callable[[], AbstractContextManager[sqlite3.Connection]]:
    """One connection per request: requests run on their own threads."""
    ready = threading.Event()
    lock = threading.Lock()

    def prepare(conn: sqlite3.Connection) -> None:
        from medici.store.db import init_schema

        init_schema(conn)
        try:
            from medici.listings.store import init_listings
        except ImportError:
            return
        init_listings(conn)

    @contextmanager
    def connect() -> Iterator[sqlite3.Connection]:
        from medici.store.db import connect as open_database

        database.parent.mkdir(parents=True, exist_ok=True)
        conn = open_database(database)
        try:
            with lock:
                if not ready.is_set():
                    prepare(conn)
                    ready.set()
            yield conn
        finally:
            conn.close()

    return connect


def _store() -> Any:
    from medici.listings import store
    from medici.listings.models import RawListing, listing_key

    names = (
        "add_listings list_live get_listing list_people set_guess_status save_draft get_draft"
        " save_facts get_facts"
    )
    functions = {name: getattr(store, name) for name in names.split()}
    return SimpleNamespace(**functions, RawListing=RawListing, listing_key=listing_key)


def _research() -> Callable[..., Any]:
    from medici.research.run import research_listing

    return research_listing


def _model_client() -> Any:
    from medici.model.config import client_from_env

    try:
        return client_from_env()
    except ModelError as error:
        # These messages name settings, never their values.
        raise ApiError(503, "model_not_set_up", f"The model is not set up: {error}.") from None


def _draft_email() -> Callable[[Posting, str, str, UserFacts], Any]:
    from medici.drafts import draft_email
    from medici.model.config import client_from_env  # noqa: F401  (checks that it exists)

    return lambda posting, name, role, facts: draft_email(
        posting, name, role, facts, _model_client()
    )


def _draft_resume() -> Callable[[UserFacts, str], ResumeDocument]:
    from medici.model.config import client_from_env  # noqa: F401  (checks that it exists)
    from medici.resume.prompt.generate import generate_resume

    return lambda facts, posting: generate_resume(facts, _model_client(), posting)


def _parse_posting() -> Callable[[str], Posting]:
    from medici.model.config import client_from_env
    from medici.posting.parser import parse_posting

    # A missing key raises ModelError here: the user is then asked for the fields instead.
    return lambda text: parse_posting(text, client_from_env())


def _resume() -> Any:
    from medici.resume.compile import CompileError, PageLimitError
    from medici.resume.edit import check_edits, document_from_edits, edited_pdf

    return SimpleNamespace(
        document_from_edits=document_from_edits,
        check_edits=check_edits,
        edited_pdf=edited_pdf,
        pdf_error=CompileError,
        page_limit_error=PageLimitError,
    )


def _opt_out() -> Callable[[Any, Any, str], None]:
    from medici.listings.store import forget_person
    from medici.optout.service import PersonKey, opt_out_person
    from medici.store.suppression import suppression_key_from_env

    def opt_out(conn: Any, person: Any, company: str) -> None:
        try:
            key = suppression_key_from_env()
        except RuntimeError as error:
            raise ApiError(503, "key_needed", f"{error}. Nobody was removed.") from None
        who = PersonKey(name=person.name, company=company, email=person.email)
        opt_out_person(conn, who, key=key)
        forget_person(conn, who)

    return opt_out


def _refresh() -> RefreshStage:
    raise ImportError("medici.refresh is not built yet")
