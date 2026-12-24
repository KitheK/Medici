"""The profile, section by section (E15-5, E15-8, E15-9). The answers are agreed in
docs/frontend-plan.md."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from medici.api.schemas import ApiError, not_available

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/profile", "get_profile"),
    ("PUT", "/api/profile/{name}", "save_section"),
    ("GET", "/api/profile/preview.pdf", "preview"),
    ("POST", "/api/profile/suggest", "suggest"),
)


@contextmanager
def _database(service: Any) -> Iterator[Any]:
    with service._stages.connect() as conn:
        if conn is None:  # the demo keeps its facts in memory, with no database
            raise not_available("The new profile")
        yield conn


def _answer(service: Any, conn: Any, profile: Any) -> Any:
    from medici.api.service import Answer
    from medici.profile.ready import ready
    from medici.profile.sections import shown

    keys = service._stages.keys
    states = {"anthropic": "not_set", "opt_outs": "not_set"}
    if keys is not None:
        exist = keys.has_opt_outs(conn)
        states = {name: keys.state(name, opt_outs_exist=exist).state for name in states}
    return Answer(
        200,
        {
            "version": profile.version,
            **shown(profile.facts, profile.preferences),
            "ready": ready(profile.facts, states),
        },
    )


def get_profile(service: Any, _body: Any) -> Any:
    with _database(service) as conn:
        from medici.profile.store import load

        return _answer(service, conn, load(conn))


def save_section(service: Any, name: str, body: Any) -> Any:
    with _database(service) as conn:
        from medici.profile.sections import NAMES, SectionRefused
        from medici.profile.store import ChangedElsewhere
        from medici.profile.store import save_section as save

        if name not in NAMES:
            raise ApiError(404, "not_found", "The profile has no section with this name.")
        if not isinstance(body, dict) or set(body) != {"version", "value"}:
            raise ApiError(422, "invalid", "Send the version and the value, and nothing else.")
        if type(body["version"]) is not int:
            message = "The version must be a whole number."
            raise ApiError(422, "invalid", message, {"version": message})
        try:
            saved = save(conn, name, body["value"], version=body["version"])
        except ChangedElsewhere:
            raise ApiError(
                409,
                "changed_elsewhere",
                "Your profile was changed somewhere else after this page read it. Nothing was"
                " saved here.",
            ) from None
        except SectionRefused as error:
            message = "Some of this needs fixing. Nothing was saved."
            raise ApiError(422, "invalid", message, error.fields) from None
        return _answer(service, conn, saved)


def preview(_service: Any, _body: Any) -> Any:
    raise not_available("The resume preview")


def suggest(_service: Any, _body: Any) -> Any:
    raise not_available("Filling the profile from a resume")
