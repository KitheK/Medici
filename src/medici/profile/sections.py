"""The six sections of the profile: how each is shown, checked and put into the saved facts.

The shapes are agreed in docs/frontend-plan.md. Every key is always there, in what is shown and in
what is saved: a missing one is refused, so a screen that forgets a field cannot erase it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace
from typing import Any

from medici.resume.schema.facts import (
    EMAIL_SHAPE,
    EXPERIENCE_KINDS,
    MAX_CONTACT_LINKS,
    PHONE_SHAPE,
    ContactFact,
    EmployerFact,
    ProjectFact,
    SchoolFact,
    ToolGroups,
    UserFacts,
    web_link,
)

NAMES = ("about", "education", "experience", "projects", "skills", "preferences")
DEFAULT_PREFERENCES: dict[str, Any] = {
    "places": [],
    "remote": "any",
    "show_words": [],
    "hide_words": [],
    "sign_off": "",
    "theme": "system",
}
NO_FACTS = UserFacts((), (), ())

_MAX_ITEMS = 100
_MAX_TEXT = 20_000  # as in the first facts form, so whatever it saved can be saved again
_MAX_SHORT = 200
_MAX_LINK = 2_000
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_LINK_HELP = "Each link must start with https://"


class SectionRefused(ValueError):
    """What was sent cannot be saved. `fields` says why for each path; no value is repeated."""

    def __init__(self, fields: Mapping[str, str]) -> None:
        super().__init__("the section was refused")
        self.fields = dict(fields)


# --- to show -----------------------------------------------------------------------------------


def shown(facts: UserFacts | None, preferences: Mapping[str, Any]) -> dict[str, Any]:
    facts = facts or NO_FACTS
    contact = facts.contact or ContactFact(name="")
    return {
        "about": {
            "name": contact.name,
            "email": contact.email or "",
            "phone": contact.phone or "",
            "city": contact.city or "",
            "links": list(contact.links),
        },
        "education": [
            {
                **_texts_of(school, "name", "degree", "location", "start", "end"),
                "expected": school.expected,
                "awards": list(school.awards),
                "courses": list(school.courses),
            }
            for school in facts.schools
        ],
        "experience": [
            {
                **_texts_of(job, "name", "title", "location", "start", "end"),
                "current": job.current,
                "kind": job.kind or "",
                "bullets": list(job.bullets),
            }
            for job in facts.employers
        ],
        "projects": [
            {
                **_texts_of(project, "name", "start", "end", "link"),
                "tools": list(project.tools),
                "bullets": list(project.bullets),
            }
            for project in facts.projects
        ],
        "skills": _skills_of(facts),
        "preferences": {
            key: preferences.get(key, default) for key, default in DEFAULT_PREFERENCES.items()
        },
    }


def _texts_of(fact: object, *keys: str) -> dict[str, str]:
    return {key: getattr(fact, key) or "" for key in keys}


def _skills_of(facts: UserFacts) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {"languages": [], "frameworks": [], "tools": [], "other": []}
    for tool in facts.tools:
        named = (name for name in groups if tool in getattr(facts.tool_groups, name, ()))
        groups[next(named, "other")].append(tool)
    return {
        **groups,
        "certificates": list(facts.certificates),
        "spoken": list(facts.spoken_languages),
    }


# --- to save -----------------------------------------------------------------------------------


def with_section(
    name: str, value: Any, facts: UserFacts | None, preferences: Mapping[str, Any]
) -> tuple[UserFacts | None, dict[str, Any]]:
    """The facts and preferences with one section replaced and every other one left alone."""
    check = _Check(name)
    if name == "preferences":
        chosen = _preferences(check, value)
        check.finish()
        return facts, chosen
    changed = _FACTS[name](check, value, facts or NO_FACTS)
    check.finish()
    return changed, dict(preferences)


class _Check:
    """Read one section, and collect everything that is wrong with it by path."""

    def __init__(self, section: str) -> None:
        self.section = section
        self.problems: dict[str, str] = {}

    def refuse(self, path: str, message: str) -> None:
        self.problems.setdefault(".".join(filter(None, (self.section, path))), message)

    def finish(self) -> None:
        if self.problems:
            raise SectionRefused(self.problems)

    def object(self, value: Any, path: str, keys: Sequence[str]) -> Mapping[str, Any]:
        """The value itself, or raise: nothing inside a wrong shape can be read."""
        if not isinstance(value, dict):
            self.refuse(path, "This must be an object")
        else:
            for key in keys:
                if key not in value:
                    self.refuse(f"{path}.{key}".lstrip("."), "This field was not sent")
            if set(value) - set(keys):
                self.refuse(path, "This has a field Medici does not know")
        self.finish()
        return value

    def items(self, value: Any, path: str = "") -> list[Any]:
        if not isinstance(value, list):
            self.refuse(path, "This must be a list")
        elif len(value) > _MAX_ITEMS:
            self.refuse(path, f"Up to {_MAX_ITEMS} items")
        else:
            return value
        return []

    def text(self, value: Any, path: str, limit: int = _MAX_TEXT) -> str:
        if not isinstance(value, str):
            self.refuse(path, "This must be text")
        elif len(value) > limit:
            self.refuse(path, "This is too long")
        elif any("\ud800" <= ch <= "\udfff" for ch in value):  # half a character: cannot be stored
            self.refuse(path, "This has a character that cannot be saved")
        else:
            return value.strip()
        return ""

    def texts(self, value: Any, path: str) -> tuple[str, ...]:
        found = (self.text(item, path) for item in self.items(value, path))
        return tuple(text for text in found if text)

    def flag(self, value: Any, path: str) -> bool:
        if not isinstance(value, bool):
            self.refuse(path, "This must be true or false")
        return value is True

    def choice(self, value: Any, path: str, allowed: Sequence[str]) -> str:
        if not isinstance(value, str) or value not in allowed:
            self.refuse(path, "Choose one of the listed answers")
            return ""
        return value

    def link(self, value: Any, path: str, kept: Collection[str | None]) -> str | None:
        """An https link. One in `kept`, saved before this rule, may stay as it is: otherwise
        nothing else in its section could be changed."""
        text = self.text(value, path, _MAX_LINK)
        if not text:
            return None
        try:
            if _CONTROL.search(text):
                raise ValueError
            link = web_link(text)
            if not link.lower().startswith("https://") and link not in kept:
                raise ValueError
            return link
        except ValueError:
            self.refuse(path, _LINK_HELP)
            return None


def _about(check: _Check, value: Any, facts: UserFacts) -> UserFacts:
    data = check.object(value, "", ("name", "email", "phone", "city", "links"))
    name, email, phone, city = (
        check.text(data[key], key, _MAX_SHORT) for key in ("name", "email", "phone", "city")
    )
    kept = facts.contact.links if facts.contact else ()
    links = [check.link(link, "links", kept) for link in check.items(data["links"], "links")]
    links = [link for link in links if link]
    if len(links) > MAX_CONTACT_LINKS:
        check.refuse("links", f"Up to {MAX_CONTACT_LINKS} links")
    if not name and (email or phone or links):
        check.refuse("name", "Enter your name")
    if email and not EMAIL_SHAPE.fullmatch(email):
        check.refuse("email", "Enter an address like name@example.com")
    if phone and not PHONE_SHAPE.fullmatch(phone):
        check.refuse("phone", "Use only digits, spaces and + ( ) . -")
    contact = ContactFact(name, email or None, phone or None, tuple(links), city or None)
    return replace(facts, contact=contact if name or city else None)


def _entries(
    check: _Check, value: Any, texts: Sequence[str], others: Sequence[str]
) -> list[tuple[str, Mapping[str, Any], dict[str, Any]]]:
    """Each item of a list as its position, what was sent, and its plain text fields."""
    found = []
    for n, item in enumerate(check.items(value)):
        data = check.object(item, str(n), ("name", *texts, *others))
        read = {key: check.text(data[key], f"{n}.{key}") or None for key in ("name", *texts)}
        if not read["name"]:
            check.refuse(f"{n}.name", "Enter a name")
            read["name"] = ""
        found.append((str(n), data, read))
    return found


def _education(check: _Check, value: Any, facts: UserFacts) -> UserFacts:
    schools = tuple(
        SchoolFact(
            **texts,
            expected=check.flag(data["expected"], f"{n}.expected"),
            awards=check.texts(data["awards"], f"{n}.awards"),
            courses=check.texts(data["courses"], f"{n}.courses"),
        )
        for n, data, texts in _entries(
            check,
            value,
            ("degree", "location", "start", "end"),
            ("expected", "awards", "courses"),
        )
    )
    return replace(facts, schools=schools)


def _experience(check: _Check, value: Any, facts: UserFacts) -> UserFacts:
    jobs = tuple(
        EmployerFact(
            **texts,
            bullets=check.texts(data["bullets"], f"{n}.bullets"),
            kind=check.choice(data["kind"], f"{n}.kind", ("", *EXPERIENCE_KINDS)) or None,
            current=check.flag(data["current"], f"{n}.current"),
        )
        for n, data, texts in _entries(
            check, value, ("title", "location", "start", "end"), ("current", "kind", "bullets")
        )
    )
    for n, job in enumerate(jobs):
        if job.current and job.end:
            check.refuse(f"{n}.end", "Leave this empty while you still work here")
    return replace(facts, employers=jobs)


def _projects(check: _Check, value: Any, facts: UserFacts) -> UserFacts:
    kept = {project.link for project in facts.projects}
    projects = tuple(
        ProjectFact(
            **texts,
            tools=check.texts(data["tools"], f"{n}.tools"),
            bullets=check.texts(data["bullets"], f"{n}.bullets"),
            link=check.link(data["link"], f"{n}.link", kept),
        )
        for n, data, texts in _entries(check, value, ("start", "end"), ("link", "tools", "bullets"))
    )
    return replace(facts, projects=projects)


def _skills(check: _Check, value: Any, facts: UserFacts) -> UserFacts:
    keys = ("languages", "frameworks", "tools", "other", "certificates", "spoken")
    data = check.object(value, "", keys)
    read = {key: check.texts(data[key], key) for key in keys}
    # A tool belongs to one group, the first that names it.
    seen: set[str] = set()
    for key in ("languages", "frameworks", "tools", "other"):
        fresh = [tool for tool in dict.fromkeys(read[key]) if tool not in seen]
        seen.update(fresh)
        read[key] = tuple(fresh)
    return replace(
        facts,
        tools=(*read["languages"], *read["frameworks"], *read["tools"], *read["other"]),
        tool_groups=ToolGroups(read["languages"], read["frameworks"], read["tools"]),
        certificates=read["certificates"],
        spoken_languages=read["spoken"],
    )


def _preferences(check: _Check, value: Any) -> dict[str, Any]:
    data = check.object(value, "", tuple(DEFAULT_PREFERENCES))
    sign_off = check.text(data["sign_off"], "sign_off", _MAX_SHORT)
    if _CONTROL.search(sign_off):
        check.refuse("sign_off", "Use one line")
    return {
        "places": list(check.texts(data["places"], "places")),
        "remote": check.choice(data["remote"], "remote", ("any", "remote", "on_site")),
        "show_words": list(check.texts(data["show_words"], "show_words")),
        "hide_words": list(check.texts(data["hide_words"], "hide_words")),
        "sign_off": sign_off,
        "theme": check.choice(data["theme"], "theme", ("light", "dark", "system")),
    }


_FACTS: dict[str, Callable[[_Check, Any, UserFacts], UserFacts]] = {
    "about": _about,
    "education": _education,
    "experience": _experience,
    "projects": _projects,
    "skills": _skills,
}
