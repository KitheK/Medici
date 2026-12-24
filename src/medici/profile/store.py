"""Read the profile, and save one section of it."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from medici.listings.store import read_profile, write, write_profile
from medici.profile.sections import with_section
from medici.resume.schema.facts import UserFacts


class ChangedElsewhere(Exception):
    """The profile was saved after the version this save started from."""


@dataclass(frozen=True, slots=True)
class Profile:
    version: int
    facts: UserFacts | None
    preferences: dict[str, Any]


def load(conn: sqlite3.Connection) -> Profile:
    facts, preferences, version = read_profile(conn)
    return Profile(version, facts, preferences)


def save_section(conn: sqlite3.Connection, name: str, value: Any, *, version: int) -> Profile:
    """Replace one section, or raise ``ChangedElsewhere`` or ``SectionRefused`` and save nothing.

    The write lock is held from the version check to the save, so of two saves that start from the
    same version only the first succeeds.
    """
    with write(conn):
        saved = load(conn)
        if saved.version != version:
            raise ChangedElsewhere
        facts, preferences = with_section(name, value, saved.facts, saved.preferences)
        return Profile(write_profile(conn, facts, preferences), facts, preferences)
