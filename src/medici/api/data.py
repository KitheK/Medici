"""What Medici holds about the user: counts, download and delete (E15-8). The answers are
agreed in docs/frontend-plan.md."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from medici.api.schemas import ApiError, not_available

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/data", "summary"),
    ("GET", "/api/data/export", "export"),
    ("POST", "/api/data/delete", "delete"),
)
_KEYS = {"anthropic": "the Anthropic key", "logos": "the Logo.dev key"}  # never the opt-out key


@contextmanager
def _database(service: Any) -> Iterator[Any]:
    with service._stages.connect() as conn:
        if conn is None:  # the demo keeps its facts in memory, with no database
            raise not_available("Your data")
        yield conn


def _has_files(service: Any) -> bool:
    """The demo has no key store. It must not count or delete the user's real keys and logos."""
    return service._stages.keys is not None


def summary(service: Any, _body: Any) -> Any:
    from medici.api.service import Answer
    from medici.profile.data import counts
    from medici.settings import keys

    with _database(service) as conn:
        found = counts(conn, now=service._clock())
    held = sum(map(keys.is_kept, keys.NAMES)) if _has_files(service) else 0
    return Answer(200, {**found, "keys": held})


def export(service: Any, _body: Any) -> Any:
    from medici.api.service import Answer
    from medici.profile.data import export as export_from

    with _database(service) as conn:
        return Answer(200, export_from(conn, now=service._clock()))


def delete(service: Any, body: Any) -> Any:
    from medici.api.service import Answer
    from medici.profile.data import delete_everything, delete_facts

    with _database(service) as conn:
        if body not in ({"what": "facts"}, {"what": "everything"}):
            raise ApiError(422, "invalid", "Say what to delete: facts or everything.")
        everything = body["what"] == "everything"
        try:
            if everything:
                with _no_draft_being_written(service):
                    delete_everything(conn)
            else:
                delete_facts(conn)
        except sqlite3.Error:  # the one transaction was undone
            message = "Medici could not change its database, so nothing was deleted. Try again."
            raise ApiError(500, "not_deleted", message) from None
    left = _delete_files(service) if everything and _has_files(service) else []
    if left:
        raise ApiError(
            500,
            "partly_deleted",
            "Your facts, preferences, drafts and saved people were deleted. Medici could not"
            f" delete {' or '.join(left)}. Close other programs that may be using Medici's"
            " files, then delete everything again.",
        )
    return Answer(200, {"deleted": True})


@contextmanager
def _no_draft_being_written(service: Any) -> Iterator[None]:
    """A draft being written now was given the facts, and would be saved after the delete.

    None can start while this holds the lock.
    """
    busy = service._busy
    with busy._lock:
        if any(kind in ("email", "resume") for kind, _ in busy._running):
            raise ApiError(
                409,
                "busy",
                "Medici is still writing a draft, so nothing was deleted. Try again when it is"
                " done.",
            )
        yield


def _delete_files(service: Any) -> list[str]:
    """Delete the keys and logos kept on this computer. Returns what could not be deleted."""
    from medici.api.logos import _logos_for

    keys = service._stages.keys
    left = []
    for name, words in _KEYS.items():
        try:
            keys.delete(name)
        except keys.store_error:
            left.append(words)
    try:
        if _logos_for(service).clear():
            left.append("some company logos")
    except OSError:
        left.append("the company logos")
    except RuntimeError:
        pass  # there is no folder to keep logos in
    return left
