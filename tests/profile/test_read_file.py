"""An uploaded resume as text: what comes out, and what is refused. Everyone here is invented."""

from __future__ import annotations

import time
import zipfile

import pytest
import resume_files as made
from resume_files import LIST, para, part, run, table, word

from medici.profile.read_file import MAX_FILE, Unreadable, read_file

MARKER = "Zanzibariform"


def refusal(data: bytes) -> str:
    with pytest.raises(Unreadable) as caught:
        read_file(data)
    assert MARKER not in str(caught.value)
    assert caught.value.__cause__ is None
    return str(caught.value)


# --- plain text and what the file is ----------------------------------------------------------


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_is_read_in_the_usual_encodings(encoding):
    found = read_file("Wren Talbot\r\n• Café – tester".encode(encoding))
    assert (found.text, found.kind, found.shortened) == (
        "Wren Talbot\n• Café – tester",
        "text",
        False,
    )


def test_long_text_is_cut_at_the_end_of_a_line():
    line = "Tested looms at Larkspur Mill"
    found = read_file("\n".join([line] * 1000).encode())
    assert found.shortened and 9_900 < len(found.text) <= 10_000
    assert set(found.text.split("\n")) == {line}


def test_one_huge_line_is_cut_too():
    assert read_file(b"Wren\n" + b"a" * 4_000_000).text == "Wren\n" + "a" * 9_995
    words = read_file(b"looms " * 500_000).text
    assert len(words) <= 10_000 and words.endswith("looms")


@pytest.mark.parametrize(
    ("data", "said"),
    [
        (b"", "empty"),
        (b" \n\t ", "empty"),
        (b"-- \n --", "no text"),
        (b"a" * (MAX_FILE + 1), "too big"),
        (b"\x89PNG\r\n\x1a\n\x00\x00", "does not read this kind"),
        (b"MZ\x90\x00\x03", "does not read this kind"),
        (b"{\\rtf1 " + MARKER.encode() + b"}", "rich text"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "WordDocument".encode("utf-16-le"), "older Word"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "EncryptedPackage".encode("utf-16-le"), "locked"),
        (made.zipped({"xl/workbook.xml": MARKER}), "does not read this kind"),
    ],
)
def test_other_files_get_a_message_of_their_own(data, said):
    assert said in refusal(data)


# --- Word -------------------------------------------------------------------------------------


def test_word_is_read_in_order_with_its_bullets():
    data = word(
        para("Experience")
        + para("Larkspur Mill", "<w:r><w:tab/></w:r>", "2025", look="<w:tabs><w:tab/></w:tabs>")
        + para("Tested ", "looms", look=LIST)
        + para("Mended", "<w:r><w:br/></w:r>", "nets", look=LIST)
        + para("Plain", look='<w:numPr><w:numId w:val="0"/></w:numPr>')
        + table((para("Saltmarsh University"), para("2023 to 2027")))
        + table((para("Skills") + para("Python"), para("Projects") + para("Tidepool")))
    )
    found = read_file(data)
    assert found.kind == "word"
    assert found.text.split("\n") == [
        "Experience",
        "Larkspur Mill  2025",
        "• Tested looms",
        "• Mended",
        "nets",
        "Plain",
        "Saltmarsh University  2023 to 2027",
        "Skills",
        "Python",
        "Projects",
        "Tidepool",
    ]


def test_word_headers_come_first_and_text_boxes_after_their_paragraph_once():
    box = f"<w:txbxContent>{para('Python')}{para('Flask')}</w:txbxContent>"
    both = (
        f"<mc:AlternateContent><mc:Choice>{box}</mc:Choice>"
        f"<mc:Fallback>{box}</mc:Fallback></mc:AlternateContent>"
    )
    header = part("hdr", para("Wren Talbot"))
    data = word(
        para("Skills", f"<w:r>{both}</w:r>") + para("Experience"), header1=header, header2=header
    )
    assert read_file(data).text == "Wren Talbot\n\nSkills\nPython\nFlask\nExperience"


def test_word_leaves_out_what_word_does_not_show():
    data = word(
        para(
            "Tester",
            f"<w:del><w:r><w:delText>{MARKER}</w:delText></w:r></w:del>",
            f"<w:moveFrom>{run(MARKER)}</w:moveFrom>",
            f"<w:r><w:instrText>{MARKER}</w:instrText></w:r>",
            run(MARKER, look="<w:vanish/>"),
            run(" 2025", look='<w:vanish w:val="0"/>'),
        )
    )
    assert read_file(data).text == "Tester 2025"


def test_word_knows_list_styles_and_what_they_are_based_on():
    def style(name, inside):
        return f'<w:style w:styleId="{name}">{inside}</w:style>'

    styles = part(
        "styles",
        style("Points", f"<w:pPr>{LIST}</w:pPr>")
        + style("More", '<w:basedOn w:val="Points"/>')
        + style("Round", '<w:basedOn w:val="Trip"/>')
        + style("Trip", '<w:basedOn w:val="Round"/>')
        + style("Heading1", f'<w:pPr>{LIST}<w:outlineLvl w:val="0"/></w:pPr>'),
    )
    body = "".join(
        para(name, look=f'<w:pStyle w:val="{name}"/>')
        for name in ("Heading1", "Points", "More", "Round")
    )
    assert read_file(word(body, styles=styles)).text == "Heading1\n• Points\n• More\nRound"


def test_word_text_can_have_another_place_in_the_file():
    kind = f"{made.OFFICE}/officeDocument"
    link = f'<Relationship Id="a" Type="{kind}" Target="/word/document2.xml"/>'
    parts = {
        "_rels/.rels": f'<Relationships xmlns="{made.RELATIONS}">{link}</Relationships>',
        "word/document2.xml": part("document", f"<w:body>{para('Wren')}</w:body>"),
    }
    assert read_file(made.zipped(parts)).text == "Wren"


def test_word_entities_are_refused():
    body = part("document", f"<w:body>{para('&a;')}</w:body>")
    for inside in (f'<!ENTITY a "{MARKER}">', '<!ENTITY a SYSTEM "file:///etc/passwd">', ""):
        data = made.zipped({"word/document.xml": f"<!DOCTYPE d [{inside}]>{body}"})
        assert "damaged" in refusal(data)


@pytest.mark.parametrize(
    "data",
    [
        word(para(MARKER))[:-40],
        word(para(MARKER))[:60],
        word(f"<w:p>{MARKER}"),
        made.zipped({"word/document.xml": b"\xff\x00" * 50}),
        made.zipped({"word/document.xml": MARKER * 9}, zipfile.ZIP_BZIP2),
        b"PK\x03\x04" + MARKER.encode() * 9,
    ],
)
def test_a_damaged_word_file_says_so(data):
    assert "damaged" in refusal(data)


def test_a_word_file_with_a_zip_password_is_locked():
    data = bytearray(word(para(MARKER)))
    data[6] |= 1
    data[data.index(b"PK\x01\x02") + 8] |= 1
    assert "locked" in refusal(bytes(data))


def test_word_bombs_stop_early(monkeypatch):
    start = time.monotonic()
    assert "far more" in refusal(word(" " * 60_000_000))
    assert "far more" in refusal(word(para("a"), styles=" " * 60_000_000))
    assert "far more" in refusal(word("<w:p>" * 100_000 + "</w:p>" * 100_000))
    assert "far more" in refusal(made.zipped(dict.fromkeys(map(str, range(2_001)), "")))
    assert time.monotonic() - start < 10


def test_word_does_not_believe_the_size_a_header_claims():
    data = bytearray(word(" " * 60_000_000))
    at = data.index(b"PK\x01\x02") + 24
    data[at : at + 4] = (10).to_bytes(4, "little")
    assert refusal(bytes(data))


# --- LaTeX ------------------------------------------------------------------------------------

JAKES = r"""
\documentclass[letterpaper,11pt]{article}
\newcommand{\resumeItem}[1]{\item\small{{#1 \vspace{-2pt}}}}
% \begin{document} is not here
\begin{document}
\begin{center}
    \textbf{\Huge \scshape Wren Talbot} \\ \vspace{1pt}
    \small 902-555-0144 $|$ \href{mailto:wren@example.test}{\underline{wren@example.test}}
\end{center}
%-----------EXPERIENCE-----------
\section{Experience}
  \resumeSubHeadingListStart
    \resumeSubheading
      {Tester}{June 2025 -- Present}
      {Larkspur Mill}{Truro, NS}
      \resumeItemListStart
        \resumeItem{Cut the time by 40\% with \textbf{C\#} \& R\'esum\'{e} tools} % a note
        \resumeItem{Wrote
           ``state-of-the-art'' tests}
      \resumeItemListEnd
    \resumeProjectHeading
      {\textbf{Tidepool} $|$ \emph{Python, Flask}}{2024}
  \resumeSubHeadingListEnd
\section{Technical Skills}
 \begin{itemize}[leftmargin=0.15in, label={}]
    \small{\item{
     \textbf{Languages}{: Java, my\_sql} \\
     \textbf{Tools}{: Git}
    }}
 \end{itemize}
\begin{itemize} \item[Spoken] Welsh \item Fran\c{c}ais \end{itemize}
\end{document}
"""


def test_a_jakes_format_file_reads_as_a_resume():
    found = read_file(JAKES.encode())
    assert found.kind == "latex"
    assert found.text == "\n".join(
        [
            "Wren Talbot",
            "902-555-0144 | wren@example.test",
            "",
            "Experience",
            "Tester  June 2025 – Present",
            "Larkspur Mill  Truro, NS",
            "• Cut the time by 40% with C# & Résumé tools",
            '• Wrote "state-of-the-art" tests',
            "Tidepool | Python, Flask  2024",
            "",
            "Technical Skills",
            "Languages: Java, my_sql",
            "Tools: Git",
            "• Spoken Welsh",
            "• Français",
        ]
    )


def test_latex_is_never_run_and_opens_nothing(tmp_path):
    secret = tmp_path / "secret.tex"
    secret.write_text(MARKER, encoding="utf-8")
    source = rf"\section{{A}} \input{{{secret.as_posix()}}} \write18{{ls}} \def\x{{\x\x}}\x B"
    text = read_file(source.encode()).text
    assert MARKER not in text and text.startswith("A\n") and text.endswith("B")


@pytest.mark.parametrize(
    "piece",
    ["\\a[", "{", "}", "[", "]", "$", "\\'", "\\item[", "\\begin{itemize}[", "\\begin{comment}"]
    + ["a-", "%\n", "\\foo %\n", "\\resumeSubheading{", "\\href{a}{", "\\begin ", "\\"],
)
def test_latex_built_to_be_slow_is_not(piece):
    start = time.monotonic()
    read_file(b"\\section{A}\n" + piece.encode() * (4_000_000 // len(piece)))
    assert time.monotonic() - start < 5
