"""Which paths of a company site the crawl may visit."""

from __future__ import annotations

import re
from urllib.parse import unquote

# (section, path), tried in this order. Later paths are other names for a section, tried only when
# no earlier one was found. Every section and its first other name fit in the 10-page budget.
SECTION_PATHS = (
    ("team", "/team/"),
    ("about", "/about/"),
    ("careers", "/careers/"),
    ("blog", "/blog/"),
    ("press", "/press/"),
    ("home", "/"),
    ("team", "/our-team/"),
    ("about", "/about-us/"),
    ("careers", "/career/"),
    ("team", "/people/"),
    ("about", "/company/"),
    ("careers", "/jobs/"),
)

_SECTION_NAMES = frozenset(path.strip("/") for _section, path in SECTION_PATHS if path != "/")
_LOCALE = re.compile(r"[a-z]{2}(-[a-z]{2})?")


def is_crawlable_path(path: str) -> bool:
    """Return True for the homepage and anything inside an allowlisted section.

    A leading locale such as ``/en/`` is ignored.
    """
    decoded = unquote(path).lower()
    # A leftover "%" means double encoding, which could hide a "..".
    if "%" in decoded or "\\" in decoded:
        return False
    segments = [s for s in decoded.split("/") if s]
    if ".." in segments:
        return False
    if segments and _LOCALE.fullmatch(segments[0]):
        segments = segments[1:]
    return not segments or segments[0].removesuffix(".html") in _SECTION_NAMES
