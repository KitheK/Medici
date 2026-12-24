"""The profile, section by section (E15-5, E15-8, E15-9). The answers are agreed in
docs/frontend-plan.md."""

from __future__ import annotations

from typing import Any

from medici.api.schemas import not_available

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/profile", "get_profile"),
    ("PUT", "/api/profile/{name}", "save_section"),
    ("GET", "/api/profile/preview.pdf", "preview"),
    ("POST", "/api/profile/suggest", "suggest"),
)


def get_profile(_service: Any, _body: Any) -> Any:
    raise not_available("The new profile")


def save_section(_service: Any, _name: str, _body: Any) -> Any:
    raise not_available("The new profile")


def preview(_service: Any, _body: Any) -> Any:
    raise not_available("The new profile")


def suggest(_service: Any, _body: Any) -> Any:
    raise not_available("The new profile")
