"""The text of a Word file (.docx), with only the standard library (E5-9).

A .docx is a zip of XML files. Its sizes, its nesting and its XML are all chosen by whoever made it,
so each is limited while reading. Each part is read once, from start to end.
"""

from __future__ import annotations

import io
import posixpath
import zipfile
from collections.abc import Iterator
from xml.parsers import expat

from medici.profile.read_file import LOCKED, NOT_READ, Unreadable

MAX_PARTS = 2_000
MAX_UNPACKED = 8 * 1024 * 1024  # of all the parts that are read, together
MAX_DEPTH = 200
MAX_HEADERS = 6

_WORD = (
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/wordprocessingml/main",
)
_OTHER = "http://schemas.openxmlformats.org/markup-compatibility/2006"
# Text that Word does not show: the older copy of a text box, and what was moved away.
_UNSEEN = {"Fallback", "moveFrom"}

_DAMAGED = "This file is damaged, so Medici cannot read it. Open it in Word and save a new copy."
_TOO_MUCH = "This file unpacks to far more than a resume holds, so Medici stopped reading it."


def read_word(data: bytes, enough: int) -> tuple[str, bool]:
    """The text in reading order, and whether some was left out after `enough` characters."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return _read(_Parts(archive), enough)
    except Unreadable:
        raise
    except Exception:  # a broken zip or XML file fails in many ways, and all mean the same here
        raise Unreadable(_DAMAGED) from None


class _Parts:
    """The files in the zip. What a header claims about a size is never believed."""

    def __init__(self, archive: zipfile.ZipFile) -> None:
        if len(archive.infolist()) > MAX_PARTS:
            raise Unreadable(_TOO_MUCH)
        self._archive = archive
        self._left = MAX_UNPACKED
        self.names = set(archive.namelist())

    def read(self, name: str) -> bytes:
        info = self._archive.getinfo(name)
        if info.flag_bits & 1:
            raise Unreadable(LOCKED)
        # The others can unpack a small piece into a huge one before anything can stop them.
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise Unreadable(_DAMAGED)
        pieces = []
        with self._archive.open(info) as part:
            while piece := part.read(64 * 1024):
                self._left -= len(piece)
                if self._left < 0:
                    raise Unreadable(_TOO_MUCH)
                pieces.append(piece)
        return b"".join(pieces)


def _read(parts: _Parts, enough: int) -> tuple[str, bool]:
    main = _main_part(parts)
    if main not in parts.names:
        raise Unreadable(NOT_READ)
    folder = posixpath.dirname(main)
    styles = _Styles()
    if f"{folder}/styles.xml" in parts.names:
        _parse(parts.read(f"{folder}/styles.xml"), styles)
    start = f"{folder}/header"
    headers = sorted(n for n in parts.names if n.startswith(start) and n.endswith(".xml"))
    lines: list[str] = []
    seen: set[str] = set()
    for name in headers[:MAX_HEADERS]:
        header = "\n".join(_lines(parts.read(name), styles)).strip()
        if header and header not in seen:  # the first page often has a copy of its own
            seen.add(header)
            lines += [header, ""]
    lines += _lines(parts.read(main), styles)
    text = "\n".join(lines)
    return text[:enough], len(text) > enough


def _main_part(parts: _Parts) -> str:
    """Where the text is. Some programs do not call it document.xml."""
    if "_rels/.rels" in parts.names:
        found = _Relations()
        _parse(parts.read("_rels/.rels"), found)
        if found.main:
            return found.main.lstrip("/")
    return "word/document.xml"


def _lines(xml: bytes, styles: _Styles) -> list[str]:
    body = _Body(styles.bulleted())
    _parse(xml, body)
    return body.lines


# --- XML ----------------------------------------------------------------------------------------


class _Handler:
    def start(self, name: str, parent: str, attributes: dict[str, str]) -> None: ...
    def end(self, name: str) -> None: ...
    def text(self, data: str) -> None: ...


def _parse(xml: bytes, handler: _Handler) -> None:
    """Give `handler` each Word element by its short name. Refuses anything built to expand."""
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.buffer_text = True
    open_: list[str] = []

    def refuse(*_args: object) -> None:
        raise Unreadable(_DAMAGED)

    def start(name: str, attributes: dict[str, str]) -> None:
        space, _, short = name.rpartition(" ")
        if len(open_) >= MAX_DEPTH:
            raise Unreadable(_TOO_MUCH)
        if space == _OTHER or space in _WORD or not isinstance(handler, _Body):
            shorter = {key.rpartition(" ")[2]: value for key, value in attributes.items()}
            handler.start(short, open_[-1] if open_ else "", shorter)
        else:
            short = ""
        open_.append(short)

    def end(_name: str) -> None:
        if short := open_.pop():
            handler.end(short)

    parser.StartDoctypeDeclHandler = refuse  # no Word file has one, and entities need it
    parser.EntityDeclHandler = refuse
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = handler.text
    parser.Parse(xml, True)


class _Relations(_Handler):
    main = ""

    def start(self, name: str, parent: str, attributes: dict[str, str]) -> None:
        if name == "Relationship" and attributes.get("Type", "").endswith("/officeDocument"):
            self.main = self.main or attributes.get("Target", "")


class _Styles(_Handler):
    """Which paragraph styles are lists: a style may take it from the one it is based on."""

    def __init__(self) -> None:
        self._id = ""
        self._based_on: dict[str, str] = {}
        self._own: dict[str, bool] = {}

    def start(self, name: str, parent: str, attributes: dict[str, str]) -> None:
        value = attributes.get("val", "")
        if name == "style":
            self._id = attributes.get("styleId", "")
        elif name == "basedOn":
            self._based_on[self._id] = value
        elif name == "numId":
            self._own[self._id] = value != "0"
        elif name == "outlineLvl":
            self._own[self._id] = False  # a numbered heading is not a list

    def bulleted(self) -> set[str]:
        known = dict(self._own)
        for style in self._based_on:
            path: list[str] = []
            at = style
            while at not in known and at in self._based_on:
                known[at] = False  # so that a circle ends
                path.append(at)
                at = self._based_on[at]
            for one in path:
                known[one] = known.get(at, False)
        return {style for style, listed in known.items() if listed}


class _Paragraph:
    def __init__(self) -> None:
        self.words: list[str] = []
        self.boxes: list[str] = []  # the text boxes that hang on it come after it
        self.bullet = False


class _Body(_Handler):
    """Collects lines. A table cell and a text box each collect their own, then hand them on."""

    def __init__(self, bulleted: set[str]) -> None:
        self.lines: list[str] = []
        self._bulleted = bulleted
        self._into = [self.lines]
        self._paragraphs: list[_Paragraph] = []
        self._rows: list[list[list[str]]] = []
        self._unseen = 0
        self._hidden = False
        self._reading = False

    def start(self, name: str, parent: str, attributes: dict[str, str]) -> None:
        if name in _UNSEEN:
            self._unseen += 1
        if self._unseen:
            return
        if name == "p":
            self._paragraphs.append(_Paragraph())
        elif name == "tr":
            self._rows.append([])
        elif name == "tc":
            self._into.append([])
        elif name == "txbxContent":
            self._into.append([])
        elif name == "r":
            self._hidden = False
        elif name == "vanish" and parent == "rPr":
            self._hidden = attributes.get("val") not in {"0", "false", "off"}
        elif self._paragraphs:
            self._inside(name, parent, attributes.get("val", ""))

    def _inside(self, name: str, parent: str, value: str) -> None:
        paragraph = self._paragraphs[-1]
        if name == "pStyle":
            paragraph.bullet = value in self._bulleted
        elif name == "numId":
            paragraph.bullet = value != "0"
        elif parent == "r" and not self._hidden:
            self._reading = name == "t"
            # The tab stops of a paragraph have the same name, but are not in a run.
            word = {"tab": "\t", "br": "\n", "cr": "\n", "noBreakHyphen": "-"}.get(name)
            if word:
                paragraph.words.append(word)

    def text(self, data: str) -> None:
        if self._reading and not self._unseen:
            self._paragraphs[-1].words.append(data)

    def end(self, name: str) -> None:
        if name in _UNSEEN:
            self._unseen -= 1
            return
        if self._unseen:
            return
        if name == "t":
            self._reading = False
        elif name == "p" and self._paragraphs:
            self._into[-1] += _finished(self._paragraphs.pop())
        elif name == "txbxContent":
            box = self._into.pop()
            (self._paragraphs[-1].boxes if self._paragraphs else self._into[-1]).extend(box)
        elif name == "tc":
            cell = self._into.pop()
            if self._rows:
                self._rows[-1].append(cell)
            else:
                self._into[-1] += cell
        elif name == "tr":
            self._into[-1] += _row(self._rows.pop())


def _finished(paragraph: _Paragraph) -> Iterator[str]:
    text = "".join(paragraph.words)
    if paragraph.bullet and text.strip():
        text = f"• {text.lstrip()}"
    yield from text.split("\n")
    yield from paragraph.boxes


def _row(cells: list[list[str]]) -> list[str]:
    """Short cells side by side stay on one line: "Larkspur Mill   2025"."""
    full = [[line for line in cell if line.strip()] for cell in cells]
    full = [cell for cell in full if cell]
    if all(len(cell) == 1 for cell in full):
        return ["\t".join(cell[0] for cell in full)] if full else []
    return [line for cell in full for line in cell]
