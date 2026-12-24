"""Walk and clean the text of a resume. Shared by the checks and the PDF."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Iterator

from medici.resume.schema.facts import ResumeDocument

# What pdfLaTeX prints with T1 Latin Modern, beyond ASCII: measured by compiling each character
# with MiKTeX 25.12. Used only to explain problems, never to change or refuse text by itself.
_PRINTABLE = frozenset(
    "¡¢£¤¥¦§¨©ª«¬®¯°±²³´µ¶·¸¹º»¼½¾¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ×ØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõö÷øùúûüýþÿ"
    "ĀāĂăĄąĆćĈĉĊċČčĎďĐđĒēĔĕĖėĘęĚěĜĝĞğĠġĢģĤĥĨĩĪīĬĭĮįİıĲĳĴĵĶķĹĺĻļĽľŁłŃńŅņŇňŊŋŌōŎŏŐőŒœŔŕŖŗŘřŚśŜŝŞşŠš"
    "ŢţŤťŨũŪūŬŭŮůŰűŲųŴŵŶŷŸŹźŻżŽžƒǍǎǏǐǑǒǓǔǢǣǦǧǨǩǪǫǰǴǵȘșȚțȲȳḂḃḍḞḟḠḡḥḰḱḷṃṅṇṛṣṭẎẏẐẑẞỲỳ"
    "‐‑‒–—―‖‘’‚“”„†‡•…‰‱‹›※‽⁄⁎⁒₡₤₦₩₫€₱℃№℗℞℠™Ω℧℮←↑→↓␣◦◯♪⟨⟩ﬀﬁﬂﬃﬄ"
)


def clean(text: str) -> str:
    """One line, single spaces, composed accents, and no control or invisible characters."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    return "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf"))


def unprintable(text: str) -> list[str]:
    """Characters of *text* the PDF fonts lack, each once, in order."""
    return list(dict.fromkeys(ch for ch in clean(text) if ch > "~" and ch not in _PRINTABLE))


def places(doc: ResumeDocument) -> Iterator[tuple[str, str]]:
    """Every piece of text with where it is, such as `Experience 2, bullet 1`.

    `check_edits` puts the same place before the first ": " of each warning.
    """
    for n, school in enumerate(doc.education, 1):
        here = f"Education {n}"
        yield f"{here}, school", school.school
        yield f"{here}, degree", school.degree
        yield f"{here}, dates", school.dates
        yield f"{here}, location", school.location or ""
        yield from _numbered(f"{here}, award", school.awards)
        yield from _numbered(f"{here}, course", school.courses)
    for n, job in enumerate(doc.experience, 1):
        here = f"Experience {n}"
        yield f"{here}, employer", job.employer
        yield f"{here}, title", job.title
        yield f"{here}, dates", job.dates
        yield f"{here}, location", job.location or ""
        for m, bullet in enumerate(job.bullets, 1):
            yield f"{here}, bullet {m}", bullet
    for n, project in enumerate(doc.projects, 1):
        here = f"Project {n}"
        yield f"{here}, name", project.name
        yield f"{here}, dates", project.dates
        yield f"{here}, link", project.link or ""
        for m, tool in enumerate(project.tools, 1):
            yield f"{here}, tool {m}", tool
        for m, bullet in enumerate(project.bullets, 1):
            yield f"{here}, bullet {m}", bullet
    yield from _numbered("Skill", doc.skills)
    yield from _numbered("Certificate", doc.certificates)
    yield from _numbered("Spoken language", doc.spoken_languages)


def _numbered(place: str, texts: Iterable[str]) -> Iterator[tuple[str, str]]:
    for n, text in enumerate(texts, 1):
        yield f"{place} {n}", text
