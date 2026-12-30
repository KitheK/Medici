"""The description that a posting's page publishes for programs. Nothing here asks anyone.

Most hiring services and career sites describe a job in schema.org's form, for search engines:
as JSON in the page (Workday, Eightfold), or as marks on its HTML (SmartRecruiters,
SuccessFactors). Two others keep it in their own public JSON (BambooHR, UKG). The visible text of a
page is never taken instead: it is mostly menus and cookie notices.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterator
from html.parser import HTMLParser
from typing import Any

from medici.sources.boards.text import bounded, html_to_text

_SHORTEST = 100  # characters: anything less says nothing about the work
_MARKED = frozenset({"description", "responsibilities", "qualifications", "skills"})
_NEVER_CLOSED = frozenset({"meta", "link", "img", "input", "br", "hr"})
_UKG = re.compile(r"\bCandidateOpportunityDetail\(\s*(?=\{)")


def description_in(page: str) -> str | None:
    """Plain text, or None when the page does not say, or describes more than one job."""
    texts = list(dict.fromkeys(filter(None, map(_plain, _published(page)))))
    if len(texts) != 1 or len(texts[0]) < _SHORTEST:
        return None
    return texts[0]


def _published(page: str) -> Iterator[object]:
    """Each description found, from the first form that has any."""
    if page.lstrip()[:1] == "{":
        opening = _at(_json(page), "result", "jobOpening")  # BambooHR
        yield _at(opening, "description")
        return
    parser = _Page()
    parser.feed(page)
    parser.close()
    jobs = [job for block in parser.blocks for job in _jobs(_json(block))]
    if jobs:
        yield from (job.get("description") for job in jobs)
    elif parser.is_job and parser.marked:
        yield "<br>".join(parser.marked)
    elif found := _UKG.search(page):
        yield _at(_json(page[found.end() :]), "Description")


def _plain(text: object) -> str | None:
    if not isinstance(text, str):
        return None
    text = text.encode("utf-8", "replace").decode()  # a letter cut in two cannot be stored
    if re.search(r"&lt;/?[a-z]", text):
        text = html.unescape(text)
    # Text without tags keeps its own lines.
    return bounded(html_to_text(text) if re.search(r"</?[a-zA-Z]", text) else html.unescape(text))


def _json(text: str) -> Any:
    """The JSON value at the start of the text, whatever follows it, or None."""
    try:
        return json.JSONDecoder(strict=False).raw_decode(text.lstrip())[0]
    except (ValueError, RecursionError):
        return None


def _at(value: Any, *keys: str) -> Any:
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def _jobs(value: Any) -> list[dict[str, Any]]:
    blocks = value if isinstance(value, list) else [value, *_list(_at(value, "@graph"))]
    return [b for b in blocks if "JobPosting" in _list(_at(b, "@type"))]


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


class _Page(HTMLParser):
    """The JSON blocks, and the HTML inside each element marked as part of a job's description."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self.marked: list[str] = []
        self.is_job = False
        self._in_block = False
        self._tag: str | None = None  # the marked element being read
        self._open = 0  # how many of that tag are open: pages often leave others unclosed

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = {name: value or "" for name, value in attrs}
        if given.get("itemtype", "").rstrip("/").endswith("schema.org/JobPosting"):
            self.is_job = True
        if tag == "script" and given.get("type", "").lower().startswith("application/ld+json"):
            self._in_block = True
            self.blocks.append("")
        elif self._tag is not None:
            self._open += tag == self._tag
            self.marked[-1] += f"<{tag}>"
        elif tag not in _NEVER_CLOSED and _MARKED & set(given.get("itemprop", "").split()):
            self._tag, self._open = tag, 1
            self.marked.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_block = False
        if self._tag is None:
            return
        self._open -= tag == self._tag
        if self._open == 0:
            self._tag = None
        else:
            self.marked[-1] += f"</{tag}>"

    def handle_data(self, data: str) -> None:
        if self._in_block:
            self.blocks[-1] += data
        elif self._tag is not None:
            self.marked[-1] += html.escape(data)
