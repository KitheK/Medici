"""Guess from the address formats that public directories report for a company.

This is weaker evidence than addresses the company published itself, so it is used only when those
are too few. The reports are untrusted web text: format names are looked up in a fixed list and
never filled in as given, and a report with numbers that cannot be right is ignored as a whole.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from medici.email.evidence import normalise_domain
from medici.email.infer import NoGuess, parse_name, published_for_others, write_local
from medici.email.label import UNVERIFIED, EmailGuess, guess_email
from medici.fetch import Page

_FIRST, _LAST = ("{first}", "{f}"), ("{last}", "{l}")
REPORTED_FORMATS = ("{first}", "{last}") + tuple(
    one + separator + two
    for firsts, seconds in ((_FIRST, _LAST), (_LAST, _FIRST))
    for one in firsts
    for two in seconds
    for separator in ("", ".", "_", "-")
)
_KNOWN = frozenset(REPORTED_FORMATS)
_ROUNDING = 1.0  # shares rounded by the directory may add up to slightly more than 100


@dataclass(frozen=True, slots=True)
class FormatReport:
    source_url: str
    shares: Mapping[str, float]  # "{first}.{last}" -> percent


@dataclass(frozen=True, slots=True)
class PublicFormatGuess:
    address: str
    alternate: str | None
    sources_agree: bool  # every source used has the same single most common format
    evidence_urls: tuple[str, ...]
    has_mx: bool | None  # None when the lookup could not run
    label: Literal["unverified"] = UNVERIFIED

    def __post_init__(self) -> None:
        if self.label != UNVERIFIED:
            raise ValueError('an email guess is always labelled "unverified"')


def _site(url: object) -> str | None:
    """The host of a plain web address, or None when it is not one we could show as a source."""
    if not isinstance(url, str) or not url.isprintable() or " " in url:
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or "@" in parts.netloc:
        return None
    return host or None


def _clean_shares(shares: object) -> dict[str, float] | None:
    """The report's shares by format, or None when they do not show its most common format.

    One impossible number discards the report: dropping only that entry could turn the runner-up
    into the winner. For the same reason the part a report leaves out may not exceed its top share.
    """
    if not isinstance(shares, Mapping):
        return None
    clean: dict[str, float] = {}
    for name, share in shares.items():
        number = isinstance(share, (int, float)) and not isinstance(share, bool)
        if not isinstance(name, str) or not number or not 0 <= share <= 100:
            return None
        key = name.strip().lower()
        clean[key] = clean.get(key, 0.0) + share
    total, top = sum(clean.values()), max(clean.values(), default=0.0)
    if top <= 0 or total > 100 + _ROUNDING or 100 - total > top:
        return None
    return clean


def _rank(by_site: Mapping[str, Sequence[Mapping[str, float]]]) -> list[str]:
    """Formats by average share, each site counting once however many reports it has."""
    totals: dict[str, float] = {}
    for reports in by_site.values():
        for shares in reports:
            for name, share in shares.items():
                totals[name] = totals.get(name, 0.0) + share / len(reports) / len(by_site)
    ranked = sorted(totals, key=lambda name: -totals[name])  # stable: ties keep report order
    return [name for name in ranked if totals[name] > 0]


def _guess(
    name: str,
    domain: str,
    reports: Sequence[FormatReport],
    pages: Sequence[Page],
    mx_lookup: Callable[[str], bool | None],
) -> PublicFormatGuess | NoGuess:
    host = normalise_domain(domain)
    if host is None:
        return NoGuess("the company domain is not usable")
    person = parse_name(name)
    if person is None:
        return NoGuess("the name is not a plain first and last name")

    by_site: dict[str, list[dict[str, float]]] = {}
    tops: set[tuple[str, ...]] = set()
    urls: dict[str, None] = {}
    for report in reports:
        site, shares = _site(report.source_url), _clean_shares(report.shares)
        if site is None or shares is None:
            continue
        by_site.setdefault(site, []).append(shares)
        highest = max(shares.values())
        tops.add(tuple(sorted(f for f, share in shares.items() if share == highest)))
        urls[report.source_url] = None
    if not by_site:
        return NoGuess("no public source reports a usable format", lacks_evidence=True)

    ranked = _rank(by_site)
    if ranked[0] not in _KNOWN:
        return NoGuess("the most reported format is not one Medici can write")
    best = write_local(ranked[0], person)
    if best is None:
        return NoGuess("the reported format does not settle a name like this one")
    taken = published_for_others(person, host, pages, REPORTED_FORMATS)
    if best in taken:
        return NoGuess("that address is published for someone else")
    others = (write_local(f, person) for f in ranked[1:] if f in _KNOWN)
    second = next((o for o in others if o is not None and o != best and o not in taken), None)

    return PublicFormatGuess(
        address=f"{best}@{host}",
        alternate=None if second is None else f"{second}@{host}",
        sources_agree=len(tops) == 1 and len(next(iter(tops))) == 1,
        evidence_urls=tuple(urls),
        has_mx=mx_lookup(host),
    )


def guess_from_reports(
    name: str,
    domain: str,
    reports: Sequence[FormatReport],
    *,
    mx_lookup: Callable[[str], bool | None],
) -> PublicFormatGuess | NoGuess:
    """Guess an address, and a second option, from publicly reported formats alone.

    This cannot see what the company published. Callers with crawled pages should use
    ``guess_with_reports``, which lets the company's own addresses win.
    """
    return _guess(name, domain, reports, (), mx_lookup)


def guess_with_reports(
    name: str,
    domain: str,
    pages: Sequence[Page],
    find_reports: Callable[[], Sequence[FormatReport]],
    *,
    mx_lookup: Callable[[str], bool | None],
) -> EmailGuess | PublicFormatGuess | NoGuess:
    """Guess from the company's own addresses, and only when those are too few, from reports.

    ``find_reports`` is called only when it is needed, because finding reports costs a search. Any
    other "no guess" stands: a report cannot settle a name, a conflict or whose address it is.
    """
    published = guess_email(name, domain, pages, mx_lookup=mx_lookup)
    if isinstance(published, EmailGuess) or not published.lacks_evidence:
        return published
    return _guess(name, domain, find_reports(), pages, mx_lookup)
