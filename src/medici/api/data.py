"""What Medici holds about the user: counts, download and delete (E15-8). The answers are
agreed in docs/frontend-plan.md."""

from __future__ import annotations

from typing import Any

from medici.api.schemas import not_available

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/data", "summary"),
    ("GET", "/api/data/export", "export"),
    ("POST", "/api/data/delete", "delete"),
)


def summary(_service: Any, _body: Any) -> Any:
    raise not_available("Your data")


def export(_service: Any, _body: Any) -> Any:
    raise not_available("Your data")


def delete(_service: Any, _body: Any) -> Any:
    raise not_available("Your data")
