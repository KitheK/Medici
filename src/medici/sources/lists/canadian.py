"""Roles from the README table of the Canadian-Tech-Internships-2027 repository."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from datetime import UTC, datetime, time

from medici.listings.models import RawListing
from medici.sources.lists.canada import is_canadian
from medici.sources.lists.common import SourceChanged, clean_text, is_recent, posting_url

CANADIAN_URL = (
    "https://raw.githubusercontent.com/negarprh/Canadian-Tech-Internships-2027/main/README.md"
)
_TABLE = re.compile(
    r"<!--\s*BEGIN:INTERNSHIPS_TABLE\s*-->(.*?)<!--\s*END:INTERNSHIPS_TABLE\s*-->", re.DOTALL
)
_COLUMNS = ["Company", "Role", "Location", "Apply", "Date Posted"]
_SAME_COMPANY = "↳"
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def fetch_canadian(get_text: Callable[[str], str], *, now: datetime) -> list[RawListing]:
    """Open roles posted in the last 14 days. The table gives a day, not an hour."""
    midnight = datetime.combine(now.astimezone(UTC).date(), time(), UTC)
    return [
        role
        for role in _open_roles(get_text)
        if role.posted_at is not None and is_recent(role.posted_at, midnight)
    ]


def canadian_links(get_text: Callable[[str], str]) -> dict[str, str]:
    """Posting link to company name for every open role, however old. Closed rows have no link."""
    return {role.url: role.company for role in _open_roles(get_text)}


def _open_roles(get_text: Callable[[str], str]) -> list[RawListing]:
    table = _TABLE.search(get_text(CANADIAN_URL))
    if table is None:
        raise SourceChanged("the Canadian list has no internships table")
    lines = [line.strip() for line in table.group(1).splitlines()]
    rows = [_cells(line) for line in lines if line.startswith("|")]
    if len(rows) < 3 or rows[0] != _COLUMNS:
        raise SourceChanged("the Canadian list's table has different columns")

    roles: list[RawListing] = []
    understood = False
    company = ""
    for cells in rows[2:]:
        if len(cells) != len(_COLUMNS):
            continue
        name, title, place, link, date = cells
        if name != _SAME_COMPANY:
            company = name
        posted_at = _day(date)
        understood = understood or posted_at is not None
        url = _link(link)
        locations = tuple(p for part in place.split(" / ") if (p := part.strip(" ,")))
        if not company or not title or url is None:
            continue
        if any(is_canadian(p) for p in locations):
            roles.append(RawListing("canadian", company, title, url, locations, posted_at))
    if not understood:
        raise SourceChanged("the Canadian list's table has no dates Medici can read")
    return roles


def _cells(line: str) -> list[str]:
    cells = re.split(r"(?<!\\)\|", line)[1:]
    if cells and not cells[-1].strip():
        cells.pop()
    return [clean_text(html.unescape(cell.replace("\\|", "|"))) for cell in cells]


def _link(cell: str) -> str | None:
    """The target of `[![Apply](badge)](target)`; a closed row has no link."""
    badge, arrow, target = cell.rpartition("](")
    if not arrow or not target.endswith(")") or "closed" in badge.lower():
        return None
    return posting_url(target[:-1])


def _day(text: str) -> datetime | None:
    match = re.fullmatch(r"([A-Z][a-z]{2}) (\d{1,2}), (\d{4})", text)
    if match is None or match.group(1) not in _MONTHS:
        return None
    month = _MONTHS.index(match.group(1)) + 1
    try:
        return datetime(int(match.group(3)), month, int(match.group(2)), tzinfo=UTC)
    except ValueError:
        return None
