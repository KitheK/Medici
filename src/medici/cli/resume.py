"""The resume step of the review command: the user's facts and the posting in, one PDF page out.

The model only rewords: every employer, school, date and tool is checked against the facts
(``medici.resume``). The PDF goes to the folder the user names, and nothing else is written.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from medici.model import ModelClient, ModelError
from medici.posting import Posting
from medici.resume.compile import CompileError, PageLimitError
from medici.resume.compile.compiler import compile_pdf
from medici.resume.prompt.generate import generate_resume
from medici.resume.render.render import render_resume
from medici.resume.schema.facts import UserFacts
from medici.resume.schema.validate import ValidationError


def resume_name(posting: Posting) -> str:
    """``resume-<company>-<title>.pdf`` in plain letters, digits and dashes."""
    words = " ".join(filter(None, (posting.company, posting.title))) or "role"
    slug = re.sub(r"[^a-z0-9]+", "-", words.casefold()).strip("-")[:60].strip("-")
    return f"resume-{slug or 'role'}.pdf"


def _posting_text(posting: Posting) -> str:
    parts = (posting.title, posting.company, posting.team_text)
    return "\n".join(part for part in parts if part)


def resume_maker(facts: UserFacts, client: ModelClient, out_dir: Path) -> Callable[[Posting], str]:
    """``make_resume`` for ``Stages``: returns the PDF's path, or ``not made (why)``."""

    def make_resume(posting: Posting) -> str:
        try:
            document = generate_resume(facts, client, _posting_text(posting))
            tex = render_resume(document, contact=facts.contact, groups=facts.tool_groups)
            pdf = compile_pdf(tex)
        except PageLimitError:
            return "not made (it would take more than one page)"
        except CompileError as error:
            return f"not made ({error})"
        except (ModelError, ValidationError):
            return "not made (the model did not give a resume that matches your facts)"
        path = out_dir / resume_name(posting)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pdf)
        except OSError:
            return f"not made (the PDF could not be written to {out_dir})"
        return str(path.resolve())

    return make_resume
