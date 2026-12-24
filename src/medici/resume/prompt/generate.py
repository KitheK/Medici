"""Call the model client and validate resume output against user facts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from medici.model.client import ModelClient, ModelError
from medici.resume.prompt.bullets import validate_bullet_content
from medici.resume.prompt.prompt import RESUME_JSON_SCHEMA, build_resume_prompt, format_dates
from medici.resume.schema.facts import (
    EducationEntry,
    ExperienceEntry,
    ProjectEntry,
    ResumeDocument,
    UserFacts,
)
from medici.resume.schema.validate import ValidationError, validate_resume


def facts_to_resume_document(facts: UserFacts) -> ResumeDocument:
    """Deterministic baseline resume JSON built only from user facts (no model)."""
    education = tuple(
        EducationEntry(
            school=school.name,
            degree=school.degree or "",
            dates=format_dates(school.start, school.shown_end),
            location=school.location,
            awards=school.awards,
            courses=school.courses,
        )
        for school in facts.schools
    )
    experience = tuple(
        ExperienceEntry(
            employer=employer.name,
            title=employer.title or "",
            dates=format_dates(employer.start, employer.shown_end),
            location=employer.location,
            bullets=employer.bullets,
        )
        for employer in facts.employers
    )
    projects = tuple(
        ProjectEntry(
            name=project.name,
            dates=format_dates(project.start, project.end),
            tools=project.tools,
            bullets=project.bullets,
            link=project.link,
        )
        for project in facts.projects
    )
    return ResumeDocument(
        education=education,
        experience=experience,
        skills=facts.tools,
        projects=projects,
        certificates=facts.certificates,
        spoken_languages=facts.spoken_languages,
    )


def _with_links(doc: ResumeDocument, facts: UserFacts) -> ResumeDocument:
    """Add the user's own project links. The model is never given one, so it cannot write them."""

    def link(entry: ProjectEntry) -> str | None:
        same = [project for project in facts.projects if project.name == entry.name]
        if len(same) > 1:  # two projects with one name: only the dates tell them apart
            same = [p for p in same if format_dates(p.start, p.end) == entry.dates]
        return same[0].link if len(same) == 1 else None

    return replace(doc, projects=tuple(replace(p, link=link(p)) for p in doc.projects))


def generate_resume(
    facts: UserFacts | Mapping[str, object],
    client: ModelClient,
    posting: str | None = None,
) -> ResumeDocument:
    """Return schema- and fact-valid resume JSON from the model."""
    user = facts if isinstance(facts, UserFacts) else UserFacts.from_dict(facts)
    prompt = build_resume_prompt(user, posting)
    last_error: Exception | None = None
    for _ in range(2):
        try:
            raw = client.complete_json(prompt, RESUME_JSON_SCHEMA)
            doc = ResumeDocument.from_dict(raw)
            validate_resume(doc, user)
            validate_bullet_content(doc, user)
        except ValidationError as exc:
            last_error = exc
            continue
        except (ValueError, TypeError, KeyError) as exc:
            parse_error = ModelError("model returned malformed resume JSON")
            parse_error.__cause__ = exc
            last_error = parse_error
            continue
        except ModelError as exc:
            last_error = exc
            continue
        return _with_links(doc, user)
    if isinstance(last_error, ValidationError):
        raise last_error
    if last_error is not None:
        raise last_error
    raise ModelError("model returned unusable resume JSON")