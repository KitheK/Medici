"""Turn API requests into calls on the stages. Knows nothing about sockets or files."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from medici.api import data, keys, logos, profile, schemas
from medici.api.refresher import Refresher
from medici.api.schemas import ApiError, not_available
from medici.api.stages import DraftRejected, SavedStage, Stages
from medici.api.warnings import resume_warnings
from medici.model.client import ModelError
from medici.network.save import person_key
from medici.posting.models import Posting
from medici.resume.schema.facts import UserFacts
from medici.resume.schema.validate import ValidationError
from medici.store.identity import has_words

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/listings", "list_listings"),
    ("POST", "/api/listings", "add_listing"),
    ("GET", "/api/listings/{id}", "get_listing"),
    ("POST", "/api/listings/{id}/research", "research"),
    ("POST", "/api/listings/{id}/drafts/email", "create_email"),
    ("PUT", "/api/listings/{id}/drafts/email", "save_email"),
    ("POST", "/api/listings/{id}/drafts/resume", "create_resume"),
    ("PUT", "/api/listings/{id}/drafts/resume", "save_resume"),
    ("GET", "/api/listings/{id}/resume.pdf", "resume_pdf"),
    ("POST", "/api/people/{id}/guess", "mark_guess"),
    ("POST", "/api/people/{id}/opt-out", "opt_out"),
    ("POST", "/api/people/{id}/save", "save_person"),
    ("POST", "/api/opt-out", "opt_out_request"),
    ("GET", "/api/saved", "list_saved"),
    ("GET", "/api/saved/export", "export_saved"),
    ("POST", "/api/saved/{id}/delete", "delete_saved"),
    ("POST", "/api/saved/delete-all", "delete_all_saved"),
    ("GET", "/api/facts", "get_facts"),
    ("PUT", "/api/facts", "save_facts"),
    ("GET", "/api/refresh", "refresh_state"),
    ("POST", "/api/refresh", "refresh_now"),
)


def _pattern(address: str) -> re.Pattern[str]:
    shape = address.replace(".", r"\.")
    return re.compile(
        shape.replace("{id}", r"(?P<id>[0-9]{1,15})").replace("{name}", r"(?P<name>[a-z_]{1,30})")
    )


# Parts with a file of their own. Each lists its ROUTES; its functions take the service, the id or
# name in the address if there is one, and the body.
_COMPILED = [
    (method, _pattern(address), name, part)
    for part in (None, logos, keys, profile, data)
    for method, address, name in (ROUTES if part is None else part.ROUTES)
]


@dataclass(frozen=True, slots=True)
class Answer:
    status: int
    data: Any = None
    pdf: bytes | None = None
    image: tuple[str, bytes] | None = None  # its type and content


@dataclass(frozen=True, slots=True)
class Route:
    name: str
    item: int | str | None
    part: Any = None  # the module that answers, or None for Service itself


def find_route(method: str, path: str) -> Route:
    known = False
    for route_method, pattern, name, part in _COMPILED:
        match = pattern.fullmatch(path)
        if match is None:
            continue
        known = True
        if route_method == method:
            found = match.groupdict()
            item = int(found["id"]) if "id" in found else found.get("name")
            return Route(name, item, part)
    if known:
        raise ApiError(405, "method", "That is not possible here.")
    raise ApiError(404, "not_found", "There is nothing at this address.")


class _Busy:
    """Refuse a second slow job of the same kind for the same listing."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: set[tuple[str, int]] = set()

    def running(self, kind: str, item_id: int) -> bool:
        with self._lock:
            return (kind, item_id) in self._running

    @contextmanager
    def job(self, kind: str, item_id: int) -> Iterator[None]:
        with self._lock:
            if (kind, item_id) in self._running:
                raise ApiError(409, "already_running", "This is already running.")
            self._running.add((kind, item_id))
        try:
            yield
        finally:
            with self._lock:
                self._running.discard((kind, item_id))


class Service:
    def __init__(
        self, stages: Stages, *, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._stages = stages
        self._clock = clock
        self._busy = _Busy()
        self.refresher = Refresher(stages, clock)

    def handle(self, route: Route, body: Any) -> Answer:
        args = (body,) if route.item is None else (route.item, body)
        try:
            if route.part is not None:
                return getattr(route.part, route.name)(self, *args)
            return getattr(self, f"_{route.name}")(*args)
        except ModelError:
            raise ApiError(
                502, "model_failed", "The model did not give a usable answer. Try again."
            ) from None
        except DraftRejected as error:
            # The problems describe the draft; they are shown, never logged.
            raise ApiError(
                422,
                "draft_rejected",
                "The draft broke a rule twice, so it was not kept. Try again or write your own.",
                problems=list(error.problems),
            ) from None
        except ValidationError:
            raise ApiError(
                502, "draft_rejected", "The draft included something not in your facts. Try again."
            ) from None

    # --- helpers ---------------------------------------------------------------------------

    @property
    def _store(self) -> Any:
        if self._stages.store is None:
            raise not_available("The listing store")
        return self._stages.store

    def _live(self, conn: Any, listing_id: int) -> Any:
        listing = self._store.get_listing(conn, listing_id, now=self._clock())
        if listing is None:
            raise ApiError(404, "not_found", "This listing has been removed.")
        return listing

    def _people(self, conn: Any, listing_id: int) -> list[Any]:
        return self._store.list_people(conn, listing_id, now=self._clock())

    def _find_person(self, conn: Any, person_id: int) -> tuple[Any, Any]:
        for listing in self._store.list_live(conn, now=self._clock()):
            for person in self._people(conn, listing.id):
                if person.id == person_id:
                    return listing, person
        raise ApiError(404, "not_found", "This person has been removed.")

    def _facts(self, conn: Any) -> UserFacts:
        facts = self._store.get_facts(conn)
        if facts is None:
            raise ApiError(409, "facts_needed", "Add your own facts first. Drafts use only those.")
        return facts

    def _refuse_overwrite(self, conn: Any, listing_id: int, kind: str, body: Any) -> None:
        replace = isinstance(body, dict) and body.get("replace") is True
        if not replace and self._store.get_draft(conn, listing_id, kind) is not None:
            raise ApiError(409, "draft_exists", "There is already a draft for this listing.")

    def _detail(self, conn: Any, listing: Any) -> dict[str, Any]:
        people = sorted(
            self._people(conn, listing.id), key=lambda person: person.label != "recruiter"
        )
        return {
            "listing": schemas.listing_payload(
                listing, now=self._clock(), contact_count=len(people), detail=True
            ),
            "people": self._cards(conn, listing, people),
            "drafts": {kind: self._draft(conn, listing.id, kind) for kind in ("email", "resume")},
            "researching": self._busy.running("research", listing.id),
        }

    def _cards(self, conn: Any, listing: Any, people: list[Any]) -> list[dict[str, Any]]:
        saved = set()
        if self._stages.saved is not None:
            rows = self._stages.saved.list(conn, now=self._clock())
            saved = {person_key(contact.name, contact.company) for contact, _stale in rows}
        company = listing.raw.company
        return [
            schemas.person_payload(person, saved=person_key(person.name, company) in saved)
            for person in people
        ]

    def _draft(self, conn: Any, listing_id: int, kind: str) -> dict[str, Any] | None:
        content = self._store.get_draft(conn, listing_id, kind)
        if content is None:
            return None
        if kind == "resume":
            warnings = self._resume_warnings(conn, content)
        else:
            warnings = self._email_warnings(schemas.parse_email_draft(content))
        return {"content": content, "warnings": warnings}

    # --- listings --------------------------------------------------------------------------

    def _list_listings(self, _body: Any) -> Answer:
        store, now = self._store, self._clock()
        with self._stages.connect() as conn:
            rows = [
                schemas.listing_payload(
                    listing, now=now, contact_count=len(self._people(conn, listing.id))
                )
                for listing in store.list_live(conn, now=now)
            ]
        return Answer(200, {"listings": rows, "refresh": self.refresher.state()})

    def _add_listing(self, body: Any) -> Answer:
        store = self._store
        job = schemas.parse_pasted_job(body)
        domain = self._fill_from_text(job)
        needed = {
            "company": "Enter the company",
            "title": "Enter the job title",
            "url": "Enter the link to the posting, starting with https://",
        }
        fields = {key: message for key, message in needed.items() if not job[key]}
        if fields:
            raise ApiError(422, "invalid", "A few details are missing.", fields)
        now = self._clock()
        raw = store.RawListing(
            source="pasted",
            company=job["company"],
            title=job["title"],
            url=job["url"],
            locations=job["locations"],
            posted_at=None,
            company_domain=domain,
            description=job["text"] or None,
        )
        with self._stages.connect() as conn:
            report = store.add_listings(conn, [raw], now=now)
            key = store.listing_key(raw.url)
            live = store.list_live(conn, now=now)
            listing = next((row for row in live if store.listing_key(row.raw.url) == key), None)
            if listing is None:
                raise ApiError(
                    409, "already_expired", "This job was here before and its 14 days are over."
                )
            count = len(self._people(conn, listing.id))
        payload = schemas.listing_payload(listing, now=now, contact_count=count)
        duplicate = not report.added
        return Answer(200 if duplicate else 201, {"listing": payload, "duplicate": duplicate})

    def _fill_from_text(self, job: dict[str, Any]) -> str | None:
        """Read a missing company or title from the pasted text. Returns the company's domain."""
        if not job["text"] or (job["company"] and job["title"]):
            return None
        if self._stages.parse_posting is None:
            return None
        try:
            posting = self._stages.parse_posting(job["text"])
        except ModelError:
            return None  # the person is asked for the missing fields instead
        job["company"] = job["company"] or posting.company or ""
        job["title"] = job["title"] or posting.title or ""
        return posting.domain

    def _get_listing(self, listing_id: int, _body: Any) -> Answer:
        with self._stages.connect() as conn:
            return Answer(200, self._detail(conn, self._live(conn, listing_id)))

    def _research(self, listing_id: int, _body: Any) -> Answer:
        if self._stages.research is None:
            raise not_available("Finding contacts")
        with self._stages.connect() as conn:
            self._live(conn, listing_id)
            with self._busy.job("research", listing_id):
                self._stages.research(conn, listing_id, now=self._clock())
            return Answer(200, self._detail(conn, self._live(conn, listing_id)))

    # --- people ----------------------------------------------------------------------------

    def _mark_guess(self, person_id: int, body: Any) -> Answer:
        status = schemas.parse_guess(body)
        with self._stages.connect() as conn:
            listing, person = self._find_person(conn, person_id)
            if not person.email:
                raise ApiError(409, "no_guess", "There is no address to mark.")
            person = self._store.set_guess_status(conn, person_id, status)
            return Answer(200, {"person": self._cards(conn, listing, [person])[0]})

    def _opt_out(self, person_id: int, _body: Any) -> Answer:
        if self._stages.opt_out is None:
            raise not_available("Removing a person")
        with self._stages.connect() as conn:
            listing, person = self._find_person(conn, person_id)
            self._stages.opt_out(conn, person, listing.raw.company)
        return Answer(200, {"removed": True})

    def _opt_out_request(self, body: Any) -> Answer:
        """Someone asked not to be contacted. The answer never repeats who it was."""
        if self._stages.opt_out_request is None:
            raise not_available("Recording an opt-out")
        name, company, email = _opt_out_fields(body)
        with self._stages.connect() as conn:
            self._stages.opt_out_request(conn, name, company, email)
        return Answer(200, {"recorded": True})

    # --- the saved list --------------------------------------------------------------------

    @property
    def _saved(self) -> SavedStage:
        if self._stages.saved is None:
            raise not_available("The saved list")
        return self._stages.saved

    def _save_person(self, person_id: int, _body: Any) -> Answer:
        """The user clicked Save. This is the only way onto the saved list."""
        saved = self._saved
        with self._stages.connect() as conn, self._busy.job("save", person_id):
            listing, person = self._find_person(conn, person_id)
            already = self._cards(conn, listing, [person])[0]["saved"]
            contact = saved.save(conn, person, listing.raw.company, now=self._clock())
            stale = dict((row.id, since) for row, since in saved.list(conn, now=self._clock()))
        payload = schemas.saved_payload(contact, stale.get(contact.id))
        return Answer(200 if already else 201, {"saved": payload})

    def _list_saved(self, _body: Any) -> Answer:
        saved = self._saved
        with self._stages.connect() as conn:
            rows = saved.list(conn, now=self._clock())
        return Answer(200, {"saved": [schemas.saved_payload(*row) for row in rows]})

    def _export_saved(self, _body: Any) -> Answer:
        saved = self._saved
        with self._stages.connect() as conn:
            return Answer(200, saved.export(conn, now=self._clock()))

    def _delete_saved(self, contact_id: int, _body: Any) -> Answer:
        saved = self._saved
        with self._stages.connect() as conn:
            if not saved.delete(conn, contact_id):
                raise ApiError(404, "not_found", "This person is no longer on your saved list.")
        return Answer(200, {"deleted": 1})

    def _delete_all_saved(self, _body: Any) -> Answer:
        saved = self._saved
        with self._stages.connect() as conn:
            return Answer(200, {"deleted": saved.delete_all(conn)})

    # --- drafts ----------------------------------------------------------------------------

    def _create_email(self, listing_id: int, body: Any) -> Answer:
        if self._stages.draft_email is None:
            raise not_available("Drafting an email")
        person_id = body.get("person_id") if isinstance(body, dict) else None
        if type(person_id) is not int:
            raise ApiError(422, "invalid", "Choose who the email is for.")
        with self._stages.connect() as conn, self._busy.job("email", listing_id):
            listing = self._live(conn, listing_id)
            people = {person.id: person for person in self._people(conn, listing_id)}
            if person_id not in people:
                raise ApiError(404, "not_found", "This person has been removed.")
            person = people[person_id]
            self._refuse_overwrite(conn, listing_id, "email", body)
            draft = self._stages.draft_email(
                _posting(listing), person.name, person.role_text, self._facts(conn)
            )
            content = {"subject": draft.subject, "body": draft.body, "person_id": person_id}
            self._store.save_draft(conn, listing_id, "email", content)
        draft = {"content": content, "warnings": self._email_warnings(content)}
        return Answer(201, {"draft": draft})

    def _save_email(self, listing_id: int, body: Any) -> Answer:
        content = schemas.parse_email_draft(body)
        with self._stages.connect() as conn:
            self._live(conn, listing_id)
            self._store.save_draft(conn, listing_id, "email", content)
        return Answer(200, {"warnings": self._email_warnings(content)})

    def _email_warnings(self, content: Mapping[str, Any]) -> list[dict[str, Any]]:
        marker = self._stages.name_placeholder
        if marker not in content["subject"] + content["body"]:
            return []
        message = f"Replace {marker} with your own name before you copy this."
        return [{"section": "body", "index": None, "bullet": None, "message": message}]

    def _create_resume(self, listing_id: int, body: Any) -> Answer:
        if self._stages.draft_resume is None:
            raise not_available("Drafting a resume")
        with self._stages.connect() as conn, self._busy.job("resume", listing_id):
            listing = self._live(conn, listing_id)
            self._refuse_overwrite(conn, listing_id, "resume", body)
            parts = (listing.raw.title, listing.raw.company, listing.raw.description)
            text = "\n".join(part for part in parts if part)
            doc = self._stages.draft_resume(self._facts(conn), text)
            content = schemas.parse_resume_draft(doc.to_dict())
            self._store.save_draft(conn, listing_id, "resume", content)
            warnings = self._resume_warnings(conn, content)
        return Answer(201, {"draft": {"content": content, "warnings": warnings}})

    def _save_resume(self, listing_id: int, body: Any) -> Answer:
        content = schemas.parse_resume_draft(body)
        with self._stages.connect() as conn:
            self._live(conn, listing_id)
            self._store.save_draft(conn, listing_id, "resume", content)
            return Answer(200, {"warnings": self._resume_warnings(conn, content)})

    def _resume_warnings(self, conn: Any, content: Mapping[str, Any]) -> list[dict[str, Any]]:
        if self._stages.resume is None:
            return []
        return resume_warnings(self._stages.resume, content, self._store.get_facts(conn))

    def _resume_pdf(self, listing_id: int, _body: Any) -> Answer:
        with self._stages.connect() as conn:
            self._live(conn, listing_id)
            content = self._store.get_draft(conn, listing_id, "resume")
            facts = self._store.get_facts(conn)
        if content is None:
            raise ApiError(404, "not_found", "There is no resume for this listing yet.")
        resume = self._stages.resume
        if resume is None:
            raise not_available("The PDF")
        try:
            doc = resume.document_from_edits(content)
        except ValueError as error:
            raise ApiError(422, "resume_unfinished", _sentence(error)) from None
        try:
            # The heading is the user's own name and details, from their facts only.
            return Answer(200, pdf=resume.edited_pdf(doc, facts.contact if facts else None))
        except resume.page_limit_error as error:
            raise ApiError(422, "too_long", _sentence(error)) from None
        except resume.pdf_error as error:
            # Written for the user, about their own resume text.
            raise ApiError(422, "pdf_failed", _sentence(error)) from None

    # --- facts and refresh -----------------------------------------------------------------

    def _get_facts(self, _body: Any) -> Answer:
        store = self._store
        with self._stages.connect() as conn:
            facts = store.get_facts(conn)
        return Answer(200, {"facts": facts.to_dict(with_contact=True) if facts else None})

    def _save_facts(self, body: Any) -> Answer:
        store = self._store
        facts = UserFacts.from_dict(schemas.parse_facts(body))
        with self._stages.connect() as conn:
            store.save_facts(conn, facts)
        return Answer(200, {"facts": facts.to_dict(with_contact=True)})

    def _refresh_state(self, _body: Any) -> Answer:
        return Answer(200, {"refresh": self.refresher.state()})

    def _refresh_now(self, _body: Any) -> Answer:
        if self._stages.refresh is None:
            raise not_available("Refreshing")
        self.refresher.start()
        return Answer(202, {"refresh": self.refresher.state()})


def _sentence(error: Exception) -> str:
    text = str(error).strip() or "The PDF could not be made."
    return text[0].upper() + text[1:] + ("" if text.endswith(".") else ".")


# A whole address and nothing else: a profile link is refused, because research never checks one.
_ADDRESS = re.compile(r"[^@\s/:]+@[^@\s/:]+\.[^@\s/:]+")
_OPT_OUT_MESSAGES = {
    "name": "Enter their name.",
    "company": "Enter the company, as the role lists it.",
    "email": "Enter an email address, or leave this empty.",
}


def _opt_out_fields(body: Any) -> tuple[str, str, str | None]:
    """Name, company and optional email of an opt-out. Messages never quote what was sent.

    Name and company are what research checks before it suggests anyone, so both are required.
    """
    if not isinstance(body, dict):
        raise ApiError(422, "invalid", "Send the opt-out as an object.")
    name, company, email = body.get("name"), body.get("company"), body.get("email")
    if isinstance(email, str) and not email.strip():
        email = None
    wrong = [
        field
        for field, value in (("name", name), ("company", company))
        # Words, not just characters: punctuation alone names nobody.
        if not isinstance(value, str) or not has_words(value)
    ]
    if email is not None and not (isinstance(email, str) and _ADDRESS.fullmatch(email.strip())):
        wrong.append("email")
    if wrong:
        message = _OPT_OUT_MESSAGES[wrong[0]]
        raise ApiError(422, "invalid", message, {f: _OPT_OUT_MESSAGES[f] for f in wrong})
    return name.strip(), company.strip(), email.strip() if email else None


def _posting(listing: Any) -> Posting:
    raw = listing.raw
    return Posting(
        company=raw.company,
        domain=raw.company_domain,
        title=raw.title,
        team_text=raw.description,
        named_contact=None,
    )
