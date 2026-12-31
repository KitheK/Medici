"""Listing records shared by the sources, the store, research and the web app."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit

Source = Literal["simplify", "canadian", "boards", "pasted"]
GuessStatus = Literal["unconfirmed", "confirmed", "wrong"]
DraftKind = Literal["email", "resume"]


@dataclass(frozen=True, slots=True)
class RawListing:
    source: Source
    company: str
    title: str
    url: str  # the original posting
    locations: tuple[str, ...]
    posted_at: datetime | None
    company_domain: str | None = None
    description: str | None = None  # plain text, when the source gives it


@dataclass(frozen=True, slots=True)
class Listing:
    id: int
    raw: RawListing
    added_at: datetime
    expires_at: datetime  # added_at + 14 days
    description_left_out: bool = False  # it named someone who opted out, so it was not kept


@dataclass(frozen=True, slots=True)
class ListingPerson:
    """One person for one listing. The repr hides who it is, so logs cannot leak it."""

    id: int | None  # None until saved
    name: str = field(repr=False)
    role_text: str
    label: Literal["recruiter", "team"]
    confidence: Literal["high", "medium", "low"]
    source_url: str = field(repr=False)
    excerpt: str = field(repr=False)
    company_confirmed: bool  # True only when found on the company's own site
    email: str | None = field(repr=False)
    email_alternate: str | None = field(repr=False)
    email_sources: tuple[str, ...]
    no_guess_reason: str | None
    guess_status: GuessStatus = "unconfirmed"


_TRACKING = frozenset(
    {"fbclid", "gclid", "gh_src", "lever-origin", "lever-source", "lever-via", "mc_cid", "mc_eid"}
    | {"trk"}
)
# Usually where the visitor came from, but on some sites the job's own number.
_MAYBE_TRACKING = frozenset({"ref", "referrer", "source", "src"})
_APPLY_PAGE = re.compile(r"/(apply|application)$", re.IGNORECASE)
_LANGUAGE = re.compile(r"^/[a-z]{2}-[A-Z]{2}(?=/)")
_SAME_HOST = {"job-boards.greenhouse.io": "boards.greenhouse.io"}


def _is_tracking(name: str, value: str) -> bool:
    name = name.lower()
    if name in _MAYBE_TRACKING:
        return not any(char.isdigit() for char in value)
    return name in _TRACKING or name.startswith("utm_")


def listing_key(url: str) -> str:
    """One form for every link to the same posting: no tracking, scheme or apply page."""
    text = url.strip()
    try:
        parts = urlsplit(text)
        host, port = (parts.hostname or "").removeprefix("www."), parts.port
    except ValueError:
        return text
    host = _SAME_HOST.get(host, host)
    path = _APPLY_PAGE.sub("", parts.path.rstrip("/"))
    if host.endswith(".myworkdayjobs.com"):
        path = _LANGUAGE.sub("", path)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    query = urlencode(sorted(pair for pair in pairs if not _is_tracking(*pair)))
    key = host if port in (None, 80, 443) else f"{host}:{port}"
    key += path
    if query:
        key += f"?{query}"
    if parts.fragment.startswith(("/", "!")):  # some career sites route on the fragment
        key += f"#{parts.fragment}"
    return key
