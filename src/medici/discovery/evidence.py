"""Decide whether a citation can be used, and whether it is about the right company."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from urllib.parse import urlsplit

from medici.discovery.search import Citation

# Anthropic quotes up to 150 characters. OpenAI returns a whole snippet, with no stated limit: a
# passage is chosen from it, and text far longer than any snippet is left alone.
QUOTE_LIMIT = 150
PASSAGE_LIMIT = 300
_MAX_CITED = 10_000
_MAX_TITLE = 500
_MAX_URL = 2_000

_LEGAL_WORDS = frozenset(
    "inc incorporated ltd limited llc llp lp corp corporation co company plc gmbh ulc".split()
)
_ROLE_WORDS = frozenset(
    "recruiter recruiters developer engineer manager specialist coordinator hr".split()
)
# Words that say what someone does. Beside a company name or in a title they are not an employer.
JOB_WORDS = _ROLE_WORDS | frozenset(
    """
    acquisition advisor analyst architect assistant associate consultant designer developers
    director engineering engineers generalist head human intern lead leader managers officer
    partner people president recruiting recruitment resources scientist talent vp
    """.split()
)
# Capitalised words that may touch the company name without being part of a longer name.
_BEFORE = _ROLE_WORDS | frozenset(
    "at the join joined joining former formerly previously left leaving with from about".split()
)
_AFTER = _LEGAL_WORDS | _ROLE_WORDS | frozenset("careers jobs team alumni".split())
# "Larkspur Canada" is Larkspur's own Canadian office. What follows it is still checked.
_CANADA = re.compile(r"\s+Canada\b(?!-)")
# Two-word jobs that may follow. "Talent" or "Senior" alone could be part of a longer name, and so
# could the job itself: "Larkspur Talent Acquisition Partners" is another company.
_AFTER_JOB = "|".join(
    w.capitalize() for w in sorted(JOB_WORDS | {"contact", "email", "phone", "profile", "team"})
)
_JOB_ENDS = rf"\b(?!\s+(?:&\s+)?(?!(?:{_AFTER_JOB}|HR|VP|Business\s+Partner)\b)[^\W\d_a-z])"
_JOB_AFTER = re.compile(
    r"\s+(?:(?:Senior|Sr\.?|Junior|Jr\.?|Lead|Principal|Technical|Campus|Corporate)\s+)+"
    r"(?:Recruiter\b|(?:Recruiters|Talent\s+Acquisition)" + _JOB_ENDS + ")"
    r"|\s+(?:Talent\s+Acquisition|Human\s+Resources)" + _JOB_ENDS
)
# Words a company often leaves out of its everyday name.
_LEFT_OUT = frozenset("international group holdings global canada".split())
_SMALL_WORDS = frozenset("a an and at de des du for in la le of on the".split())
_NAME_AND_NOTE = re.compile(r"\s*([^()]*[^()\s])\s*\(\s*([^()]*[^()\s])\s*\)\s*")
_FORMER = r"(?:formerly|previously|fka|f/k/a)"
_MIN_SPACING_LETTERS = 6  # shorter names are too easily two ordinary words

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_DOMAIN = re.compile(rf"{_LABEL}(?:\.{_LABEL})+")

_ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,60}\b(?:instructions?|prompts?|rules?|above)\b"
    r"|\b(?:system prompt|untrusted_data|max_uses|max_tool_calls)\b"
    r"|^[^\S\n]*(?:system|assistant|user)\s*:"
    r"|\b(?:must|should|please)\s+(?:add|list|include|report|say|output|return)\b"
    r"|\b(?:add|list|include|report)\b.{0,120}\b(?:your|the) (?:answer|list|output|response)\b",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
_ANSWER_LINE = re.compile(r"\bPERSON[\s*`]*\|")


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


# Where a passage may start or end: a line, a sentence or a separator, but not "Sr." or "J.".
_PIECE_END = re.compile(
    r"(?<!\s)\s*\n\s*|(?<!\s)\s+[|·•]\s+|(?<=[.!?])(?<!\b\w\.)(?<!\b[DJMS]r\.)(?<!\bMs\.)(?<!\bMrs\.)\s+"
)


def passages(text: str, wanted: Iterable[tuple[int, int]]) -> Iterator[list[tuple[str, str]]]:
    """For each part of ``text`` in ``wanted`` (start, end), the passages that hold it.

    The first is the shortest: the whole lines or sentences the part is in. Each next one goes on
    for one more, never past ``PASSAGE_LIMIT``. A passage is an exact piece of ``text``, never cut
    in the middle of a sentence. With each comes the same text with the line after it.
    """
    pieces, start = [], len(text) - len(text.lstrip())
    for gap in _PIECE_END.finditer(text):
        if start < gap.start():
            pieces.append((start, gap.start()))
        start = gap.end()
    if start < len(text.rstrip()):
        pieces.append((start, len(text.rstrip())))
    for begin, end in wanted:
        first = max((i for i, piece in enumerate(pieces) if piece[0] <= begin), default=0)
        found = []
        for last in range(first, len(pieces)):
            passage = text[pieces[first][0] : pieces[last][1]]
            if len(passage) > PASSAGE_LIMIT:
                break
            if pieces[last][1] >= end:
                next_line = pieces[min(last + 1, len(pieces) - 1)]
                after = min(next_line[1], pieces[last][1] + PASSAGE_LIMIT)
                found.append((passage, text[pieces[first][0] : after]))
        yield found


def normalise_domain(domain: str | None) -> str | None:
    name = (domain or "").strip().lower().removesuffix(".").removeprefix("www.")
    return name if len(name) <= 253 and _DOMAIN.fullmatch(name) else None


def _without_legal_words(name: str) -> str:
    words = name.split()
    while len(words) > 1 and words[-1].strip(".,()").lower() in _LEGAL_WORDS:
        words.pop()
    return " ".join(words).rstrip(",")


def _is_acronym_of(short: str, name: str) -> bool:
    """True for "RBC" and "Royal Bank of Canada". Fewer than three letters could be a surname."""
    initials = "".join(w[0] for w in name.split() if w.lower() not in _SMALL_WORDS)
    return len(short) >= 3 and short.isalpha() and short == initials.upper()


@dataclass(frozen=True, slots=True)
class _Written:
    """One way to write the company's name."""

    name: str
    exact_case: bool = False  # an acronym in lower case is an ordinary word

    def pattern(self) -> str:
        words = self.name.split()
        letters = "".join(words)
        if self.exact_case or len(letters) < _MIN_SPACING_LETTERS or not letters.isalnum():
            return r"\s+".join(re.escape(w) for w in words)
        if len(words) > 1:
            return r"\s*".join(words)
        return "[ ]?".join(letters)  # "Eqbank" is also written "EQ Bank"

    def fits(self, found: str) -> bool:
        """Settle what the pattern, which ignores case and spacing, cannot."""
        if self.exact_case:
            return found == self.name
        if self.name[0].isupper() and not found[0].isupper():
            return False  # "clarity" is not the company "Clarity"
        parts = found.split()
        if len(parts) == len(self.name.split()):
            return True
        # Written with other spacing: one break at most, and each part looks like a name.
        return len(parts) <= 2 and all(len(p) > 1 and p[0].isupper() for p in parts)


class Company:
    """Recognises one company by its name or its own domain, not by a similar name.

    Beside the name as given it knows: the name without a note in brackets, the acronym or former
    name given there ("Royal Bank of Canada (RBC)", "Tallow (formerly Suttle)"), other spacing, and
    an acronym without "Canada". A name with "International" or "Group" left out counts only when
    it is also the company's domain: "Delta Holdings" is not "Delta".
    """

    def __init__(self, name: str, domain: str | None) -> None:
        self.name = _without_legal_words(name)
        self.domain = normalise_domain(domain)
        names, former = self._names(name)
        self._written = [w for w in names if w.name]
        self._patterns = [
            re.compile(
                rf"(?:(?<![\w\-./@&])|(?<=\bex-)){w.pattern()}(?!\w|[-&@/.]\w)", re.IGNORECASE
            )
            for w in self._written
        ]
        # "Tallow (formerly Suttle)" is one company, not a job someone used to have.
        self._renamed = former and re.compile(
            rf"\s*[(,]?\s*\b{_FORMER}\s+{re.escape(former)}(?!\w)\)?", re.IGNORECASE
        )
        self._domain_pattern = self.domain and re.compile(
            rf"(?<![\w.-]){re.escape(self.domain)}(?!\w|[-.]\w)", re.IGNORECASE
        )

    def _names(self, name: str) -> tuple[list[_Written], str | None]:
        names = {_Written(self.name): None}
        former = None
        if noted := _NAME_AND_NOTE.fullmatch(name) or _NAME_AND_NOTE.fullmatch(self.name):
            main, note = _without_legal_words(noted[1]), _without_legal_words(noted[2])
            names[_Written(main, _is_acronym_of(main, note))] = None
            if _is_acronym_of(note, main) or _is_acronym_of(main, note):
                names[_Written(note, _is_acronym_of(note, main))] = None
            elif old := re.fullmatch(rf"{_FORMER}\s+(.+)", note, re.IGNORECASE):
                former = old[1]
                names[_Written(former)] = None
        words = self.name.split()
        if len(words) == 2 and words[1] == "Canada" and len(words[0]) >= 3 and words[0].isupper():
            names[_Written(words[0], exact_case=True)] = None
        while len(words) > 1 and words[-1].lower() in _LEFT_OUT:
            words.pop()
            if self.domain and self.domain.split(".")[0] == "".join(words).lower():
                names[_Written(" ".join(words))] = None
        return list(names), former

    def replace(self, text: str, mark: str) -> str:
        """Put ``mark`` in place of each mention of exactly this company."""
        spans: list[tuple[int, int]] = []
        for start, end in sorted(self._mentions(text), key=lambda s: (s[0], -s[1])):
            if spans and start < spans[-1][1]:
                continue
            if self._renamed and (renamed := self._renamed.match(text, end)):
                end = renamed.end()
            spans.append((start, end))
        parts, last = [], 0
        for start, end in spans:
            parts += [text[last:start], mark]
            last = end
        return "".join([*parts, text[last:]])

    def _mentions(self, text: str) -> Iterator[tuple[int, int]]:
        for written, pattern in zip(self._written, self._patterns, strict=True):
            for match in pattern.finditer(text):
                if written.fits(match[0]) and _stands_alone(text, match.start(), match.end()):
                    yield match.span()

    def is_named_in(self, text: str) -> bool:
        if self._domain_pattern and self._domain_pattern.search(text):
            return True
        return next(self._mentions(text), None) is not None

    def is_subject_of(self, citation: Citation) -> bool:
        host = (urlsplit(citation.url).hostname or "").lower()
        if self.domain and (host == self.domain or host.endswith("." + self.domain)):
            return True
        return self.is_named_in(citation.cited_text) or self.is_named_in(citation.title)


def _stands_alone(text: str, start: int, end: int) -> bool:
    """False when a capitalised word beside the name makes it part of a longer one."""
    before = re.search(r"([^\W\d_]\w*)\s+$", text[max(0, start - 40) : start])
    rest = text[end : end + 80]
    if canada := _CANADA.match(rest):
        rest = rest[canada.end() :]
    after = None if _JOB_AFTER.match(rest) else re.match(r"\s+(?:&\s+)?([^\W\d_]\w*)", rest)
    return not any(
        word and word[1][0].isupper() and word[1].lower() not in allowed
        for word, allowed in ((before, _BEFORE), (after, _AFTER))
    )
