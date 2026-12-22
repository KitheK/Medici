"""Find company job boards from posting links. No company list is copied from anywhere."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, unquote, urlsplit

Board = Literal["greenhouse", "lever", "lever-eu", "ashby"]

_HOSTS: dict[str, Board] = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    # European Greenhouse boards answer on the same feed host as the others.
    "boards.eu.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever-eu",
    "jobs.ashbyhq.com": "ashby",
}
_SLUG = re.compile(r"[\w&'.,+ -]{1,80}")


@dataclass(frozen=True, slots=True)
class BoardCompany:
    board: Board
    slug: str
    name: str | None = None  # the company's name, when the link came with one


def companies_from_links(urls: Iterable[str]) -> list[BoardCompany]:
    """The boards behind the links, each once, in the order first seen.

    `urls` may be a mapping of link to company name, as `simplify_links` and `canadian_links`
    return; the names are then kept, because Lever and Ashby feeds do not give one.
    """
    names = urls if isinstance(urls, Mapping) else {}
    found: dict[tuple[str, str], BoardCompany] = {}
    for url in urls:
        place = _board_and_slug(url)
        if place is not None:
            board, slug = place
            found.setdefault((board, slug.lower()), BoardCompany(board, slug, names.get(url)))
    return list(found.values())


def _board_and_slug(url: str) -> tuple[Board, str] | None:
    try:
        parts = urlsplit(url)
        board = _HOSTS.get(parts.hostname or "")
    except ValueError:
        return None
    if board is None:
        return None
    slug = unquote(parts.path.strip("/").split("/")[0])
    if board == "greenhouse" and slug == "embed":
        slug = parse_qs(parts.query).get("for", [""])[0]
    if not _SLUG.fullmatch(slug) or not slug.strip(" ."):
        return None
    return (board, slug) if ".." not in slug else None
