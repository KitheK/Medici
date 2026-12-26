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
        yield conn


def _answer(service: Any, conn: Any, profile: Any) -> Any:
    from medici.api.service import Answer
    from medici.profile.ready import ready
    from medici.profile.sections import shown

    keys, choice = service._stages.keys, service._stages.choice
    states = {}
    if keys is not None:
        exist = keys.has_opt_outs(conn)
        states = {name: keys.state(name, opt_outs_exist=exist).state for name in keys.names}
    return Answer(
        200,
        {
            "version": profile.version,
            **shown(profile.facts, profile.preferences),
            "ready": ready(profile.facts, states, choice.current() if choice else None),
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


def preview(service: Any, _body: Any) -> Any:
    """The user's facts as a PDF, just as entered. No model is asked."""
    from medici.api.service import Answer, _sentence
    from medici.profile.preview import FactsMissing, latex_is_missing, resume_of
    from medici.profile.store import load

    with _database(service) as conn:
        facts = load(conn).facts
    resume = service._stages.resume
    if resume is None:
        raise not_available("The resume preview")
    try:
        # Read back as an edited resume is, so the same limits on its length hold.
        doc = resume.document_from_edits(resume_of(facts).to_dict(complete=True))
        return Answer(200, pdf=resume.edited_pdf(doc, facts.contact, facts.tool_groups))
    except FactsMissing as error:
        message = "Your resume needs a little more before Medici can make it."
        raise ApiError(409, "facts_needed", message, problems=error.messages) from None
    except resume.page_limit_error as error:
        raise ApiError(422, "too_long", _sentence(error)) from None
    except resume.pdf_error as error:
        if latex_is_missing():
            raise ApiError(
                503,
                "no_latex",
                "Medici makes the PDF with LaTeX, and this computer has none. Install MiKTeX or"
                " TeX Live, then start Medici again.",
            ) from None
        raise ApiError(422, "pdf_failed", _sentence(error)) from None
    except ValueError as error:  # longer than any resume could be
        raise ApiError(422, "too_long", _sentence(error)) from None


def suggest(service: Any, body: Any) -> Any:
    """Clean a pasted resume, or sort one that is already clean. Stores and logs none of it."""
    from medici.api.service import Answer
    from medici.api.stages import _model_client
    from medici.profile.resume_text import MAX_TEXT, CannotClean, clean, is_name
    from medici.profile.store import load
    from medici.profile.suggest import suggest as sort

    with _database(service) as conn:  # closed before the model is asked, which can take a minute
        facts = load(conn).facts
    shape = {"text": str, "name": str, "send": bool}
    if (
        not isinstance(body, dict)
        or set(body) != set(shape)
        or any(type(body[key]) is not kind for key, kind in shape.items())
    ):
        raise ApiError(422, "invalid", "Send the text, the name and whether to send it on.")
    text, name = body["text"], body["name"].strip()
    if len(text) > MAX_TEXT:
        message = f"This is too long. Paste up to {MAX_TEXT:,} characters."
        raise ApiError(422, "invalid", message, {"text": message})
    if len(name) > 200:
        raise ApiError(422, "invalid", "This name is too long.", {"name": "This is too long"})
    contact = facts.contact if facts else None
    names = [one for one in (name, contact.name if contact else "") if is_name(one)]
    if not names:
        message = "Enter your name, so Medici can take it out of the text."
        raise ApiError(422, "invalid", message, {"name": message})
    try:
        cleaned = clean(text, names, contact)
    except CannotClean:
        raise ApiError(
            422,
            "not_cleaned",
            "Your details could not be taken out of this text, so it was not sent.",
        ) from None
    if not cleaned:
        message = "Paste the text of your resume."
        raise ApiError(422, "invalid", message, {"text": message})
    if not body["send"]:
        return Answer(200, {"will_send": cleaned})
    if cleaned != text:
        raise ApiError(
            422,
            "not_cleaned",
            "This is not the text you were shown, so it was not sent. Take your details out again.",
        )
    if service._stages.demo:
        raise ApiError(409, "demo", "This is the demo: it asks no service, so nothing was sent.")
    client = _model_client()
    with service._busy.job("suggest", 0):
        suggestions, dropped = sort(text, client)
    return Answer(200, {"suggestions": suggestions, "dropped": dropped})
