"""Made-up answers, so the command can be tried for free. Everyone here is invented."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from medici.compare.run import FACTS
from medici.contacts import Contact
from medici.discovery.search import Citation, SearchAnswer, SearchClient
from medici.model import FakeModelClient, ModelClient
from medici.model.providers import Provider
from medici.posting import Posting
from medici.resume.prompt.generate import facts_to_resume_document

_TITLE = re.compile(r'"job_title": "([^"\\]*)"')
_NAME, _ROLE = "Tamsin Rook", "Talent Acquisition Specialist"
_EMAIL = (
    "I'm a student at Example Lake University, and I'm writing about an internship on your team. At"
    " Quillmark Logistics I built a Python service that cut route planning time by a third. I also"
    " moved 14 nightly reports from spreadsheets to PostgreSQL, so people could check the numbers"
    " before the morning meeting.\n\nI'd like to do more work like that, and this role looks close"
    " to it. I've used Linux and Python in most of my course projects too, mostly for small tools"
    " that other students asked for.\n\nCould you tell me who I should talk to about it?"
)


class _Search:
    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:
        company = prompt.split("\nCompany: ", 1)[-1].split("\n", 1)[0]
        quote = f"{_NAME} is a {_ROLE} at {company}."
        cited = Citation("https://profiles.example.test/tamsin-rook", f"{_NAME} - {company}", quote)
        return SearchAnswer(f"PERSON | {_NAME} | {_ROLE} | CURRENT", (cited,), 1)


class _Writer(FakeModelClient):
    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if "subject" in schema["properties"]:
            title = _TITLE.search(prompt)
            return {
                "subject": f"Question about the {title[1] if title else 'role'} role",
                "message": _EMAIL,
            }
        return facts_to_resume_document(FACTS).to_dict()


def clients(provider: Provider) -> tuple[ModelClient, Callable[[], SearchClient] | None]:
    return _Writer(), (_Search if provider.search else None)


def nobody_opted_out(_contact: Contact, _posting: Posting) -> bool:
    return False
