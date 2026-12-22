"""The limit on how many people are shown per job."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from medici.scoring.score import ScoredContact

MAX_RECRUITERS = 1
MAX_TEAM = 2


def apply_cap(ranked: Iterable[ScoredContact]) -> list[ScoredContact]:
    """Keep the first recruiter and the first two team members, recruiter first."""
    people = list(ranked)
    recruiters = [p for p in people if p.label == "recruiter"]
    team = [p for p in people if p.label == "team"]
    return recruiters[:MAX_RECRUITERS] + team[:MAX_TEAM]
