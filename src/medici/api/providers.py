"""Which AI service writes and which one searches the web. No answer here ever holds a key.

The answers are agreed in docs/providers-plan.md.
"""

from __future__ import annotations

from typing import Any

from medici.api.schemas import ApiError, not_available
from medici.model.providers import IN_APP, PROVIDERS

ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/providers", "list_providers"),
    ("PUT", "/api/providers", "save_choice"),
)
UNKNOWN = "unknown"  # a name from the terminal is not repeated: it may be a key in the wrong place


def _stage(service: Any) -> Any:
    if service._stages.choice is None or service._stages.keys is None:
        raise not_available("Choosing a service")
    return service._stages.choice


def _named(name: str) -> str:
    return name if name in PROVIDERS else UNKNOWN


def list_providers(service: Any, _body: Any) -> Any:
    from medici.api.service import Answer

    chosen = _stage(service).current()
    keys = service._stages.keys
    shown = [
        {
            "name": provider.name,
            "label": provider.label,
            "key": keys.state(provider.name).state,
            "can_search": provider.search is not None,
            "model": provider.default_model,
            "agreement": provider.agreement,
            "agreed": provider.name in chosen.agreed,
        }
        for provider in map(PROVIDERS.__getitem__, IN_APP)
    ]
    return Answer(
        200,
        {
            "providers": shown,
            "writing": _named(chosen.writing),
            "search": None if chosen.search is None else _named(chosen.search),
            "from": chosen.source,
        },
    )


def save_choice(service: Any, body: Any) -> Any:
    """Keep the choice, also of a provider whose key is missing: the answer then says so."""
    stage = _stage(service)
    if (
        not isinstance(body, dict)
        or set(body) != {"writing", "search", "agreed"}
        or not isinstance(body["agreed"], list)
    ):
        raise ApiError(422, "invalid", "Send who writes, who searches and what you agreed to.")
    try:
        stage.save(body["writing"], body["search"], body["agreed"])
    except stage.refused as error:
        status = 409 if error.code == "agreement_needed" else 422
        raise ApiError(status, error.code, str(error)) from None
    except stage.store_error:
        message = "Medici could not use its settings folder, so your choice was not saved."
        raise ApiError(500, "not_saved", message) from None
    return list_providers(service, None)
