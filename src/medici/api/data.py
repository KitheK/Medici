"""What Medici holds about the user: counts, download and delete (E15-8). The answers are
agreed in docs/frontend-plan.md."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from medici.api.schemas import ApiError, not_available
from medici.model.providers import IN_APP, PROVIDERS

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/data", "summary"),
    ("GET", "/api/data/export", "export"),
    ("POST", "/api/data/delete", "delete"),
)
# Never the opt-out key.
_KEYS = {name: f"the {PROVIDERS[name].label} key" for name in IN_APP}


def _data(service: Any) -> Any:
    if service._stages.data is None:
        raise not_available("Your data")
    return service._stages.data


def summary(service: Any, _body: Any) -> Any:
    from medici.api.service import Answer

    with service._stages.connect() as conn:
        found = _data(service).counts(conn, now=service._clock())
    keys = service._stages.keys
    held = 0 if keys is None else sum(map(keys.is_kept, keys.names))
    return Answer(200, {**found, "keys": held})


def export(service: Any, _body: Any) -> Any:
    from medici.api.service import Answer

    with service._stages.connect() as conn:
        return Answer(200, _data(service).export(conn, now=service._clock()))


def delete(service: Any, body: Any) -> Any:
    from medici.api.service import Answer

    data = _data(service)
    with service._stages.connect() as conn:
        if body not in ({"what": "facts"}, {"what": "everything"}):
            raise ApiError(422, "invalid", "Say what to delete: facts or everything.")
        everything = body["what"] == "everything"
        try:
            if everything:
                with _no_draft_being_written(service):
                    data.delete_everything(conn)
            else:
                data.delete_facts(conn)
        except sqlite3.Error:  # the one transaction was undone
            message = "Medici could not change its database, so nothing was deleted. Try again."
            raise ApiError(500, "not_deleted", message) from None
    left = _delete_files(service) if everything and service._stages.keys is not None else []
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
        keys.forget_retired()
    except keys.store_error:
        left.append("an old key")
    try:
        keys.forget_choice()
    except keys.store_error:
        left.append("the choice of provider")
    try:
        if _logos_for(service).clear():
            left.append("some company logos")
    except OSError:
        left.append("the company logos")
    except RuntimeError:
        pass  # there is no folder to keep logos in, or this is the demo
    return left
