"""The web search client for the chosen provider."""

from __future__ import annotations

from medici.discovery.search import SearchClient
from medici.model.client import ModelError
from medici.model.providers import PROVIDERS
from medici.settings import choice, keys


def search_from_env() -> SearchClient | None:
    """A new client for one listing, or None when the user chose no web search.

    Raises ``ModelError`` for a missing key or an unknown name. It never tries another provider.
    """
    name = choice.current().search
    if name is None:
        return None
    provider = PROVIDERS.get(name)
    if provider is None or provider.search is None:
        able = ", ".join(one.name for one in PROVIDERS.values() if one.search)
        # The value is not repeated: a key pasted into the wrong setting would be shown.
        raise ModelError(f"{choice.SEARCH_ENV} must be one of: {able}, {choice.NO_SEARCH}")
    key = keys.current(name)
    if not key:
        raise ModelError(f"{provider.key_variable} is missing")
    return provider.build_search(key)
