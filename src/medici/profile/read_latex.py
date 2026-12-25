"""Readable text from a LaTeX resume, without running it (E5-9).

One pass over a list of tokens: nothing is expanded, opened or looked up, and no step goes back, so
the time grows only with the length of the file.
"""

from __future__ import annotations

import re
import unicodedata

MAX_TEX = 300_000  # characters after the preamble; a resume has a tenth of this

_TOKEN = re.compile(
    r"\\[A-Za-z@]+\*?"  # a command
    r"|\\(?:\n|.)"  # an escaped character
    r"|%[^\n]*(?:\n[ \t]*)?"  # a comment takes its line break with it
    r"|\s+"
    r"|[{}\[\]$&~#^_%\\]"
    r"|-{1,3}|`{1,2}|'{1,2}"
    r"|[^\\%{}\[\]$&~#^_\s`'-]+"
)
_BEGIN = re.compile(r"^[^%\n]*?\\begin ?\{document\}", re.MULTILINE)

HIDE = None  # an argument that is not text
_GAP, _LINE = "\t", "\n"

# What to put after each argument of a command. For any other command the argument is just text.
_ARGUMENTS: dict[str, tuple[str | None, ...]] = {
    # Jake's format and close relatives
    "resumeSubheading": (_GAP, _LINE, _GAP, _LINE),
    "resumeSubSubheading": (_GAP, _LINE),
    "resumeProjectHeading": (_GAP, _LINE),
    "resumeItem": (_LINE,),
    "resumeSubItem": (_LINE,),
    # moderncv
    "cventry": (_GAP, _GAP, _GAP, _GAP, _GAP, _LINE),
    "cvitem": (_GAP, _LINE),
    "cvitemwithcomment": (_GAP, _GAP, _LINE),
    "cvlistitem": (_LINE,),
    "name": (" ", _LINE),
    # links, colours, sizes
    "href": (HIDE, ""),
    "textcolor": (HIDE, ""),
    "colorbox": (HIDE, ""),
    "raisebox": (HIDE, ""),
    "scalebox": (HIDE, ""),
    "resizebox": (HIDE, HIDE, ""),
    "parbox": (HIDE, ""),
    "makebox": ("",),
    "multicolumn": (HIDE, HIDE, ""),
    "faIcon": (HIDE,),
    "color": (HIDE,),
    "fontsize": (HIDE, HIDE),
    "rule": (HIDE, HIDE),
    # settings and files
    **dict.fromkeys(
        (
            "documentclass usepackage pagestyle thispagestyle input include includegraphics label"
            " ref pageref cite hypersetup geometry vspace vspace* pagenumbering urlstyle"
            " hyphenation bibliography bibliographystyle fontfamily fontseries fontshape"
            " phantom vphantom hphantom pagecolor stepcounter usetikzlibrary"
        ).split(),
        (HIDE,),
    ),
    **dict.fromkeys(
        (
            "setlength addtolength setcounter addtocounter newlength newcommand newcommand*"
            " renewcommand renewcommand* providecommand providecommand* setlist titlespacing"
            " DeclareMathOperator"
        ).split(),
        (HIDE, HIDE),
    ),
    **dict.fromkeys(
        "definecolor newenvironment renewenvironment pdfbookmark".split(), (HIDE, HIDE, HIDE)
    ),
}
_BULLETS = {"item", "resumeItem", "resumeSubItem", "cvlistitem"}
_HEADINGS = {"section", "subsection", "subsubsection", "cvsection", "cvsubsection", "chapter"}
_ENVIRONMENTS: dict[str, tuple[str | None, ...]] = {
    "tabular": (HIDE,),
    "tabular*": (HIDE, HIDE),
    "tabularx": (HIDE, HIDE),
    "longtable": (HIDE,),
    "minipage": (HIDE,),
    "multicols": (HIDE,),
    "adjustwidth": (HIDE, HIDE),
    "list": (HIDE, HIDE),
    "rSection": (_LINE,),
    "rSubsection": (_GAP, _LINE, _GAP, _LINE),
}
_LISTS = {"itemize", "enumerate", "description", "list"}
_UNREAD = {"comment", "tikzpicture", "filecontents", "filecontents*"}

_SYMBOLS = {
    "hspace": "",
    "quad": _GAP,
    "qquad": _GAP,
    "hfill": _GAP,
    "tab": _GAP,
    "newline": _LINE,
    "linebreak": _LINE,
    "tabularnewline": _LINE,
    "par": _LINE,
    "bullet": "•",
    "textbullet": "•",
    "cdot": "·",
    "textperiodcentered": "·",
    "textbar": "|",
    "vert": "|",
    "mid": "|",
    "ldots": "…",
    "dots": "…",
    "textendash": "–",
    "textemdash": "—",
    "textasciitilde": "~",
    "sim": "~",
    "textasciicircum": "^",
    "textbackslash": "\\",
    "textunderscore": "_",
    "textless": "<",
    "textgreater": ">",
    "times": "×",
    "pm": "±",
    "approx": "≈",
    "leq": "≤",
    "geq": "≥",
    "rightarrow": "→",
    "to": "→",
    "textdegree": "°",
    "euro": "€",
    "pounds": "£",
    "LaTeX": "LaTeX",
    "TeX": "TeX",
    "ss": "ß",
    "ae": "æ",
    "AE": "Æ",
    "oe": "œ",
    "OE": "Œ",
    "o": "ø",
    "O": "Ø",
    "aa": "å",
    "AA": "Å",
    "l": "ł",
    "L": "Ł",
    "i": "i",
    "j": "j",
}
_ACCENTS = {
    "`": "\u0300",
    "'": "\u0301",
    "^": "\u0302",
    "~": "\u0303",
    "=": "\u0304",
    ".": "\u0307",
    '"': "\u0308",
    "u": "\u0306",
    "r": "\u030a",
    "H": "\u030b",
    "v": "\u030c",
    "c": "\u0327",
    "k": "\u0328",
}
_PLAIN = {
    "---": "—",
    "--": "–",
    "``": '"',
    "''": '"',
    "`": "'",
    "~": " ",
    "&": _GAP,
    "#": "",
    "^": "",
    "%": "",
    "\\": "",
}


def read_latex(source: str) -> tuple[str, bool]:
    """The text, and whether the file was longer than Medici reads."""
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    if begin := _BEGIN.search(source):
        source = source[begin.end() :]
    tokens = [t for t in _TOKEN.findall(source[:MAX_TEX]) if t[0] != "%"]
    return _Reader(tokens).text(), len(source) > MAX_TEX


def _matches(tokens: list[str]) -> dict[int, int]:
    """Where each bracket closes."""
    found: dict[int, int] = {}
    open_: list[int] = []
    for n, token in enumerate(tokens):
        if token in "{[":
            open_.append(n)
        elif token == "]" and open_ and tokens[open_[-1]] == "[":
            found[open_.pop()] = n
        elif token == "}":
            while open_ and tokens[open_[-1]] == "[":  # was never closed, so it was only text
                open_.pop()
            if open_:
                found[open_.pop()] = n
    return found


class _Reader:
    def __init__(self, tokens: list[str]) -> None:
        self._tokens = tokens
        self._closes = _matches(tokens)
        self._after: dict[int, str] = {}  # what to write once a bracket closes
        self._lines: list[str] = []
        self._line: list[str] = []  # the pieces of the line being written
        self._gap = ""
        self._accent = ""
        self._math = False
        self._marks: list[bool] = []  # for each open list, whether its items have a bullet

    def text(self) -> str:
        n = 0
        while n < len(self._tokens):
            n = self._next(n)
        self._space(_LINE)
        return "\n".join(line for line in self._lines if line != "•")

    # --- writing -------------------------------------------------------------------------------

    def _write(self, text: str) -> None:
        if self._accent and text[0].isalpha():
            text = unicodedata.normalize("NFC", text[0] + self._accent) + text[1:]
        self._accent = ""
        if self._line:
            self._line.append(self._gap)
        self._line.append(text)
        self._gap = ""

    def _space(self, gap: str) -> None:
        """A space, a wide gap, a new line or an empty line. The widest one asked for counts."""
        if gap in (_LINE, "\n\n"):
            if self._line:
                self._lines.append("".join(self._line))
                self._line = []
            if gap != _LINE and self._lines and self._lines[-1]:
                self._lines.append("")
            self._gap = ""
        elif gap == _GAP or not self._gap:
            self._gap = gap

    # --- reading -------------------------------------------------------------------------------

    def _next(self, n: int) -> int:
        """Read the token at `n`. Returns where to go on."""
        token = self._tokens[n]
        if token[0] == "\\" and len(token) > 1:
            return self._command(n, token)
        if token.isspace():
            self._space("\n\n" if token.count("\n") > 1 else " ")
        elif token in ("{", "}", "[", "]"):
            if token in "[]" and n not in self._after:
                self._write(token)
            if n in self._after:
                self._space(self._after[n])
        elif token == "$":
            self._math = not self._math
        elif token == "_":
            if not self._math:
                self._write("_")
        else:
            word = _PLAIN.get(token, token)
            if word in (" ", _GAP):
                self._space(word)
            elif word:
                self._write(word)
        return n + 1

    def _command(self, n: int, token: str) -> int:
        name = token[1:]
        if not name[0].isalpha():
            return self._escaped(n, name)
        n += 1
        if name in _ACCENTS and self._skip(n) < len(self._tokens):
            self._accent = _ACCENTS[name]
            return self._skip(n)
        if name == "begin":
            return self._begin(n)
        if name == "end":
            name, n = self._name(n)
            if name in _LISTS and self._marks:
                self._marks.pop()
            self._space(_LINE)
            return n
        if name == "item":
            return self._item(n)
        plain = name.rstrip("*")
        if plain in _HEADINGS:
            self._space("\n\n")
            return self._arguments(n, (_LINE,))
        if name in _BULLETS:
            self._space(_LINE)
            self._write("•")
            self._space(" ")
        if name in ("vskip", "hskip", "kern"):  # its length has no braces
            return min(self._skip(n) + 1, len(self._tokens))
        if plain == "hspace":
            self._space(_GAP)
            return self._arguments(n, (HIDE,))
        if plain in _SYMBOLS:
            self._symbol(_SYMBOLS[plain])
            return self._after_symbol(n)
        return self._arguments(n, _ARGUMENTS.get(name, ()))

    def _escaped(self, n: int, char: str) -> int:
        if char == "\\":
            self._space(_LINE)
            return self._optional(n + 1)
        if char in _ACCENTS:
            self._accent = _ACCENTS[char]
        elif char in " ,;:\n\t":
            self._space(" ")
        elif char in "&%$#_{}":
            self._write(char)
        return n + 1

    def _symbol(self, text: str) -> None:
        if text in (_GAP, _LINE):
            self._space(text)
        elif text:
            self._write(text)

    def _after_symbol(self, n: int) -> int:
        # The space after a command only ends its name.
        return n + 1 if n < len(self._tokens) and self._tokens[n] == " " else n

    def _item(self, n: int) -> int:
        self._space(_LINE)
        if not self._marks or self._marks[-1]:
            self._write("•")
            self._space(" ")
        at = self._skip(n)
        if at < len(self._tokens) and self._tokens[at] == "[" and at in self._closes:
            self._after[at] = " "  # its own label: \item[Languages]
            self._after[self._closes[at]] = " "
            return at
        return n

    def _begin(self, n: int) -> int:
        name, n = self._name(n)
        if name in _UNREAD:
            while n < len(self._tokens):
                if self._tokens[n] == "\\end" and self._name(n + 1)[0] == name:
                    return self._name(n + 1)[1]
                n += 1
            return n
        self._space(_LINE)
        options = self._optional(n)
        if name in _LISTS:
            self._marks.append(not self._no_label(n, options))
        return self._arguments(options, _ENVIRONMENTS.get(name, ()))

    def _no_label(self, start: int, end: int) -> bool:
        """Jake's lists of jobs and skills say `label={}`: their items have no bullet."""
        words = "".join(self._tokens[start : min(end, start + 60)])
        return "label={}" in words.replace(" ", "")

    def _name(self, n: int) -> tuple[str, int]:
        """The short name in braces at `n`, and where it ends."""
        at = self._skip(n)
        end = self._closes.get(at)
        if end is None or end - at > 4 or self._tokens[at] != "{":
            return "", n
        return "".join(self._tokens[at + 1 : end]).strip(), end + 1

    def _skip(self, n: int) -> int:
        while n < len(self._tokens) and self._tokens[n].isspace():
            n += 1
        return n

    def _optional(self, n: int) -> int:
        """Past any [options] right after a command."""
        while n < len(self._tokens) and self._tokens[n] == "[" and n in self._closes:
            n = self._closes[n] + 1
        return n

    def _arguments(self, n: int, wanted: tuple[str | None, ...]) -> int:
        """Leave out the arguments that are not text, and note what comes after each other one."""
        shown = None
        at = self._optional(n)
        go_on = at
        for after in wanted:
            at = self._optional(self._skip(at))
            at = self._skip(at)
            if at >= len(self._tokens):
                break
            end = self._closes.get(at) if self._tokens[at] == "{" else None
            if end is None:
                if after is HIDE and self._tokens[at][0] == "\\":  # \setlength\tabcolsep{0pt}
                    end = at
                else:
                    break
            if after is not HIDE:
                self._after[end] = after
                shown = at if shown is None else shown
            at = end + 1
            if shown is None:
                go_on = at
        return go_on
