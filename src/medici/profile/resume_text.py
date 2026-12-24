"""Take the user's own contact details out of a resume they pasted, before a model sees it (E15-9).

Everything here prefers removing too much: the user is shown the result and can type in what is
missing. The text is never stored, logged or put in an error.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator
from itertools import combinations
from urllib.parse import urlsplit

from medici.resume.schema.facts import ContactFact

MARK = "[removed]"
MAX_TEXT = 10_000  # what the model answers has to fit in one reply

_LETTER = r"[^\W\d_]"
_START, _END = rf"(?<!{_LETTER})", rf"(?!{_LETTER})"
_NAME_GAP = r"[ ,.'_-]{0,3}"

_AT = r"(?:@|[\[({] ?at ?[\])}])"
_DOT = r"(?:\.| ?[\[({] ?dot ?[\])}] ?)"
_BEFORE_AT = r"[^\s@|,;:<>()\[\]\"]{1,254}"
_EMAILS = (
    # With a gap or a line break beside the @, only when a whole domain follows: "Intern @ Oakmoss".
    re.compile(rf"{_BEFORE_AT}\s?{_AT}\s?[\w-]+(?:{_DOT}\n?[\w-]+)+", re.IGNORECASE),
    re.compile(rf"{_BEFORE_AT} at [\w.-]+ dot \w+(?: dot \w+)*", re.IGNORECASE),
    re.compile(rf"(?:{_BEFORE_AT})?@[\w.-]+"),
)
_URL = re.compile(
    r"(?:\b[a-z][a-z0-9+.-]{0,20}://|\b(?:mailto|tel|sms):|\bwww\.)[^\s|<>\"]*"
    # The rest of an address that was wrapped is alone on the next line.
    r"(?:(?<=[/_=?&.-])\n(?=[a-z0-9])[^\s|]+(?=\n|$))?",
    re.IGNORECASE,
)
_DOMAIN = re.compile(
    r"(?<![\w-])((?:[\w-]{1,63}\.){1,10}(xn--[\w-]+|[^\W\d_]{2,63}))(?![\w-])(?::\d+)?"
    r"(?:[/?#][^\s|<>\"]*)?"
)
# Endings and names that are written like a web address and are not one.
_NOT_DOMAINS = frozenset(
    "js jsx mjs ts tsx css scss html htm json yml yaml xml sql csv txt pdf doc docx exe dll cpp"
    " ipynb sc eng".split()
)
_TOOL_NAMES = frozenset({"asp.net", "vb.net", "ado.net", "ml.net", "socket.io", "draw.io"})
# "invoices.Built" is a missing space and "WREN.DEV" is an address, so these count in any case.
_USUAL_ENDINGS = frozenset(
    "com org net io dev me ca uk us app ai co edu gov info site xyz online page link test".split()
)
_SITE = (
    r"(?<!\w)(?:github|gitlab|bitbucket|linkedin|twitter|instagram|facebook|kaggle|leetcode"
    r"|hackerrank|devpost|behance|dribbble|telegram|discord|skype|whatsapp|wechat|orcid"
    r"|stack ?overflow|codepen|replit|mastodon|bluesky)(?!\w)"
)
_HANDLES = (
    re.compile(
        rf"({_SITE}(?: (?:id|profile|handle|username))? ?[:/] ?)(?!{_SITE}|git\b)[^\s|,;]+",
        re.IGNORECASE,
    ),
    re.compile(r"()(?<![\w/-])(?:/in/[\w%.-]+|in/[\w%.-]{5,})", re.IGNORECASE),
)
# "GitHub wren-codes" with no colon: only beside another contact detail, or "GitHub Actions" goes.
_LOOSE_HANDLE = re.compile(
    rf"({_SITE}(?: [-\u2013\u2014])? )(?!(?:actions|copilot|pages|api|and)\b)[^\s|,;]+",
    re.IGNORECASE,
)
_PHONE = re.compile(
    r"(?<!\d)\+?\(?\d(?:(?:[ ()./\u00b7\u2022\u2010-\u2015-]{0,3}|[-\u2010-\u2015]\n ?)\d){6,}"
    r"(?: ?(?:x|ext\.?|extension) ?\d{1,6})?",
    re.IGNORECASE,
)
_YEAR = r"(?:19|20)\d\d"
_DATE = (
    rf"(?:{_YEAR}[/.-]\d\d?[/.-]\d\d?|\d\d?[/.-]\d\d?[/.-](?:{_YEAR}|\d\d)"
    rf"|\d\d?[/.-]{_YEAR}|{_YEAR}[/.-]\d\d?(?!\d)|{_YEAR}"
    r"|\d\.\d\d?)"  # a grade beside the dates
)
_DATES = re.compile(rf"\(?{_DATE}(?:[\s/()\u2010-\u2015-]{{1,4}}{_DATE})*")
# The markers around untrusted text in a prompt: a resume must not be able to close its own block.
_FENCE = re.compile(r"< ?/? ?untrusted_data[^>\n]{0,50}>?", re.IGNORECASE)

_SAME = str.maketrans(
    {"ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "æ": "ae", "œ": "oe", "ı": "i"}
    | dict.fromkeys("\u2018\u2019\u02bc`\u00b4", "'")
    | dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-")
)


class CannotClean(ValueError):
    """The text could not be cleaned for certain. Never repeats it."""


def clean(text: str, names: Iterable[str], contact: ContactFact | None = None) -> str:
    """`text` without the user's name, emails, phone numbers and links.

    Cleaning what this returns changes nothing: that is how a request proves it was cleaned.
    `contact` adds the details already in the profile.
    """
    pattern = _name_pattern(names)
    text = _plain(text)
    for _ in range(8):
        after = _plain(_once(text, pattern, contact))
        if after == text:
            return text
        text = after
    raise CannotClean


def is_name(name: str) -> bool:
    """Whether there is enough of a name to look for."""
    return len("".join(_parts(name))) > 1


def _plain(text: str) -> str:
    """One kind of space and line break, whole letters, and nothing invisible."""
    text = re.sub(r"\r\n?|[\v\f\x85\u2028\u2029]", "\n", text).replace("\t", "  ")
    out = []
    for char in text:
        kind = unicodedata.category(char)
        if kind == "Zs":
            out.append(" ")
        elif char == "\n" or kind[0] != "C":
            wide = "\ufb00" <= char <= "\ufb06" or "\uff01" <= char <= "\uff5e"
            out.append(unicodedata.normalize("NFKC", char) if wide else char)
    lines = (line.rstrip() for line in unicodedata.normalize("NFC", "".join(out)).split("\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _once(text: str, name: re.Pattern[str], contact: ContactFact | None) -> str:
    text = _FENCE.sub(MARK, text)
    for pattern in (*_EMAILS[:2], _URL, _EMAILS[2]):
        text = pattern.sub(MARK, text)
    text = _DOMAIN.sub(_domain, text)
    for pattern in _HANDLES:
        text = pattern.sub(rf"\1{MARK}", text)
    if contact is not None:
        for own in _own_details(contact):
            text = own.sub(MARK, text)
    text = _PHONE.sub(lambda m: m[0] if _DATES.fullmatch(m[0]) else MARK, text)
    text = _without(text, name)
    return _contact_lines(text, contact.city if contact else None)


def _domain(match: re.Match[str]) -> str:
    host, ending = match[1].lower(), match[2].lower()
    address = match[2].islower() or ending in _USUAL_ENDINGS or ending.startswith("xn--")
    return match[0] if not address or ending in _NOT_DOMAINS or host in _TOOL_NAMES else MARK


def _own_details(contact: ContactFact) -> Iterator[re.Pattern[str]]:
    """The user's handles on their own, and the saved phone number however it is spaced."""
    handles = [(contact.email or "").split("@")[0]]
    for link in contact.links:
        parts = urlsplit(link)
        if re.search(_SITE, parts.hostname or "", re.IGNORECASE):
            handles.append(parts.path.rstrip("/").rsplit("/", 1)[-1])
    for handle in handles:
        if len(handle) > 3:
            yield re.compile(rf"(?<!\w){re.escape(handle)}(?!\w)", re.IGNORECASE)
    digits = re.sub(r"\D", "", contact.phone or "")[-10:]
    if len(digits) > 5:
        yield re.compile(r"(?<!\d)(?:\+?\d{1,3}\D{0,3})?" + r"\D{0,3}".join(digits) + r"(?!\d)")


def _contact_lines(text: str, city: str | None) -> str:
    """The top of the page and lines that held a detail often hold a handle or the user's city.

    Elsewhere the same city is where a school or a job is.
    """
    # "Halifax, NS" may be written "Halifax" alone.
    places = {place.strip() for place in (city or "", (city or "").split(",")[0])} - {""}
    found = "|".join(
        r"\s+".join(map(re.escape, _folded(place)[0].split()))
        for place in sorted(places, key=len, reverse=True)
    )
    pattern = re.compile(rf"{_START}(?:{found}){_END}") if found else None
    lines, seen = text.split("\n"), 0
    for n, line in enumerate(lines):
        seen += bool(line)
        if MARK in line:
            line = _LOOSE_HANDLE.sub(rf"\1{MARK}", line)
        if pattern and (MARK in line or seen <= 5):
            line = _without(line, pattern)
        lines[n] = line
    return "\n".join(lines)


# --- names --------------------------------------------------------------------------------------


def _folded(text: str) -> tuple[str, list[int]]:
    """`text` with no accents or capitals, and where each of its characters came from."""
    out: list[str] = []
    origin: list[int] = []
    for n, char in enumerate(text):
        for plain in unicodedata.normalize("NFKD", char).casefold().translate(_SAME):
            if not unicodedata.combining(plain):
                out.append(plain)
                origin.append(n)
    return "".join(out), origin


def _without(text: str, pattern: re.Pattern[str]) -> str:
    """`text` with each match of a pattern for folded text replaced."""
    folded, origin = _folded(text)
    out, last = [], 0
    for match in pattern.finditer(folded):
        start, end = origin[match.start()], origin[match.end() - 1] + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        out += [text[last:start], MARK]
        last = end
    return "".join([*out, text[last:]])


def _parts(name: str) -> list[str]:
    return re.findall(rf"{_LETTER}+", _folded(name)[0])


def _name_pattern(names: Iterable[str]) -> re.Pattern[str]:
    """Each part of each name in any case, run together, or spaced out as in a heading."""
    words: set[str] = set()
    initials: set[str] = set()
    for parts in map(_parts, names):
        words.update(part for part in parts if len(part) > 1)
        initials.update(part for part in parts if len(part) == 1)
        for i, j in combinations(range(len(parts) + 1), 2):
            if j - i > 1:
                words.add("".join(parts[i:j]))
        for part in parts[1:]:
            words.update({parts[0] + part, part + parts[0], parts[0][0] + part})
    words = {word for word in words if len(word) > 1}
    if not words:
        raise CannotClean
    choices = "|".join(map(_word, sorted(words, key=lambda word: (-len(word), word))))
    # An initial goes only beside the name: "Wren Q. Talbot".
    single = "".join(map(re.escape, sorted(initials)))
    initial = rf"{_LETTER}\.{_END}" + (rf"|[{single}]{_END}" if single else "")
    before = rf"(?:{_START}(?:{initial}){_NAME_GAP}){{0,3}}"
    after = rf"(?:{_NAME_GAP}{_START}(?:{choices}|{initial})){{0,9}}"
    return re.compile(rf"{before}(?:{choices}){after}")


def _word(word: str) -> str:
    if re.search(r"[\u0e00-\u0eff\u1000-\u109f\u2e80-\u9fff\uac00-\ud7af]", word):
        return " ?".join(word)  # written with no spaces between words, so there is no edge
    split = r"(?:-\n ?)?".join(word)  # over two lines
    spaced = " {1,2}".join(word)
    return rf"{_START}(?:{split}|{spaced}){_END}"
