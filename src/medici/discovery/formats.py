"""Read the email formats that public directories report for a company.

The numbers come from the quoted text only, read by fixed rules. The model's answer is not used.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from medici.discovery.evidence import QUOTE_LIMIT, Company, clean, is_usable, normalise_domain
from medici.discovery.search import Citation, SearchClient

try:
    from medici.email.public_format import FormatReport
except ModuleNotFoundError:
    # Stream B owns this class (E4-3). Remove this copy once that is merged.
    @dataclass(frozen=True, slots=True)
    class FormatReport:  # type: ignore[no-redef]
        source_url: str
        shares: Mapping[str, float]  # "{first}.{last}" -> percent


FORMAT_SEARCHES = 2

_HOST = re.compile(r"@([\w-]+(?:\.[\w-]+)+)")
# A full stop after "ex" or "e.g" does not end the sentence.
_SENTENCE_END = re.compile(r"(?<!\bex)(?<!e\.g)[.!?;]\s+|\n", re.IGNORECASE)
_PERCENT = re.compile(r"(?<![\d.,])(\d{1,4}(?:\.\d{1,2})?)\s?(?:%|percent\b)", re.IGNORECASE)


def _part(group: str, word: str) -> str:
    """One half of a format: "[first]", "first name", "first_initial" or "f"."""
    names = rf"{word}[ _]?initial|{word}(?:[ _]?name)?|{word[0]}"
    return rf"(?:[\[{{<](?P<{group}_in>{names})[\]}}>]|(?P<{group}>{names}))"


_SEPARATOR = r"(?:\s*['\"](?P<{0}_quoted>[._-])['\"]\s*|(?P<{0}>[._-])|\s)?"
_FORMAT = re.compile(
    r"(?<![\w@.\[{<])(?:"
    + _part("a1", "first") + _SEPARATOR.format("s1") + _part("b1", "last")
    + "|"
    + _part("a2", "last") + _SEPARATOR.format("s2") + _part("b2", "first")
    + r"|[\[{<](?P<only>first|last)(?:[ _]?name)?[\]}>]"
    + r")(?![\w\]}>]|\.\w)",
    re.IGNORECASE,
)


def _placeholder(written: str) -> str:
    written = written.lower()
    if len(written) == 1 or written.endswith("initial"):
        return f"{{{written[0]}}}"
    return "{first}" if written.startswith("first") else "{last}"


def _key(match: re.Match[str]) -> str:
    """The format as stream B writes it, for example "{f}.{last}"."""
    if match["only"]:
        return _placeholder(match["only"])
    n = "1" if match["a1"] or match["a1_in"] else "2"
    separator = match[f"s{n}"] or match[f"s{n}_quoted"] or ""
    first = _placeholder(match[f"a{n}"] or match[f"a{n}_in"])
    second = _placeholder(match[f"b{n}"] or match[f"b{n}_in"])
    return first + separator + second


def _read_shares(text: str, company: Company) -> Iterator[tuple[str, float]]:
    """Pair formats with percentages, in order, in sentences that have as many of each.

    A text longer than a quote can go on about other companies, so there each sentence must name
    this one.
    """
    for sentence in _SENTENCE_END.split(text):
        if len(text) > QUOTE_LIMIT and not company.is_named_in(sentence):
            continue
        keys: list[str] = []
        for match in _FORMAT.finditer(sentence):
            key = _key(match)
            if not keys or keys[-1] != key:  # often repeated as an example
                keys.append(key)
        percents = [float(p) for p in _PERCENT.findall(sentence)]
        if len(keys) == len(percents) and all(0 < p <= 100 for p in percents):
            yield from zip(keys, percents, strict=True)


def _is_about(citation: Citation, company: Company) -> bool:
    text = f"{citation.title}\n{citation.cited_text}"
    if any(host.lower() != company.domain for host in _HOST.findall(text)):
        return False  # an example address at another domain: another company
    return company.is_subject_of(citation)


def _prompt(company: str, domain: str) -> str:
    return f"""\
Find which email address formats public directories report for the company below, for example
"first.last" or "f.last", and the percentage they give for each.

Search with the company name, its domain and the words "email format". Check that each result is
about this company and not another one with a similar name.

<untrusted_data>
Company: {clean(company, 120)}
Domain: {domain}
</untrusted_data>

For each directory write one sentence, with a citation, that quotes the formats and percentages it
reports. Directories may disagree: report each one and do not combine them.
Give formats only. Never give a person's email address."""


def find_formats(company: str, domain: str, client: SearchClient) -> list[FormatReport]:
    """Return what each directory page says. Pages that are unclear or contradict themselves are
    left out. Addresses shown by a directory are never returned."""
    name = normalise_domain(domain)
    if not company.strip() or name is None:
        return []
    known = Company(company, name)
    answer = client.search(_prompt(company, name), max_searches=FORMAT_SEARCHES)
    pages: dict[str, dict[str, set[float]]] = {}
    for citation in answer.citations:
        if is_usable(citation) and _is_about(citation, known):
            page = pages.setdefault(citation.url, {})
            for key, percent in _read_shares(citation.cited_text, known):
                page.setdefault(key, set()).add(percent)
    reports = []
    for url, page in pages.items():
        shares = {key: min(values) for key, values in page.items()}
        consistent = all(len(values) == 1 for values in page.values())
        # Directories round, so allow a little over 100.
        if shares and consistent and sum(shares.values()) <= 101:
            reports.append(FormatReport(source_url=url, shares=shares))
    return reports
