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
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Protocol, TypeVar

from medici.api.schemas import ApiError
from medici.model.client import ModelError
from medici.posting.models import Posting
from medici.resume.schema.facts import ResumeDocument, UserFacts

T = TypeVar("T")
NAME_PLACEHOLDER = "[Your name]"  # as in medici.drafts


class DraftRejected(Exception):
    """A drafts stage gave up. `problems` are for the user to read; they are never logged."""

    def __init__(self, problems: tuple[str, ...]) -> None:
        super().__init__("draft rejected")
        self.problems = problems


class RefreshStage(Protocol):
    def run_if_due(self, conn: Any, *, now: datetime) -> dict[str, Any] | None:
        """Make up a missed run. Checks and runs under the run's lock; None when nothing ran."""
        ...

    def last_run(self, conn: Any) -> datetime | None: ...

    def run(self, conn: Any, *, now: datetime) -> dict[str, Any]:
        """Return {"added": int, "removed": int, "failed": [source names]}."""
        ...


class SavedStage(Protocol):
    """The user's saved people. Only a click on Save reaches ``save``."""

    def save(self, conn: Any, person: Any, company: str, *, now: datetime) -> Any: ...

    def list(self, conn: Any, *, now: datetime) -> list[tuple[Any, datetime | None]]:
        """Each saved contact, and since when its page is gone (None while it is there)."""
        ...

    def delete(self, conn: Any, contact_id: int) -> bool: ...

    def delete_all(self, conn: Any) -> int: ...

    def export(self, conn: Any, *, now: datetime) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Stages:
    connect: Callable[[], AbstractContextManager[Any]]
    # The functions of `medici.listings.store`, plus `RawListing` and `listing_key`.
    store: Any | None = None
    research: Callable[..., Any] | None = None  # (conn, listing_id, *, now)
    # (posting, their name, their role, facts, *, sign_off): how the user ends an email, or ""
    draft_email: Callable[..., Any] | None = None
    draft_resume: Callable[[UserFacts, str], ResumeDocument] | None = None
    # document_from_edits, check_edits, edited_pdf, and the errors edited_pdf raises
    resume: Any | None = None
    refresh: RefreshStage | None = None
    opt_out: Callable[[Any, Any, str], None] | None = None  # (conn, person, company)
    # (conn, name, company, email or None): someone who asked to be left out
    opt_out_request: Callable[[Any, str, str, str | None], None] | None = None
    saved: SavedStage | None = None
    parse_posting: Callable[[str], Posting] | None = None
    # `medici.settings.keys`, plus has_opt_outs(conn). The demo has its own, which holds nothing.
    keys: Any | None = None
    # `medici.settings.choice`: who writes and who searches. The demo has its own, in memory.
    choice: Any | None = None
    # The functions of `medici.profile.data`: count, download and delete what is the user's.
    data: Any | None = None
    # Everything is invented: ask nobody, and touch no real key or file.
    demo: bool = False
    name_placeholder: str = NAME_PLACEHOLDER


def load_stages(database: Path) -> Stages:
    """Everything real that is installed, on the user's own database."""
    try:
        from medici.drafts import NAME_PLACEHOLDER as placeholder
    except ImportError:
        placeholder = NAME_PLACEHOLDER
    return Stages(
        name_placeholder=placeholder,
        connect=_connector(database),
        store=_optional(_store),
        research=_optional(_research),
        draft_email=_optional(_draft_email),
        draft_resume=_optional(_draft_resume),
        resume=_optional(_resume),
        refresh=_optional(_refresh),
        opt_out=_optional(_opt_out),
        opt_out_request=_optional(_opt_out_request),
        saved=_optional(_saved),
        parse_posting=_optional(_parse_posting),
        keys=_optional(_keys),
        choice=_optional(_choice),
        data=_optional(_data),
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
        " get_facts"
    )
    functions = {name: getattr(store, name) for name in names.split()}
    return SimpleNamespace(**functions, RawListing=RawListing, listing_key=listing_key)


def _research() -> Callable[..., Any]:
    from medici.discovery.choose import search_from_env
    from medici.listings.store import list_people
    from medici.model.config import client_from_env
    from medici.research.run import (
        ADD_SEARCH,
        NoWebSearchError,
        WebSearchError,
        research_listing,
    )
    from medici.settings import choice
    from medici.store.suppression import suppression_key_from_env

    def research(conn: Any, listing_id: int, *, now: datetime) -> Any:
        # Every setting research reads is checked first, so one message names all that is missing.
        problems: list[_Problem] = []
        for read in (client_from_env, search_from_env, suppression_key_from_env):
            try:
                read()
            except ModelError as error:
                problems.append(_model_problem(error, searching=read is search_from_env))
            except RuntimeError as error:
                problems.append(_opt_out_problem(conn, error))
        if problems:
            message = f"Finding contacts is not set up. {_fix(problems)} Nothing was looked up."
            raise ApiError(503, "not_set_up", message, _places(problems))
        searches = choice.current().search is not None
        had_people = bool(list_people(conn, listing_id, now=now))
        try:
            people = research_listing(conn, listing_id, now=now)
        except NoWebSearchError as error:
            raise ApiError(409, "no_web_search", str(error)) from None
        except WebSearchError as error:
            message = f"The web search gave nothing Medici can use: {error}. Nothing was changed."
            raise ApiError(502, "search_failed", message) from None
        if not (people or had_people or searches):
            message = (
                "The company's own site names nobody for this role, or Medici could not read it."
                f" {ADD_SEARCH}"
            )
            raise ApiError(409, "no_web_search", message)
        return people

    return research


@dataclass(frozen=True, slots=True)
class _Problem:
    """What is not set up: something to do under Keys in the profile, or a terminal setting."""

    text: str
    in_app: bool
    where: str = ""  # the card or field on the Keys page that puts it right


def _model_problem(error: ModelError, *, searching: bool = False) -> _Problem:
    """What the provider chosen for writing, or for searching, still needs."""
    from medici.model.providers import IN_APP, PROVIDERS
    from medici.settings import choice, keys

    chosen = choice.current()
    name = chosen.search if searching else chosen.writing
    if name in IN_APP and not (searching and PROVIDERS[name].search is None):
        provider = PROVIDERS[name]
        if provider.agreement and name not in chosen.agreed:
            return _Problem(f"accept the note on {provider.label}", in_app=True, where="writing")
        if not keys.current(name):
            return _Problem(f"add your {provider.label} key", in_app=True, where=name)
    return _Problem(str(error), in_app=False)  # names a setting, never its value


def _opt_out_problem(conn: Any, error: RuntimeError) -> _Problem:
    from medici.settings import keys
    from medici.store.suppression import has_suppressions

    if keys.in_terminal(keys.OPT_OUTS):
        return _Problem(str(error), in_app=False)
    if keys.state(keys.OPT_OUTS, opt_outs_exist=has_suppressions(conn)).state == "lost":
        return _Problem("see how to put the lost opt-out key back", in_app=True, where="opt_outs")
    return _Problem("create the opt-out key", in_app=True, where="opt_outs")


def _fix(problems: list[_Problem]) -> str:
    """What to do about all of them, each said once."""
    here = list(dict.fromkeys(problem.text for problem in problems if problem.in_app))
    there = list(dict.fromkeys(problem.text for problem in problems if not problem.in_app))
    parts = [f"Under Keys in your profile, {' and '.join(here)}."] if here else []
    if there:
        parts.append(f"{'; '.join(there)}. Set this where you start Medici, then start it again.")
    return " ".join(parts)


def _places(problems: list[_Problem]) -> dict[str, str]:
    """Where on the Keys page each is put right, so the page can link to it."""
    return {one.where: f"{one.text[0].upper()}{one.text[1:]}" for one in problems if one.where}


def _key_needed(conn: Any, error: RuntimeError, result: str) -> ApiError:
    problems = [_opt_out_problem(conn, error)]
    return ApiError(503, "key_needed", f"{_fix(problems)} {result}", _places(problems))


def _model_client() -> Any:
    from medici.model.config import client_from_env

    try:
        return client_from_env()
    except ModelError as error:
        problems = [_model_problem(error)]
        message = f"The model is not set up. {_fix(problems)}"
        raise ApiError(503, "model_not_set_up", message, _places(problems)) from None


def _draft_email() -> Callable[..., Any]:
    from medici.drafts import DraftRejectedError, draft_email
    from medici.model.config import client_from_env  # noqa: F401  (checks that it exists)

    def write(
        posting: Posting, name: str, role: str, facts: UserFacts, *, sign_off: str = ""
    ) -> Any:
        try:
            return draft_email(posting, name, role, facts, _model_client(), sign_off=sign_off)
        except DraftRejectedError as error:  # a ValueError too, so it comes first
            raise DraftRejected(tuple(error.problems)) from None
        except ValueError as error:
            # Written for the user: no facts yet, or a name that cannot be greeted.
            raise ApiError(422, "cannot_draft", f"{str(error).capitalize()}.") from None

    return write


def _draft_resume() -> Callable[[UserFacts, str], ResumeDocument]:
    from medici.model.config import client_from_env  # noqa: F401  (checks that it exists)
    from medici.resume.prompt.generate import generate_resume

    return lambda facts, posting: generate_resume(facts, _model_client(), posting)


def _parse_posting() -> Callable[[str], Posting]:
    from medici.model.config import client_from_env
    from medici.posting.parser import parse_posting

    # A missing key raises ModelError here: the user is then asked for the fields instead.
    return lambda text: parse_posting(text, client_from_env())


def _data() -> Any:
    from medici.profile import data

    return data


def _keys() -> Any:
    from medici.settings import choice, keys
    from medici.store.suppression import has_suppressions

    return SimpleNamespace(
        names=keys.NAMES,
        is_kept=keys.is_kept,
        state=keys.state,
        save=keys.save,
        create=keys.create,
        delete=keys.delete,
        test=keys.test,
        forget_choice=choice.forget,
        forget_retired=keys.forget_retired,
        has_opt_outs=has_suppressions,
        refused=keys.KeyRefused,
        store_error=keys.KeyStoreError,
    )


def _choice() -> Any:
    from medici.settings import choice

    return SimpleNamespace(
        current=choice.current,
        save=choice.save,
        refused=choice.ChoiceRefused,
        store_error=choice.KeyStoreError,
    )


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
            raise _key_needed(conn, error, "Nobody was removed.") from None
        who = PersonKey(name=person.name, company=company, email=person.email)
        opt_out_person(conn, who, key=key)
        forget_person(conn, who)

    return opt_out


def _opt_out_request() -> Callable[[Any, str, str, str | None], None]:
    from medici.optout.service import PersonKey, canonicalize_identifier, opt_out_person
    from medici.store.suppression import suppression_key_from_env

    def opt_out_request(conn: Any, name: str, company: str, email: str | None) -> None:
        try:
            key = suppression_key_from_env()
        except RuntimeError as error:
            raise _key_needed(conn, error, "Nothing was recorded.") from None
        # Name and company are what research checks first; the email catches a later guess.
        # Records the keyed hashes and removes the person from every listing, as Remove does.
        address = canonicalize_identifier(email) if email else None
        opt_out_person(conn, PersonKey(name=name, company=company, email=address), key=key)

    return opt_out_request


def _saved() -> SavedStage:
    from medici.network import LOCAL_OWNER, save, verify
    from medici.store.contacts import SuppressedContactError
    from medici.store.expiry import delete_expired
    from medici.store.suppression import suppression_key_from_env

    class Saved:
        def save(self, conn: Any, person: Any, company: str, *, now: datetime) -> Any:
            try:
                key = suppression_key_from_env()
            except RuntimeError as error:
                raise _key_needed(conn, error, "Nobody was saved.") from None
            click = save.SaveClick(LOCAL_OWNER, company, person, now)
            try:
                return save.save_on_click(conn, click, key=key)
            except SuppressedContactError:
                raise ApiError(
                    409, "opted_out", "This person asked to be left out, so they were not saved."
                ) from None

        def list(self, conn: Any, *, now: datetime) -> list[tuple[Any, datetime | None]]:
            # Asked first: a delete takes the write lock even when there is nothing to delete.
            cutoff = now.astimezone(UTC).isoformat()
            if conn.execute("SELECT 1 FROM contacts WHERE expires_at <= ?", (cutoff,)).fetchone():
                delete_expired(conn, now=now)
            stale = verify.stale_marks(conn, owner_id=LOCAL_OWNER)
            rows = save.list_saved(conn, owner_id=LOCAL_OWNER, now=now)
            return [(contact, stale.get(contact.id)) for contact in rows]

        def delete(self, conn: Any, contact_id: int) -> bool:
            return save.delete_saved(conn, owner_id=LOCAL_OWNER, contact_id=contact_id)

        def delete_all(self, conn: Any) -> int:
            return save.delete_all_saved(conn, owner_id=LOCAL_OWNER)

        def export(self, conn: Any, *, now: datetime) -> dict[str, Any]:
            return save.export_saved(conn, owner_id=LOCAL_OWNER, now=now)

    return Saved()


def _refresh() -> RefreshStage:
    from medici.refresh.__main__ import real_sources
    from medici.refresh.run import RefreshReport, RefreshRunning, refresh, refresh_if_due

    def summary(report: RefreshReport) -> dict[str, Any]:
        return {
            "added": sum(source.added for source in report.sources),
            "removed": report.removed,
            "failed": [source.name for source in report.sources if source.error],
        }

    class Refresh:
        def run_if_due(self, conn: Any, *, now: datetime) -> dict[str, Any] | None:
            try:
                report = refresh_if_due(conn, real_sources(conn, now), now=now)
            except RefreshRunning:  # the start-up task is running it; its listings will show
                return None
            return None if report is None else summary(report)

        def last_run(self, conn: Any) -> datetime | None:
            try:
                row = conn.execute("SELECT last_success FROM refresh_state").fetchone()
            except sqlite3.OperationalError:  # no refresh has run on this database yet
                return None
            return None if row is None else datetime.fromisoformat(row[0])

        def run(self, conn: Any, *, now: datetime) -> dict[str, Any]:
            try:
                return summary(refresh(conn, real_sources(conn, now), now=now))
            except RefreshRunning:  # the daily task is running it; its listings will show
                return {"added": 0, "removed": 0, "failed": []}

    return Refresh()
