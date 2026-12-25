"""Small resume files made in code. Everyone in them is invented."""

from __future__ import annotations

import io
import zipfile
import zlib

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
RELATIONS = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
LIST = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'


def run(text: str, look: str = "") -> str:
    return f'<w:r><w:rPr>{look}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'


def para(*runs: str, look: str = "") -> str:
    inside = "".join(one if one.startswith("<") else run(one) for one in runs)
    return f"<w:p><w:pPr>{look}</w:pPr>{inside}</w:p>"


def table(*rows: tuple[str, ...]) -> str:
    cells = ("".join(f"<w:tc>{cell}</w:tc>" for cell in row) for row in rows)
    return "<w:tbl>" + "".join(f"<w:tr>{row}</w:tr>" for row in cells) + "</w:tbl>"


def part(root: str, inside: str) -> str:
    return f'<w:{root} xmlns:w="{W}" xmlns:mc="{MC}">{inside}</w:{root}>'


def zipped(parts: dict[str, str | bytes], how: int = zipfile.ZIP_DEFLATED) -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", how) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return file.getvalue()


def word(body: str, **more: str) -> bytes:
    """A .docx. `more` adds parts, such as header1="..."."""
    parts = {f"word/{name}.xml": content for name, content in more.items()}
    return zipped({"word/document.xml": part("document", f"<w:body>{body}</w:body>"), **parts})


def stream(content: bytes, extra: bytes = b"") -> bytes:
    head = b"<< /Length %d %s >>" % (len(content), extra)
    return head + b"\nstream\n" + content + b"\nendstream"


def pdf(*pages: bytes, packed: bool = False) -> bytes:
    """A PDF with these page contents, in Helvetica."""
    kids = b" ".join(b"%d 0 R" % (4 + 2 * n) for n in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(pages)),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for n, content in enumerate(pages):
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R"
            b" /Resources << /Font << /F1 3 0 R >> >> >>" % (5 + 2 * n)
        )
        flate = b"/Filter /FlateDecode"
        objects.append(stream(zlib.compress(content), flate) if packed else stream(content))
    out, places = b"%PDF-1.4\n", []
    for number, one in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, one)
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % place for place in places)
    end = b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
    return out + end % (len(objects) + 1, start)


def page(*lines: str) -> bytes:
    """The content of a page with these lines from top to bottom."""
    out = b"BT /F1 11 Tf 14 TL 72 720 Td\n"
    for line in lines:
        safe = line.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(")
        out += b"(%s) Tj T*\n" % safe.replace(b")", b"\\)")
    return out + b"ET"
