"""The company's own address, as the employer put it on its page at a hiring service.

Greenhouse, Lever and Ashby show it on the page that lists all jobs of one company. Nothing here
asks anyone: ``source.py`` reads the page.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from medici.logos.domains import NOT_OWN, named_after, site_of

_BOARDS = {
    "jobs.lever.co": "jobs.lever.co",
    "jobs.eu.lever.co": "jobs.eu.lever.co",
    "jobs.ashbyhq.com": "jobs.ashbyhq.com",
    "boards.greenhouse.io": "job-boards.greenhouse.io",
    "job-boards.greenhouse.io": "job-boards.greenhouse.io",
    "boards.eu.greenhouse.io": "job-boards.eu.greenhouse.io",
    "job-boards.eu.greenhouse.io": "job-boards.eu.greenhouse.io",
}
_NAME = re.compile(r"(?:[\w-]|%[0-9A-Fa-f]{2}|\.(?!\.))+", re.ASCII)
_ASHBY = re.compile(r'"publicWebsite"\s*:\s*"(https?://[^"\\]+)"')


def board_page(link: str | None) -> str | None:
    """The page with all jobs of the company behind a posting, or None when it is elsewhere."""
    try:
        parts = urlsplit(link or "")
        host = _BOARDS.get(parts.netloc.lower())
    except ValueError:
        return None
    name = parts.path.lstrip("/").split("/")[0]
    if name == "embed":  # Greenhouse's form inside another site
        name = parse_qs(parts.query).get("for", [""])[0]
    if parts.scheme != "https" or host is None or not _NAME.fullmatch(name):
        return None
    return f"https://{host}/{name}"


def website_in(page: str, company: str) -> str | None:
    """The domain that the page gives as the company's own, or None."""
    links = _Links()
    links.feed(page)
    for address in [*_ASHBY.findall(page)[:1], *links.found]:
        domain = site_of(address)
        if domain and (domain not in NOT_OWN or named_after(domain, company)):
            return domain
    return None


class _Links(HTMLParser):
    """Greenhouse links its logo to the site. Lever has a link that ends in "Home Page"."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[str] = []
        self._link: tuple[str, list[str]] | None = None  # the address, and its words so far

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = {name: value or "" for name, value in attrs}
        address = given.get("href", "")
        if tag != "a" or not address.startswith(("https://", "http://")):
            return
        if "logo" in given.get("class", "").split():
            self.found.append(address)
        self._link = (address, [])

    def handle_data(self, data: str) -> None:
        if self._link:
            self._link[1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._link:
            address, words = self._link
            if "".join(words).strip().endswith("Home Page"):
                self.found.append(address)
            self._link = None
