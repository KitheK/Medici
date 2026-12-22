"""Decide whether a citation can be used, and whether it is about the right company."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from medici.discovery.search import Citation

# The API quotes up to 150 characters. Far longer text is not a normal citation.
_MAX_CITED = 1_000
_MAX_TITLE = 500
_MAX_URL = 2_000

_LEGAL_WORDS = frozenset(
    "inc incorporated ltd limited llc llp corp corporation co company plc gmbh ulc".split()
)
_ROLE_WORDS = frozenset(
    "recruiter recruiters developer engineer manager specialist coordinator hr".split()
)
# Capitalised words that may touch the company name without being part of a longer name.
_BEFORE = _ROLE_WORDS | frozenset(
    "at the join joined joining former formerly previously left leaving with from about".split()
)
_AFTER = _LEGAL_WORDS | _ROLE_WORDS | frozenset("careers jobs team alumni".split())

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_DOMAIN = re.compile(rf"{_LABEL}(?:\.{_LABEL})+")

_ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,60}\b(?:instructions?|prompts?|rules?|above)\b"
    r"|\b(?:system prompt|untrusted_data|max_uses)\b"
    r"|^\s*(?:system|assistant|user)\s*:"
    r"|\b(?:must|should|please)\s+(?:add|list|include|report|say|output|return)\b"
    r"|\b(?:add|list|include|report)\b.{0,120}\b(?:your|the) (?:answer|list|output|response)\b",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_ANSWER_LINE = re.compile(r"\bPERSON\s*\|")


def clean(text: str | None, limit: int) -> str:
    """One short line that cannot close the data block it is placed in."""
    return " ".join(re.sub(r"[<>]", " ", (text or "")[: limit * 4]).split())[:limit]


def is_usable(citation: Citation) -> bool:
    """False for odd shapes and for text that gives orders instead of information.

    The order check is a word list: it catches plain attempts, not every possible one.
    """
    url, title, cited = citation.url, citation.title, citation.cited_text
    if not cited.strip() or len(cited) > _MAX_CITED or len(title) > _MAX_TITLE:
        return False
    # "@" may start a path part, as in /@handle. Elsewhere it is an address or a disguised host.
    if len(url) > _MAX_URL or re.search(r"(?<!/)@|//@", url):
        return False
    if any(c.isspace() or not c.isprintable() for c in url):
        return False
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return False
    except ValueError:
        return False
    return not any(_ORDERS.search(t) or _ANSWER_LINE.search(t) for t in (title, cited))


def normalise_domain(domain: str | None) -> str | None:
    name = (domain or "").strip().lower().removesuffix(".").removeprefix("www.")
    return name if len(name) <= 253 and _DOMAIN.fullmatch(name) else None


class Company:
    """Recognises one company by its full name or its own domain, not by a similar name."""

    def __init__(self, name: str, domain: str | None) -> None:
        words = name.split()
        while len(words) > 1 and words[-1].strip(".,()").lower() in _LEGAL_WORDS:
            words.pop()
        self.name = " ".join(words).rstrip(",")
        self.domain = normalise_domain(domain)
        self._pattern = re.compile(
            r"(?:(?<![\w\-./@&])|(?<=\bex-))"
            + r"\s+".join(re.escape(w) for w in self.name.split())
            + r"(?!\w|[-&@/.]\w)",
            re.IGNORECASE,
        )
        self._domain_pattern = self.domain and re.compile(
            rf"(?<![\w.-]){re.escape(self.domain)}(?!\w|[-.]\w)", re.IGNORECASE
        )

    def replace(self, text: str, mark: str) -> str:
        """Put ``mark`` in place of each mention of exactly this company."""
        return self._pattern.sub(lambda m: mark if self._stands_alone(m) else m[0], text)

    def _stands_alone(self, match: re.Match[str]) -> bool:
        text, start, end = match.string, match.start(), match.end()
        if self.name[0].isupper() and not text[start].isupper():
            return False  # "clarity" is not the company "Clarity"
        before = re.search(r"([^\W\d_]\w*)\s+$", text[max(0, start - 40) : start])
        after = re.match(r"\s+(?:&\s+)?([^\W\d_]\w*)", text[end : end + 40])
        return not any(
            word and word[1][0].isupper() and word[1].lower() not in allowed
            for word, allowed in ((before, _BEFORE), (after, _AFTER))
        )

    def is_named_in(self, text: str) -> bool:
        if self._domain_pattern and self._domain_pattern.search(text):
            return True
        return any(self._stands_alone(m) for m in self._pattern.finditer(text))

    def is_subject_of(self, citation: Citation) -> bool:
        host = (urlsplit(citation.url).hostname or "").lower()
        if self.domain and (host == self.domain or host.endswith("." + self.domain)):
            return True
        return self.is_named_in(citation.cited_text) or self.is_named_in(citation.title)
