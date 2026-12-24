"""The user's own keys (E15-4). The answers are agreed in docs/frontend-plan.md."""

from __future__ import annotations

from typing import Any

from medici.api.schemas import not_available

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/keys", "list_keys"),
    ("PUT", "/api/keys/{name}", "save_key"),
    ("POST", "/api/keys/{name}/test", "test_key"),
    ("POST", "/api/keys/{name}/create", "create_key"),
    ("POST", "/api/keys/{name}/delete", "delete_key"),
)


def list_keys(_service: Any, _body: Any) -> Any:
    raise not_available("Adding keys here")


def save_key(_service: Any, _name: str, _body: Any) -> Any:
    raise not_available("Adding keys here")


def test_key(_service: Any, _name: str, _body: Any) -> Any:
    raise not_available("Adding keys here")


def create_key(_service: Any, _name: str, _body: Any) -> Any:
    raise not_available("Adding keys here")


def delete_key(_service: Any, _name: str, _body: Any) -> Any:
    raise not_available("Adding keys here")
