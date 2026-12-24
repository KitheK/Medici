"""Typed schema for the user's own resume facts and generated resume JSON."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit


def _tuple_str(values: Sequence[Any] | None) -> tuple[str, ...]:
    if not values:
        return ()
    return tuple(str(v) for v in values)


def _required_str(data: Mapping[str, Any], key: str) -> str:
    value = data.get(key)
    if value is None or str(value).strip() == "":
        raise ValueError(f"missing or empty {key!r}")
    return str(value).strip()


EMAIL_SHAPE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
PHONE_SHAPE = re.compile(r"^\+?[0-9 ().-]{7,25}$")
MAX_CONTACT_LINKS = 3
EXPERIENCE_KINDS = ("internship", "co-op", "job", "volunteer")
PRESENT = "Present"  # the end date of a job the user still has


def _optional_str(data: Mapping[str, Any], key: str) -> str | None:
    value = data.get(key)
    return str(value).strip() or None if value is not None else None


def web_link(value: Any) -> str:
    text = str(value).strip()
    parts = urlsplit(text)
    if parts.scheme not in {"http", "https"} or not parts.hostname or any(map(str.isspace, text)):
        raise ValueError("each link must be an http or https address")
    return text


def _given(entry: object, *keys: str) -> dict[str, Any]:
    """The optional fields that hold something, as JSON. The rest are left out."""
    values = {key: getattr(entry, key) for key in keys}
    return {k: list(v) if isinstance(v, tuple) else v for k, v in values.items() if v}


@dataclass(frozen=True, slots=True)
class ContactFact:
    """The user's own name and how to reach them, for the resume heading. Never sent to a model.

    A name is needed with an email, phone or link. A city alone may have none.
    """

    name: str
    email: str | None = None
    phone: str | None = None
    links: tuple[str, ...] = ()
    city: str | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ContactFact:
        email = _optional_str(data, "email")
        if email and not EMAIL_SHAPE.match(email):
            raise ValueError("email must look like name@example.com")
        phone = _optional_str(data, "phone")
        if phone and not PHONE_SHAPE.match(phone):
            raise ValueError("phone may hold only digits, spaces and + ( ) . -")
        links = tuple(web_link(link) for link in data.get("links") or () if str(link).strip())
        if len(links) > MAX_CONTACT_LINKS:
            raise ValueError(f"at most {MAX_CONTACT_LINKS} links")
        city = _optional_str(data, "city")
        only_a_city = city and not (email or phone or links)
        name = (_optional_str(data, "name") or "") if only_a_city else _required_str(data, "name")
        return cls(name=name, email=email, phone=phone, links=links, city=city)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.email:
            out["email"] = self.email
        if self.phone:
            out["phone"] = self.phone
        if self.links:
            out["links"] = list(self.links)
        return out | _given(self, "city")


@dataclass(frozen=True, slots=True)
class EmployerFact:
    name: str
    title: str | None = None
    location: str | None = None
    start: str | None = None
    end: str | None = None
    bullets: tuple[str, ...] = ()
    kind: str | None = None  # one of EXPERIENCE_KINDS
    current: bool = False  # the user works there now, so there is no end date

    @property
    def shown_end(self) -> str | None:
        """The end date as a resume shows it."""
        return PRESENT if self.current else self.end

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> EmployerFact:
        return cls(
            name=_required_str(data, "name"),
            title=(str(data["title"]).strip() if data.get("title") else None),
            location=(str(data["location"]).strip() if data.get("location") else None),
            start=(str(data["start"]).strip() if data.get("start") else None),
            end=(str(data["end"]).strip() if data.get("end") else None),
            bullets=_tuple_str(data.get("bullets")),
            kind=_optional_str(data, "kind"),
            current=data.get("current") is True,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.title:
            out["title"] = self.title
        if self.location:
            out["location"] = self.location
        if self.start:
            out["start"] = self.start
        if self.end:
            out["end"] = self.end
        if self.bullets:
            out["bullets"] = list(self.bullets)
        return out | _given(self, "kind", "current")


@dataclass(frozen=True, slots=True)
class SchoolFact:
    name: str
    degree: str | None = None
    location: str | None = None
    start: str | None = None
    end: str | None = None
    expected: bool = False  # the end date is still to come
    awards: tuple[str, ...] = ()
    courses: tuple[str, ...] = ()

    @property
    def shown_end(self) -> str | None:
        """The end date as a resume shows it."""
        return f"Expected {self.end}" if self.expected and self.end else self.end

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SchoolFact:
        return cls(
            name=_required_str(data, "name"),
            degree=(str(data["degree"]).strip() if data.get("degree") else None),
            location=(str(data["location"]).strip() if data.get("location") else None),
            start=(str(data["start"]).strip() if data.get("start") else None),
            end=(str(data["end"]).strip() if data.get("end") else None),
            expected=data.get("expected") is True,
            awards=_tuple_str(data.get("awards")),
            courses=_tuple_str(data.get("courses")),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.degree:
            out["degree"] = self.degree
        if self.location:
            out["location"] = self.location
        if self.start:
            out["start"] = self.start
        if self.end:
            out["end"] = self.end
        return out | _given(self, "expected", "awards", "courses")


@dataclass(frozen=True, slots=True)
class ProjectFact:
    name: str
    start: str | None = None
    end: str | None = None
    tools: tuple[str, ...] = ()
    bullets: tuple[str, ...] = ()
    link: str | None = None  # printed on the resume; never sent to a model

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ProjectFact:
        return cls(
            name=_required_str(data, "name"),
            start=(str(data["start"]).strip() if data.get("start") else None),
            end=(str(data["end"]).strip() if data.get("end") else None),
            tools=_tuple_str(data.get("tools")),
            bullets=_tuple_str(data.get("bullets")),
            link=web_link(data["link"]) if data.get("link") else None,
        )

    def to_dict(self, *, with_link: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.start:
            out["start"] = self.start
        if self.end:
            out["end"] = self.end
        if self.tools:
            out["tools"] = list(self.tools)
        if self.bullets:
            out["bullets"] = list(self.bullets)
        return out | (_given(self, "link") if with_link else {})


@dataclass(frozen=True, slots=True)
class ToolGroups:
    """Which of the user's tools belong to a named group. Any other tool is in "other"."""

    languages: tuple[str, ...] = ()
    frameworks: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ToolGroups:
        return cls(
            languages=_tuple_str(data.get("languages")),
            frameworks=_tuple_str(data.get("frameworks")),
            tools=_tuple_str(data.get("tools")),
        )

    def to_dict(self) -> dict[str, Any]:
        return _given(self, "languages", "frameworks", "tools")


@dataclass(frozen=True, slots=True)
class UserFacts:
    employers: tuple[EmployerFact, ...]
    schools: tuple[SchoolFact, ...]
    tools: tuple[str, ...]  # every tool, whatever its group
    projects: tuple[ProjectFact, ...] = ()
    contact: ContactFact | None = None
    tool_groups: ToolGroups = ToolGroups()
    certificates: tuple[str, ...] = ()
    spoken_languages: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> UserFacts:
        employers_raw = data.get("employers")
        schools_raw = data.get("schools")
        tools_raw = data.get("tools")
        if not isinstance(employers_raw, list):
            raise ValueError("employers must be a list")
        if not isinstance(schools_raw, list):
            raise ValueError("schools must be a list")
        if not isinstance(tools_raw, list):
            raise ValueError("tools must be a list")
        projects_raw = data.get("projects") or []
        if not isinstance(projects_raw, list):
            raise ValueError("projects must be a list")
        return cls(
            employers=tuple(EmployerFact.from_dict(e) for e in employers_raw),
            schools=tuple(SchoolFact.from_dict(s) for s in schools_raw),
            tools=_tuple_str(tools_raw),
            projects=tuple(ProjectFact.from_dict(p) for p in projects_raw),
            contact=_contact(data.get("contact")),
            tool_groups=ToolGroups.from_dict(data.get("tool_groups") or {}),
            certificates=_tuple_str(data.get("certificates")),
            spoken_languages=_tuple_str(data.get("spoken_languages")),
        )

    def to_dict(self, *, with_contact: bool = False) -> dict[str, Any]:
        """The facts as JSON. `with_contact` gives everything, as it is stored.

        Without it, contact details and project links are left out, so what goes to a model
        (prompts call `to_dict()`) never holds the user's name, email, phone, city or links.
        """
        out: dict[str, Any] = {
            "employers": [e.to_dict() for e in self.employers],
            "schools": [s.to_dict() for s in self.schools],
            "tools": list(self.tools),
            "projects": [p.to_dict(with_link=with_contact) for p in self.projects],
            **_given(self, "certificates", "spoken_languages"),
        }
        if with_contact and self.contact:
            out["contact"] = self.contact.to_dict()
        if with_contact and self.tool_groups != ToolGroups():
            out["tool_groups"] = self.tool_groups.to_dict()
        return out


def _contact(raw: Any) -> ContactFact | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError("contact must be an object")
    given = [raw.get(key) for key in ("name", "email", "phone", "city")] + list(
        raw.get("links") or ()
    )
    if not any(str(value or "").strip() for value in given):
        return None
    return ContactFact.from_dict(raw)


@dataclass(frozen=True, slots=True)
class EducationEntry:
    school: str
    degree: str
    dates: str
    location: str | None = None
    awards: tuple[str, ...] = ()
    courses: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> EducationEntry:
        return cls(
            school=_required_str(data, "school"),
            degree=_required_str(data, "degree"),
            dates=_required_str(data, "dates"),
            location=(str(data["location"]).strip() if data.get("location") else None),
            awards=_tuple_str(data.get("awards")),
            courses=_tuple_str(data.get("courses")),
        )

    def to_dict(self, *, complete: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {
            "school": self.school,
            "degree": self.degree,
            "dates": self.dates,
        }
        if self.location:
            out["location"] = self.location
        return out | (_given(self, "awards", "courses") if complete else {})


@dataclass(frozen=True, slots=True)
class ExperienceEntry:
    employer: str
    title: str
    dates: str
    location: str | None = None
    bullets: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ExperienceEntry:
        return cls(
            employer=_required_str(data, "employer"),
            title=_required_str(data, "title"),
            dates=_required_str(data, "dates"),
            location=(str(data["location"]).strip() if data.get("location") else None),
            bullets=_tuple_str(data.get("bullets")),
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "employer": self.employer,
            "title": self.title,
            "dates": self.dates,
        }
        if self.location:
            out["location"] = self.location
        if self.bullets:
            out["bullets"] = list(self.bullets)
        return out


@dataclass(frozen=True, slots=True)
class ProjectEntry:
    name: str
    dates: str
    tools: tuple[str, ...] = ()
    bullets: tuple[str, ...] = ()
    link: str | None = None  # always copied from the user's facts, never written by a model

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ProjectEntry:
        return cls(
            name=_required_str(data, "name"),
            dates=_required_str(data, "dates"),
            tools=_tuple_str(data.get("tools")),
            bullets=_tuple_str(data.get("bullets")),
            link=_optional_str(data, "link"),
        )

    def to_dict(self, *, complete: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name, "dates": self.dates}
        if self.tools:
            out["tools"] = list(self.tools)
        if self.bullets:
            out["bullets"] = list(self.bullets)
        return out | (_given(self, "link") if complete else {})


@dataclass(frozen=True, slots=True)
class ResumeDocument:
    """Schema-valid resume JSON produced by the model (before LaTeX render)."""

    education: tuple[EducationEntry, ...]
    experience: tuple[ExperienceEntry, ...]
    skills: tuple[str, ...]
    projects: tuple[ProjectEntry, ...] = ()
    certificates: tuple[str, ...] = ()
    spoken_languages: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ResumeDocument:
        education_raw = data.get("education")
        experience_raw = data.get("experience")
        skills_raw = data.get("skills")
        if not isinstance(education_raw, list):
            raise ValueError("education must be a list")
        if not isinstance(experience_raw, list):
            raise ValueError("experience must be a list")
        if not isinstance(skills_raw, list):
            raise ValueError("skills must be a list")
        projects_raw = data.get("projects") or []
        if not isinstance(projects_raw, list):
            raise ValueError("projects must be a list")
        return cls(
            education=tuple(EducationEntry.from_dict(e) for e in education_raw),
            experience=tuple(ExperienceEntry.from_dict(e) for e in experience_raw),
            skills=_tuple_str(skills_raw),
            projects=tuple(ProjectEntry.from_dict(p) for p in projects_raw),
            certificates=_tuple_str(data.get("certificates")),
            spoken_languages=_tuple_str(data.get("spoken_languages")),
        )

    def to_dict(self, *, complete: bool = False) -> dict[str, Any]:
        """The resume as JSON.

        Without `complete` the fields added in E15-5 (awards, courses, certificates, spoken
        languages, project links) are left out: the app's resume editor refuses fields it does
        not know, until E15-10 adds them there.
        """
        out = {
            "education": [e.to_dict(complete=complete) for e in self.education],
            "experience": [e.to_dict() for e in self.experience],
            "skills": list(self.skills),
            "projects": [p.to_dict(complete=complete) for p in self.projects],
        }
        return out | (_given(self, "certificates", "spoken_languages") if complete else {})


def allowed_employers(facts: UserFacts) -> frozenset[str]:
    return frozenset(e.name for e in facts.employers)


def allowed_schools(facts: UserFacts) -> frozenset[str]:
    return frozenset(s.name for s in facts.schools)


def allowed_projects(facts: UserFacts) -> frozenset[str]:
    return frozenset(p.name for p in facts.projects)


def allowed_tools(facts: UserFacts) -> frozenset[str]:
    tools = {t.casefold() for t in facts.tools}
    for project in facts.projects:
        tools.update(t.casefold() for t in project.tools)
    return frozenset(tools)


def allowed_dates(facts: UserFacts) -> frozenset[str]:
    parts: set[str] = set()

    def add(value: str | None) -> None:
        if value and value.strip():
            parts.add(value.strip())

    for employer in facts.employers:
        add(employer.start)
        add(employer.shown_end)
    for school in facts.schools:
        add(school.start)
        add(school.end)
        add(school.shown_end)
    for project in facts.projects:
        add(project.start)
        add(project.end)
    return frozenset(parts)
