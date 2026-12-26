"""Write an email and a resume for a role, into Medici. Nothing is sent."""

from __future__ import annotations

from typing import Any

from medici.drafts import NAME_PLACEHOLDER, DraftRejectedError, draft_email
from medici.drafts.email import SIGN_OFF
from medici.listings import store
from medici.listings.models import DraftKind, Listing
from medici.posting.models import Posting
from medici.profile.store import load as load_profile
from medici.resume import relevance
from medici.resume.prompt.generate import generate_resume
from medici.resume.schema.facts import ResumeDocument, UserFacts
from medici.resume.schema.validate import ValidationError
from medici.tools.base import ROLE_ID, Call, NeedsConfirmation, Tool, ToolProblem, number, schema
from medici.tools.registry import Session, tool
from medici.tools.view import View

YOUR_NAME = "[your name]"
_FACTS_NEEDED = "Drafts use only the user's own facts. They can add some in their Medici profile."
_REJECTED = (
    "The draft broke one of Medici's rules twice, so it was not kept. Try again, or the user can "
    "write their own in Medici."
)
_WHERE = "the role's page in Medici, under Drafts"
_NOTHING_SENT = "Saved as a draft in Medici, for the user to edit. Nothing was sent."


def tools(session: Session) -> list[Tool]:
    return [
        tool(
            session,
            write_email,
            name="draft_email",
            title="Draft an email",
            description="Write a first email to one person found for a role, from the user's own "
            "facts, and save it as a draft in Medici. Asks the user before it replaces a draft. "
            f'It ends with "{YOUR_NAME}". Nothing is sent: the user does that themselves.',
            input_schema=schema(
                {"role_id": ROLE_ID, "person_id": number("The person's number, from open_role.")}
            ),
            effects=("spend", "save", "replace"),
        ),
        tool(
            session,
            make_resume,
            name="make_resume",
            title="Make a resume",
            description="Write a resume for a role from the user's own facts, and save it as a "
            "draft in Medici. Asks the user before it replaces one. The heading with their name "
            "and contact details is left out here; the web app adds it and makes the PDF.",
            input_schema=schema({"role_id": ROLE_ID}),
            effects=("spend", "save", "replace"),
        ),
    ]


# --- email -------------------------------------------------------------------------------------


def write_email(session: Session, call: Call) -> dict[str, Any] | NeedsConfirmation:
    role_id, person_id = call.arguments["role_id"], call.arguments["person_id"]
    with session.view() as view:
        listing = view.listing(role_id)
        person = view.person(listing, person_id)
        facts = _facts(view)
        session.require_budget()
        before = _saved(view, listing, "email")
        if question := _replacing(call, view, listing, "email", before):
            return question
        sign_off = load_profile(view.conn).preferences.get("sign_off", "")
    raw = listing.raw
    posting = Posting(raw.company, raw.company_domain, raw.title, raw.description, None)
    try:
        draft = draft_email(
            posting, person.name, person.role_text, facts, session.model(), sign_off=sign_off
        )
    except DraftRejectedError:  # a ValueError too; its problems quote the draft
        raise ToolProblem(_REJECTED) from None
    except ValueError:
        raise ToolProblem(
            "An email cannot be written to this person: their name, or the role, is not clear "
            "enough. The user can write their own in Medici."
        ) from None
    content = {"subject": draft.subject, "body": draft.body, "person_id": person_id}
    with session.view() as view, store.write(view.conn):
        listing = view.listing(role_id)
        view.person(listing, person_id)  # they may have opted out while it was written
        _facts(view)  # and the user may have deleted their facts
        question = _save(call, view, listing, "email", content, before)
        if question:
            return question
        ending = f"\n\n{sign_off or SIGN_OFF}\n"
        ending += (facts.contact and facts.contact.name) or NAME_PLACEHOLDER
        greeting, _, message = draft.body.removesuffix(ending).partition("\n\n")
        if not draft.body.endswith(ending):  # then the user's own ending cannot be taken off
            message = "(Read the draft in Medici.)"
        # The greeting is the other person's name, which can share a part with the user's.
        body = f"{view.own.public(greeting)}\n\n{view.own.mine(message)}\n\n{SIGN_OFF}\n{YOUR_NAME}"
        return {
            "status": "saved",
            "role_id": role_id,
            "person_id": person_id,
            "email": {"subject": view.own.mine(draft.subject), "body": body},
            "note": f"{_NOTHING_SENT} The user's own name and sign-off are in that draft, "
            "and are left out here.",
            "spending": session.spending(),
        }


# --- resume ------------------------------------------------------------------------------------


def make_resume(session: Session, call: Call) -> dict[str, Any] | NeedsConfirmation:
    role_id = call.arguments["role_id"]
    with session.view() as view:
        listing = view.listing(role_id)
        facts = _facts(view)
        session.require_budget()
        before = _saved(view, listing, "resume")
        if question := _replacing(call, view, listing, "resume", before):
            return question
    raw = listing.raw
    posting = "\n".join(filter(None, (raw.title, raw.company, raw.description)))
    try:
        document = generate_resume(facts, session.model(), posting)
    except ValidationError:  # its problems quote the draft
        raise ToolProblem(_REJECTED) from None
    with session.view() as view, store.write(view.conn):
        listing = view.listing(role_id)
        _facts(view)  # the user may have deleted them while it was written
        content = editable(document)
        question = _save(call, view, listing, "resume", content, before)
        if question:
            return question
        shown = _cleaned(content, view)
        return {
            "status": "saved",
            "role_id": role_id,
            "resume": shown,
            "text": as_text(shown),
            "note": f"{_NOTHING_SENT} The heading, links and other contact details are left out "
            "here. The PDF is made on the role's page in Medici.",
            "spending": session.spending(),
        }


# Each section's fields, as the web app's editor keeps them: text, then lists of text.
_SECTIONS = {
    "education": (("school", "degree", "dates", "location"), ("awards", "courses")),
    "experience": (("employer", "title", "dates", "location"), ("bullets",)),
    "projects": (("name", "dates", "link"), ("tools", "bullets")),
}
_LISTS = ("skills", "certificates", "spoken_languages")


def editable(document: ResumeDocument) -> dict[str, Any]:
    """The resume as the web app stores it, with every field there."""
    given = document.to_dict(complete=True)
    return {
        section: [
            {key: entry.get(key) or "" for key in texts}
            | {key: list(entry.get(key) or ()) for key in lists}
            for entry in given.get(section, ())
        ]
        for section, (texts, lists) in _SECTIONS.items()
    } | {key: list(given.get(key) or ()) for key in _LISTS}


def _cleaned(content: dict[str, Any], view: View) -> dict[str, Any]:
    """Without project links, and with the user's details taken out of every text."""

    def clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: clean(item) for key, item in value.items() if key != "link"}
        if isinstance(value, list):
            return [clean(item) for item in value]
        return view.own.resume(value) if value else value

    return clean(content)


def as_text(resume: dict[str, Any]) -> str:
    """The resume as plain text, in the order of the PDF."""
    lines: list[str] = []

    def section(title: str, body: list[str]) -> None:
        if body:
            lines.extend([*([""] if lines else []), title.upper(), *body])

    def entries(name: str, heads: tuple[str, ...], named: tuple[str, ...]) -> list[str]:
        out = []
        for entry in resume[name]:
            out.append(", ".join(filter(None, (entry[key] for key in heads))))
            out += [f"{key.capitalize()}: {', '.join(entry[key])}" for key in named if entry[key]]
            out += [f"- {point}" for point in entry.get("bullets", ())]
        return out

    section("Education", entries("education", _SECTIONS["education"][0], ("awards", "courses")))
    section("Experience", entries("experience", _SECTIONS["experience"][0], ()))
    section("Projects", entries("projects", ("name", "dates"), ("tools",)))
    for key in _LISTS:
        section(key.replace("_", " "), [", ".join(resume[key])] if resume[key] else [])
    return "\n".join(lines)


# --- both --------------------------------------------------------------------------------------


def _facts(view: View) -> UserFacts:
    if view.facts is None or not relevance.has_facts(view.facts):
        raise ToolProblem(_FACTS_NEEDED)
    return view.facts


def _saved(view: View, listing: Listing, kind: DraftKind) -> dict[str, Any] | None:
    return store.get_draft(view.conn, listing.id, kind, now=view.now)


def _replacing(
    call: Call, view: View, listing: Listing, kind: DraftKind, saved: dict[str, Any] | None
) -> NeedsConfirmation | None:
    if saved is None:
        return None
    question = (
        f"Write a new {kind} for {view.named(listing)}? This replaces the {kind} draft you have "
        "for this role, with any changes you made to it. The old one cannot be brought back."
    )
    return call.ask(question, _WHERE, saved)


def _save(
    call: Call,
    view: View,
    listing: Listing,
    kind: DraftKind,
    content: dict[str, Any],
    before: dict[str, Any] | None,
) -> NeedsConfirmation | None:
    """Save the draft, unless the one there is not the one the user agreed to replace.

    The caller holds the write lock, so nothing can change between the look and the save.
    """
    now = _saved(view, listing, kind)
    if now != before and (question := _replacing(call, view, listing, kind, now)):
        return question
    store.save_draft(view.conn, listing.id, kind, content, now=view.now)
    return None
