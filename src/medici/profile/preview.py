"""The user's facts as a resume, exactly as entered. No model is asked."""

from __future__ import annotations

from medici.profile.ready import resume_needs
from medici.resume.compile import CompileError
from medici.resume.compile.compiler import find_engine
from medici.resume.prompt.generate import facts_to_resume_document
from medici.resume.schema.facts import ResumeDocument, UserFacts


class FactsMissing(Exception):
    """A resume needs more facts. `messages` say which, for the user to read."""

    def __init__(self, messages: tuple[str, ...]) -> None:
        super().__init__("facts are missing")
        self.messages = messages


def resume_of(facts: UserFacts | None) -> ResumeDocument:
    needs = resume_needs(facts)
    if needs or facts is None:
        raise FactsMissing(tuple(need["message"] for need in needs))
    return facts_to_resume_document(facts)


def latex_is_missing() -> bool:
    try:
        find_engine()
    except CompileError:
        return True
    return False
