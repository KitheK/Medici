"""The shared tools over a database file, with the fakes of the batch and draft tests.

Everyone here is invented. ``Bench.run`` calls a tool; ``Bench.agree`` also says yes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

from medici.batch.budget import Budget
from medici.batch.runner import FetcherPool
from medici.listings import store
from medici.listings.models import ListingPerson, RawListing
from medici.optout.service import PersonKey, is_person_suppressed, opt_out_person
from medici.resume.schema.facts import ContactFact, UserFacts
from medici.tools import NeedsConfirmation, build, database_at
from tests.batch.batch_fixture import COMPANY, HOSTS, NOW, Rig
from tests.drafts.draft_samples import FACTS, POSTING, answer

KEY = b"test-only-suppression-key-32-bytes-min!!"
NAME = "Wren Quill Talbot"
ME = ContactFact(
    name=NAME,
    email="wren.talbot@mail.example.test",
    phone="+1 416 555 0143",
    links=("https://wrentalbot.example.test/work", "https://github.com/wq-talbot"),
    city="Sampleton, ON",
)
MY_FACTS = replace(FACTS, contact=ME)
SIGN_OFF = "Cheers from Sampleton,"

RESUME = {
    "education": [
        {"school": "North Example University", "degree": "BSc Computer Science", "dates": "2028"}
    ],
    "experience": [
        {
            "employer": "Loominary Labs",
            "title": "Developer Intern",
            "dates": "May 2026 -- Aug 2026",
            "location": "Sampleville",
            "bullets": list(FACTS.employers[0].bullets),
        }
    ],
    "skills": ["Python", "Git"],
}


class Model:
    """Reads pages as the batch's model does, and gives set answers for everything else."""

    def __init__(self, reader: Any) -> None:
        self.reader, self.prompts = reader, []
        self.email: Any = answer()
        self.resume: Any = RESUME
        self.posting: Any = {}
        self.meanwhile = lambda: None  # what happens elsewhere while the model writes

    def complete_json(self, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.prompts.append(prompt)
        self.meanwhile()
        fields = schema["properties"]
        if "contacts" in fields:
            return self.reader.complete_json(prompt, schema)
        found = (
            self.email
            if "message" in fields
            else self.resume
            if "education" in fields
            else self.posting
        )
        if isinstance(found, Exception):
            raise found
        return found


def someone(name: str = "Marisol Quenby", **changes: Any) -> ListingPerson:
    values = {
        "id": None,
        "name": name,
        "role_text": "Technical Recruiter",
        "label": "recruiter",
        "confidence": "high",
        "source_url": f"https://{HOSTS[0]}/team/",
        "excerpt": f"{name}, Technical Recruiter",
        "company_confirmed": True,
        "email": None,
        "email_alternate": None,
        "email_sources": (),
        "no_guess_reason": "There are too few examples.",
    }
    return ListingPerson(**(values | changes))


@dataclass
class Bench:
    path: Path
    budget: Budget = field(default_factory=lambda: Budget(Decimal("100")))
    key: bytes | None = KEY
    rig: Rig = field(default_factory=Rig)

    def __post_init__(self) -> None:
        self.model = Model(self.rig.model)
        self.open = database_at(self.path)
        self.tools = build(
            self.open,
            now=lambda: NOW,
            budget=self.budget,
            make_tools=self._make_tools,
            client=self.model,
            pool=FetcherPool(self.rig.make_fetcher),
            opt_out_key=self._key,
        )

    def _key(self) -> bytes:
        if self.key is None:
            raise RuntimeError("no key")
        return self.key

    def _make_tools(self, conn, posting):
        return replace(
            self.rig.make_tools(conn, posting),
            client=self.model,
            is_suppressed=lambda who: is_person_suppressed(conn, who, key=KEY),
        )

    def run(self, name: str, /, **arguments: Any) -> Any:
        return self.tools[name].run(arguments)

    def agree(self, name: str, /, **arguments: Any) -> Any:
        asked = self.tools[name].run(arguments)
        assert isinstance(asked, NeedsConfirmation), asked
        return self.tools[name].run(arguments, True, digest=asked.digest)

    # --- what is in the database -------------------------------------------------------------

    def role(self, *people: ListingPerson, **changes: Any) -> int:
        """A role at the company of the draft tests, or as ``changes`` say. Returns its number."""
        with self.open() as conn:
            count = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
            values = {
                "source": "pasted",
                "company": POSTING.company,
                "title": POSTING.title,
                "url": f"https://jobs.example.test/{count}",
                "locations": ("Toronto, ON",),
                "posted_at": None,
                "company_domain": POSTING.domain,
                "description": POSTING.team_text,
            }
            row = RawListing(**(values | changes))
            assert store.add_listings(conn, [row], now=NOW).added == 1
            role_id = conn.execute("SELECT MAX(id) FROM listings").fetchone()[0]
            if people:
                store.save_people(conn, role_id, people, now=NOW)
        return role_id

    def brightloom(self, *people: ListingPerson) -> int:
        """A role at the company whose invented site can be read."""
        text = "Fleet Software builds the tools that run our robots. Python and data."
        return self.role(*people, company=COMPANY, company_domain=HOSTS[0], description=text)

    def people(self, role_id: int) -> list[ListingPerson]:
        with self.open() as conn:
            return store.list_people(conn, role_id, now=NOW)

    def save_facts(self, facts: UserFacts = MY_FACTS, **preferences: Any) -> None:
        with self.open() as conn:
            store.write_profile(conn, facts, {"sign_off": SIGN_OFF, **preferences})

    def draft(self, role_id: int, kind: str) -> Any:
        with self.open() as conn:
            return store.get_draft(conn, role_id, kind, now=NOW)

    def save_draft(self, role_id: int, kind: str, content: Any) -> None:
        with self.open() as conn:
            store.save_draft(conn, role_id, kind, content, now=NOW)

    def opt_out(self, **who: Any) -> None:
        """Record it, and put back what was deleted: as if it had missed what was saved."""
        with self.open() as conn:
            rows = [tuple(row) for row in conn.execute("SELECT * FROM listing_people")]
            opt_out_person(conn, PersonKey(**who), key=KEY)
            conn.execute("DELETE FROM listing_people")
            conn.executemany(f"INSERT INTO listing_people VALUES ({','.join('?' * 14)})", rows)
            conn.commit()


def told(result: Any) -> str:
    """Everything a caller can read of a result or a question."""
    if isinstance(result, NeedsConfirmation):
        # Random hex digits, which can look like part of a phone number by chance.
        assert re.fullmatch("[0-9a-f]{64}", result.digest) and result.digest not in repr(result)
        return "\n".join((result.question, result.where, repr(result)))
    return json.dumps(result, ensure_ascii=False)
