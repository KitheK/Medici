"""What the browser sends and receives. Contract tests in `tests/api` pin these shapes."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from medici.resume.schema.facts import EMAIL_SHAPE, MAX_CONTACT_LINKS, PHONE_SHAPE

MAX_TEXT = 20_000
MAX_ITEMS = 100
MAX_LISTING_TEXT = 60_000

# section: (text fields, list-of-text fields)
Spec = tuple[tuple[str, ...], tuple[str, ...]]
RESUME_FIELDS: dict[str, Spec] = {
    "education": (("school", "degree", "dates", "location"), ()),
    "experience": (("employer", "title", "dates", "location"), ("bullets",)),
    "projects": (("name", "dates"), ("tools", "bullets")),
}
FACT_FIELDS: dict[str, Spec] = {
    "employers": (("name", "title", "location", "start", "end"), ("bullets",)),
    "schools": (("name", "degree", "location", "start", "end"), ()),
    "projects": (("name", "start", "end"), ("tools", "bullets")),
}


class ApiError(Exception):
    """An answer the browser can show. `message` never holds personal data."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        fields: Mapping[str, str] | None = None,
        *,
        problems: Sequence[str] = (),
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.fields = dict(fields or {})
        self.problems = list(problems)

    def payload(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.fields:
            error["fields"] = self.fields
        if self.problems:
            error["problems"] = self.problems
        return {"error": error}


def not_available(what: str) -> ApiError:
    return ApiError(503, "not_available", f"{what} is not available yet.")


def web_url(value: object) -> str | None:
    """Return an http(s) address, or None for anything a link must not open."""
    if not isinstance(value, str) or len(value) > 2000:
        return None
    text = value.strip()
    if any(ch.isspace() or ord(ch) < 32 for ch in text):
        return None
    try:
        parts = urlsplit(text)
        host = parts.hostname
    except ValueError:
        return None
    return text if parts.scheme in {"http", "https"} and host else None


# --- answers -----------------------------------------------------------------------------------


def _time(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def listing_payload(
    listing: Any, *, now: datetime, contact_count: int, detail: bool = False
) -> dict[str, Any]:
    raw = listing.raw
    remaining = (listing.expires_at - now).total_seconds() / 86_400
    out = {
        "id": listing.id,
        "source": raw.source,
        "company": raw.company,
        "title": raw.title,
        "url": web_url(raw.url),
        "locations": list(raw.locations),
        "posted_at": _time(raw.posted_at),
        "added_at": _time(listing.added_at),
        "expires_at": _time(listing.expires_at),
        "days_left": max(0, math.ceil(remaining)),
        "contact_count": contact_count,
    }
    if detail:
        out["description"] = raw.description
    return out


def person_payload(person: Any, *, saved: bool) -> dict[str, Any]:
    return {
        "id": person.id,
        "name": person.name,
        "role_text": person.role_text,
        "label": person.label,
        "confidence": person.confidence,
        "source_url": web_url(person.source_url),
        "excerpt": person.excerpt,
        "company_confirmed": bool(person.company_confirmed),
        "email": person.email,
        "email_alternate": person.email_alternate,
        "email_label": "unverified",
        "email_sources": [url for url in map(web_url, person.email_sources) if url],
        # None when the research step did not record whether its sources agree.
        "email_sources_agree": getattr(person, "email_sources_agree", None),
        "no_guess_reason": person.no_guess_reason,
        "guess_status": person.guess_status,
        "saved": saved,
    }


def saved_payload(contact: Any, stale_since: datetime | None) -> dict[str, Any]:
    """One entry of the saved list. It has no email: the store keeps only a keyed hash of one."""
    return {
        "id": contact.id,
        "name": contact.name,
        "company": contact.company,
        "role_text": contact.role_text,
        "source_url": web_url(contact.source_url),
        "excerpt": contact.excerpt,
        "saved_at": _time(contact.created_at),
        "last_verified_at": _time(contact.last_verified_at),
        "expires_at": _time(contact.expires_at),
        # When a re-check first found the page gone or no longer naming the person.
        "stale_since": _time(stale_since),
    }


# --- requests ----------------------------------------------------------------------------------


def _invalid(message: str, fields: Mapping[str, str] | None = None) -> ApiError:
    return ApiError(422, "invalid", message, fields)


def _object(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise _invalid(f"{where} must be an object.")
    return value


def _text(value: Any, where: str, limit: int = MAX_TEXT) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise _invalid(f"{where} must be text.")
    if len(value) > limit:
        raise _invalid(f"{where} is too long.")
    return value


def _list(value: Any, where: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise _invalid(f"{where} must be a list.")
    if len(value) > MAX_ITEMS:
        raise _invalid(f"{where} has too many items.")
    return value


def _texts(value: Any, where: str) -> list[str]:
    return [_text(item, where) for item in _list(value, where)]


def _known_keys(data: Mapping[str, Any], allowed: Sequence[str], where: str) -> None:
    if set(data) - set(allowed):
        raise _invalid(f"{where} has a field Medici does not know.")


def _entries(data: Mapping[str, Any], section: str, spec: Spec) -> list[dict[str, Any]]:
    texts, lists = spec
    out = []
    for item in _list(data.get(section), section):
        entry = _object(item, f"Each item in {section}")
        _known_keys(entry, texts + lists, section)
        clean: dict[str, Any] = {key: _text(entry.get(key), key) for key in texts}
        clean |= {key: _texts(entry.get(key), key) for key in lists}
        out.append(clean)
    return out


def parse_guess(data: Any) -> str:
    status = _object(data, "The request").get("status")
    if status not in ("confirmed", "wrong"):
        raise _invalid('status must be "confirmed" or "wrong".')
    return status


def parse_email_draft(data: Any) -> dict[str, Any]:
    body = _object(data, "The email")
    _known_keys(body, ("subject", "body", "person_id"), "The email")
    person_id = body.get("person_id")
    if person_id is not None and type(person_id) is not int:
        raise _invalid("person_id must be a number.")
    return {
        "subject": _text(body.get("subject"), "The subject"),
        "body": _text(body.get("body"), "The email"),
        "person_id": person_id,
    }


def parse_resume_draft(data: Any) -> dict[str, Any]:
    """Check the shape only. Unfinished entries are kept, so typed text is never lost."""
    body = _object(data, "The resume")
    _known_keys(body, (*RESUME_FIELDS, "skills"), "The resume")
    for section in ("education", "experience", "skills"):
        if section not in body:
            raise _invalid(f"The resume needs {section}.")
    out: dict[str, Any] = {
        section: _entries(body, section, spec) for section, spec in RESUME_FIELDS.items()
    }
    out["skills"] = _texts(body["skills"], "skills")
    return out


def parse_facts(data: Any) -> dict[str, Any]:
    body = _object(data, "The facts form")
    _known_keys(body, (*FACT_FIELDS, "tools", "contact"), "The facts form")
    out: dict[str, Any] = {
        section: _entries(body, section, spec) for section, spec in FACT_FIELDS.items()
    }
    fields = {
        f"{section}.{index}.name": "Enter a name"
        for section in FACT_FIELDS
        for index, entry in enumerate(out[section])
        if not entry["name"].strip()
    }
    if fields:
        raise _invalid("Some items need a name.", fields)
    for section in FACT_FIELDS:
        for entry in out[section]:
            for key in ("tools", "bullets"):
                if key in entry:
                    entry[key] = [text.strip() for text in entry[key] if text.strip()]
    out["tools"] = [tool.strip() for tool in _texts(body.get("tools"), "tools") if tool.strip()]
    contact = _contact(body.get("contact"))
    if contact:
        out["contact"] = contact
    return out


CONTACT_FIELDS = ("name", "email", "phone")


def _contact(raw: Any) -> dict[str, Any] | None:
    """Your name and details for the resume heading. Blank means none."""
    if raw is None:
        return None
    body = _object(raw, "Your contact details")
    _known_keys(body, (*CONTACT_FIELDS, "links"), "Your contact details")
    out: dict[str, Any] = {
        key: _text(body.get(key), f"Your {key}", 200).strip() for key in CONTACT_FIELDS
    }
    links = [link.strip() for link in _texts(body.get("links"), "links") if link.strip()]
    if not any(out.values()) and not links:
        return None
    fields: dict[str, str] = {}
    if not out["name"]:
        fields["contact.name"] = "Enter your name"
    if out["email"] and not EMAIL_SHAPE.match(out["email"]):
        fields["contact.email"] = "Enter an address like name@example.com"
    if out["phone"] and not PHONE_SHAPE.match(out["phone"]):
        fields["contact.phone"] = "Use only digits, spaces and + ( ) . -"
    if len(links) > MAX_CONTACT_LINKS:
        fields["contact.links"] = f"Up to {MAX_CONTACT_LINKS} links"
    elif any(web_url(link) is None for link in links):
        fields["contact.links"] = "Each link must start with https:// or http://"
    if fields:
        raise _invalid("Some contact details need fixing.", fields)
    out["links"] = links
    return {key: value for key, value in out.items() if value}


def parse_pasted_job(data: Any) -> dict[str, Any]:
    """Return the job's fields; a blank company or title is for the caller to fill or refuse."""
    body = _object(data, "The job")
    _known_keys(body, ("company", "title", "url", "locations", "text"), "The job")
    places = _texts(body.get("locations"), "locations")
    return {
        "company": _text(body.get("company"), "The company", 200).strip(),
        "title": _text(body.get("title"), "The job title", 300).strip(),
        "url": web_url(body.get("url")),
        "locations": tuple(place.strip() for place in places if place.strip()),
        "text": _text(body.get("text"), "The job text", MAX_LISTING_TEXT).strip(),
    }
