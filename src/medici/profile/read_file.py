"""Turn an uploaded resume into text, on this computer (E5-9).

The file is hostile input and holds personal data. It is never written to disk, stored, logged or
repeated in an error, and nothing in it is run or followed. What it is comes from its bytes, never
from a name.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from medici.profile.resume_text import MAX_TEXT
from medici.profile.resume_text import _plain as plain

MAX_FILE = 5 * 1024 * 1024
# Read a little more than fits, because tidying the text makes it shorter.
_ENOUGH = 10 * MAX_TEXT

NOT_READ = "Medici does not read this kind of file. Choose a PDF, Word (.docx), LaTeX or text file."
LOCKED = (
    "This file is locked with a password. Save a copy without the password, then choose that one."
)

Kind = Literal["pdf", "word", "latex", "text"]

_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # old Office files, and new ones with a password
_LATEX = re.compile(r"\\(?:documentclass|begin ?\{|section\*?\{|resume[A-Z])")
_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1a\x1c-\x1f]")
# Symbol fonts keep their bullets at places that mean nothing elsewhere.
_ODD_BULLET = re.compile(r"^([ \t]*)[\x7f-\x9f\ue000-\uf8ff](?=[ \t])", re.MULTILINE)


class Unreadable(ValueError):
    """The file cannot be read. The message is fixed text for the user, never from the file."""


@dataclass(frozen=True, slots=True)
class ReadFile:
    text: str
    kind: Kind
    shortened: bool


def read_file(data: bytes) -> ReadFile:
    """The text of a PDF, Word, LaTeX or plain text file. Raises `Unreadable`."""
    if len(data) > MAX_FILE:
        raise Unreadable("This file is too big. Medici reads files up to 5 MB.")
    if not data.strip():
        raise Unreadable("This file is empty.")
    kind, read = _reader(data)
    text, more = read()
    more = more or len(text) > _ENOUGH
    text = plain(_ODD_BULLET.sub(r"\1•", text[:_ENOUGH]).replace("\uf0b7", "•"))
    if not re.search(r"\w", text):
        if kind == "pdf":
            raise Unreadable(
                "There is no text in this PDF. It is probably a scan or a picture. Paste the text"
                " of your resume instead."
            )
        raise Unreadable("There is no text in this file.")
    text, cut = _shortened(text)
    return ReadFile(text, kind, more or cut)


def _reader(data: bytes) -> tuple[Kind, Callable[[], tuple[str, bool]]]:
    if b"%PDF-" in data[:1024]:
        return "pdf", lambda: _read_pdf(data)
    if data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        from medici.profile.read_word import read_word

        return "word", lambda: read_word(data, _ENOUGH)
    if data.startswith(_OLE):
        if "EncryptedPackage".encode("utf-16-le") in data:
            raise Unreadable(LOCKED)
        raise Unreadable(
            "This is an older Word file (.doc). Open it, save it as .docx, then choose that one."
        )
    if data.startswith(b"{\\rtf"):
        raise Unreadable(
            "Medici does not read rich text (.rtf). Save it as .docx, then choose that one."
        )
    text = _decoded(data)
    if _LATEX.search(text):
        from medici.profile.read_latex import read_latex

        return "latex", lambda: read_latex(text)
    return "text", lambda: (text, False)


def _read_pdf(data: bytes) -> tuple[str, bool]:
    """The one place that reaches the PDF library, which runs in a process of its own."""
    from medici.profile.read_pdf import read_pdf

    return read_pdf(data, _ENOUGH)


def _decoded(data: bytes) -> str:
    """UTF-8, UTF-16 when it is marked, or Windows-1252."""
    marked = data.startswith((b"\xff\xfe", b"\xfe\xff"))
    for encoding in ("utf-16",) if marked else ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if not _CONTROL.search(text):  # a picture or a program has these, text does not
            return text
    raise Unreadable(NOT_READ)


def _shortened(text: str) -> tuple[str, bool]:
    if len(text) <= MAX_TEXT:
        return text, False
    for end in ("\n", " "):  # a space only when one huge line leaves nothing better
        at = text.rfind(end, 0, MAX_TEXT + 1)
        if at >= MAX_TEXT // 2:
            return text[:at].rstrip(), True
    return text[:MAX_TEXT].rstrip(), True
