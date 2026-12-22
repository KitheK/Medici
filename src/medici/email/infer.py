"""Infer how a company builds addresses, only from examples it published.

An example is a published address together with a name on the same company's pages that produces
it. The name matters: ``ada.wren`` alone could be first.last or last.first. Anything the examples
do not settle is ``NoGuess``.

Single-word addresses are never examples. ``marisol@`` and ``fleet@`` look the same from here, so
a company that uses only first names gets "no guess".
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from medici.email.evidence import ROLE_WORDS, collect_addresses, normalise_domain
from medici.fetch import Page

MIN_EXAMPLES = 2
_MAX_LOCAL = 64

_FORMATS = tuple(
    order.replace(" ", separator)
    for order in ("{first} {last}", "{last} {first}", "{f} {last}", "{first} {l}", "{last} {f}")
    for separator in ("", ".", "_", "-")
)
_WORD = r"[^\W\d_]+(?:-[^\W\d_]+)*"
_NAME_WORD = re.compile(rf"(?<![\w'’@.-]){_WORD}(?![\w'’@-])")
_PLAIN_WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")
# Companies write these two ways (u or ue, a or aa), so dropping the accent would be a guess.
_AMBIGUOUS_LETTERS = frozenset("äöüå")


@dataclass(frozen=True, slots=True)
class NoGuess:
    reason: str
    # True only when the company published too little to go on, so other evidence may be tried.
    lacks_evidence: bool = False


@dataclass(frozen=True, slots=True)
class InferredAddress:
    """An address that fits the published format. Not for display until it is labelled."""

    address: str
    evidence_urls: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Spelling:
    """One way to write a name in one format, and what that way had to assume."""

    format: str
    keeps_hyphen: bool | None  # None when the hyphen makes no difference
    drops_accent: bool


@dataclass(frozen=True, slots=True)
class _Example:
    spelling: _Spelling
    urls: tuple[str, ...]


def _fold(text: str) -> str | None:
    """Remove accents, or return None when that does not give plain a to z."""
    if not text.isascii():
        if _AMBIGUOUS_LETTERS.intersection(text):
            return None
        letters = unicodedata.normalize("NFKD", text)
        text = "".join(c for c in letters if not unicodedata.combining(c))
    return text if _PLAIN_WORD.fullmatch(text) else None


def parse_name(name: str) -> tuple[str, str] | None:
    """Split a plain two-word name. Other shapes do not say where the surname starts."""
    words = unicodedata.normalize("NFC", name).lower().split()
    if len(words) != 2 or any(len(w) < 2 or not re.fullmatch(_WORD, w) for w in words):
        return None
    if ROLE_WORDS.intersection(words) or any(_fold(w) is None for w in words):
        return None
    return words[0], words[1]


def _render(format_: str, first: str, last: str) -> str:
    return format_.format(first=first, last=last, f=first[0], l=last[0])


def _spell(format_: str, name: tuple[str, str]) -> Iterator[tuple[str, _Spelling]]:
    """Yield each local part this format could give the name."""
    first, last = name
    # Whether "Anne-Wren" is shortened to "a" or "aw" is not something we can know.
    if ("-" in first and "{f}" in format_) or ("-" in last and "{l}" in format_):
        return
    plain_first, plain_last = _fold(first), _fold(last)
    if plain_first is None or plain_last is None:
        return
    kept = _render(format_, plain_first, plain_last)
    drops_accent = kept != _render(format_, first, last)
    dropped = _render(format_, plain_first.replace("-", ""), plain_last.replace("-", ""))
    if kept == dropped:
        yield kept, _Spelling(format_, None, drops_accent)
    else:
        yield kept, _Spelling(format_, True, drops_accent)
        yield dropped, _Spelling(format_, False, drops_accent)


def write_local(format_: str, person: tuple[str, str]) -> str | None:
    """The local part ``format_`` gives this name, or None when accents, hyphens or length leave
    it open. ``format_`` must be one of our own format strings, never text from a page."""
    choices = list(_spell(format_, person))
    if len(choices) != 1 or choices[0][1].drops_accent or len(choices[0][0]) > _MAX_LOCAL:
        return None
    return choices[0][0]


def _word_ends(local_parts: Iterable[str]) -> set[str]:
    """Every start and end of the published local parts, without separators.

    Each supported format writes at least one of the two names in full at one end, so a pair of
    words with neither in this set cannot match. This keeps a huge page cheap to read.
    """
    ends = set()
    for local in local_parts:
        joined = re.sub(r"[^a-z]", "", local)
        for cut in range(1, len(joined) + 1):
            ends.update((joined[:cut], joined[cut:]))
    return ends


def _names_on(pages: Sequence[Page], local_parts: Iterable[str]) -> set[tuple[str, str]]:
    """Pairs of neighbouring capitalised words on one line that could match a published address.

    Most are not names; a pair only counts once it reproduces an address.
    """
    ends = _word_ends(local_parts)

    def could_match(word: str) -> bool:
        return len(word) <= _MAX_LOCAL and (_fold(word.lower()) or "").replace("-", "") in ends

    names = set()
    for page in pages:
        text = unicodedata.normalize("NFC", page.markdown)
        previous, previous_fits = None, False
        for word in _NAME_WORD.finditer(text):
            if not word[0][0].isupper():
                previous = None
                continue
            fits = could_match(word[0])
            if previous is not None and (fits or previous_fits):
                gap = text[previous.end() : word.start()]
                if gap.isspace() and "\n" not in gap and "\r" not in gap:
                    names.add((previous[0], word[0]))
            previous, previous_fits = word, fits
    return {parsed for pair in names if (parsed := parse_name(" ".join(pair)))}


def _match_names(
    local_parts: Sequence[str],
    names: set[tuple[str, str]],
    formats: Sequence[str] = _FORMATS,
) -> dict[str, dict[tuple[str, str], set[_Spelling]]]:
    """For each published local part, the names that produce it and how."""
    matches: dict[str, dict[tuple[str, str], set[_Spelling]]] = {p: {} for p in local_parts}
    for name in names:
        for format_ in formats:
            for local, spelling in _spell(format_, name):
                if local in matches:
                    matches[local].setdefault(name, set()).add(spelling)
    return matches


def _has_other_owner(owners: Iterable[tuple[str, str]], person: tuple[str, str]) -> bool:
    folded = {(_fold(first), _fold(last)) for first, last in owners}
    return bool(folded - {(_fold(person[0]), _fold(person[1]))})


def published_for_others(
    person: tuple[str, str], domain: str, pages: Sequence[Page], formats: Sequence[str]
) -> set[str]:
    """Local parts on the company's pages that fit someone other than ``person``."""
    published = tuple(collect_addresses(pages, domain))
    matches = _match_names(published, _names_on(pages, published), formats)
    return {local for local, owners in matches.items() if _has_other_owner(owners, person)}


def infer_address(name: str, domain: str, pages: Sequence[Page]) -> InferredAddress | NoGuess:
    """Build the address ``name`` would have, if the company's own pages settle the format."""
    host = normalise_domain(domain)
    if host is None:
        return NoGuess("the company domain is not usable")
    person = parse_name(name)
    if person is None:
        return NoGuess("the name is not a plain first and last name")

    published = collect_addresses(pages, host)
    if len(published) < MIN_EXAMPLES:
        return NoGuess("fewer than two personal addresses are published", lacks_evidence=True)
    matches = _match_names(tuple(published), _names_on(pages, published))

    examples = []
    for local, by_name in matches.items():
        spellings = set().union(*by_name.values())
        # An address that can be read two ways is not evidence for either.
        if len(spellings) == 1:
            examples.append(_Example(spellings.pop(), published[local]))
    formats = {e.spelling.format for e in examples}
    if len(formats) > 1:
        return NoGuess("published addresses use different formats")
    if len(examples) < MIN_EXAMPLES:
        reason = "fewer than two published addresses match a name on the pages"
        return NoGuess(reason, lacks_evidence=True)

    choices = list(_spell(formats.pop(), person))
    if not choices:
        return NoGuess("the published format does not settle a name like this one")
    if choices[0][1].drops_accent:
        examples = [e for e in examples if e.spelling.drops_accent]
        if len(examples) < MIN_EXAMPLES:
            return NoGuess("the published addresses do not show how accents are written")
    if len(choices) > 1:
        examples = [e for e in examples if e.spelling.keeps_hyphen is not None]
        shown = {e.spelling.keeps_hyphen for e in examples}
        if len(examples) < MIN_EXAMPLES or len(shown) > 1:
            return NoGuess("the published addresses do not show how hyphens are written")
        choices = [c for c in choices if c[1].keeps_hyphen in shown]
    local = choices[0][0]

    if len(local) > _MAX_LOCAL:
        return NoGuess("the address would be too long")
    if _has_other_owner(matches.get(local, ()), person):
        return NoGuess("that address is published for someone else")
    urls = dict.fromkeys(url for example in examples for url in example.urls)
    return InferredAddress(address=f"{local}@{host}", evidence_urls=tuple(urls))
