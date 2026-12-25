"""What in the user's profile fits a role (E5-8). The answer is agreed in docs/resume-plan.md."""

from __future__ import annotations

from typing import Any

from medici.api.schemas import ApiError
from medici.resume import relevance
from medici.resume.schema.facts import ResumeDocument

ROUTES: tuple[tuple[str, str, str], ...] = (("GET", "/api/listings/{id}/fit", "get_fit"),)


def get_fit(service: Any, listing_id: int, _body: Any) -> Any:
    """Compare words, in code. No model is asked, and nothing is stored."""
    from medici.api.service import Answer

    with service._stages.connect() as conn:
        posting = _posting(service._live(conn, listing_id))
        facts = service._store.get_facts(conn)
    if not relevance.has_facts(facts):
        message = "Add your own facts first, so Medici can compare them with this role."
        raise ApiError(409, "facts_needed", message)
    return Answer(200, relevance.compare(facts, **posting).to_dict())


def could_leave_out(listing: Any, resume: ResumeDocument) -> list[str]:
    """For a resume that is too long: the points that share least with the posting."""
    return relevance.could_leave_out(resume, **_posting(listing))


def _posting(listing: Any) -> dict[str, Any]:
    raw = listing.raw
    return {"title": raw.title, "description": raw.description, "company": raw.company}
