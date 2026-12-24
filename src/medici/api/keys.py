"""The user's own keys. No answer here ever holds any part of one.

The answers are agreed in docs/frontend-plan.md.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from medici.api.schemas import ApiError, not_available

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/keys", "list_keys"),
    ("PUT", "/api/keys/{name}", "save_key"),
    ("POST", "/api/keys/{name}/test", "test_key"),
    ("POST", "/api/keys/{name}/create", "create_key"),
    ("POST", "/api/keys/{name}/delete", "delete_key"),
)
_STATUS = {"unknown": 404, "invalid": 422}  # anything else refused is 409


@contextmanager
def _keys(service: Any) -> Iterator[Any]:
    """The key store, with its refusals turned into answers."""
    keys = service._stages.keys
    if keys is None:
        raise not_available("Adding keys here")
    try:
        yield keys
    except keys.refused as error:
        fields = {"value": str(error)} if error.code == "invalid" else None
        raise ApiError(_STATUS.get(error.code, 409), error.code, str(error), fields) from None
    except keys.store_error:
        raise ApiError(
            500, "not_saved", "Medici could not use its key folder, so nothing was changed."
        ) from None


def _has_opt_outs(service: Any, keys: Any) -> bool:
    with service._stages.connect() as conn:
        return keys.has_opt_outs(conn)


def _payload(key: Any) -> dict[str, Any]:
    return {"name": key.name, "state": key.state, "from": key.source}


def _changed(service: Any, change: Callable[[Any], Any]) -> Any:
    from medici.api.service import Answer

    with _keys(service) as keys:
        return Answer(200, {"key": _payload(change(keys))})


def list_keys(service: Any, _body: Any) -> Any:
    from medici.api.service import Answer

    with _keys(service) as keys:
        exist = _has_opt_outs(service, keys)
        found = [_payload(keys.state(name, opt_outs_exist=exist)) for name in keys.names]
        return Answer(200, {"keys": found})


def save_key(service: Any, name: str, body: Any) -> Any:
    value = body.get("value") if isinstance(body, dict) else None
    return _changed(service, lambda keys: keys.save(name, value))


def test_key(service: Any, name: str, _body: Any) -> Any:
    from medici.api.service import Answer

    with _keys(service) as keys:
        return Answer(200, {"result": keys.test(name)})


def create_key(service: Any, name: str, _body: Any) -> Any:
    return _changed(
        service, lambda keys: keys.create(name, opt_outs_exist=_has_opt_outs(service, keys))
    )


def delete_key(service: Any, name: str, _body: Any) -> Any:
    return _changed(service, lambda keys: keys.delete(name))
