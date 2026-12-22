"""Rules both listing repositories and the job-board feeds share."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from urllib.parse import urlsplit, urlunsplit

MAX_AGE = timedelta(days=14)
CLOCK_SLACK = timedelta(days=1)  # a date written in a time zone ahead of UTC

_FORM_PAGE = {
    "jobs.lever.co": re.compile(r"(/[^/]+/[^/]+)/apply/?"),
    "jobs.eu.lever.co": re.compile(r"(/[^/]+/[^/]+)/apply/?"),
    "jobs.ashbyhq.com": re.compile(r"(/[^/]+/[^/]+)/application/?"),
}


class SourceChanged(ValueError):
    """The source no longer has the shape Medici reads, so nothing can be trusted from it."""


def clean_text(value: object) -> str:
    """One line of text, or an empty string for anything that is not text."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def posting_url(value: object) -> str | None:
    """The web link of a posting, or None when it is not one.

    Lever and Ashby application forms are turned into the posting they belong to, so the same role
    gets the same link whichever page a list points at.
    """
    if not isinstance(value, str):
        return None
    url = value.strip()
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host or re.search(r"\s", url):
        return None
    form = _FORM_PAGE.get(host)
    if form and (match := form.fullmatch(parts.path)):
        return urlunsplit((parts.scheme, parts.netloc, match.group(1), "", ""))
    return url


def is_recent(posted_at: datetime, now: datetime, *, max_age: timedelta = MAX_AGE) -> bool:
    return now - max_age <= posted_at <= now + CLOCK_SLACK
