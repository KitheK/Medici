"""Choose the model client from settings. Only providers approved in this file can be used.

Settings:
  MEDICI_MODEL_PROVIDER       ``anthropic`` (default) or ``local``
  MEDICI_MODEL                model name; optional for Anthropic, required otherwise
  ANTHROPIC_API_KEY           key for Anthropic; without it, the key stored on this computer
  MEDICI_LOCAL_MODEL_API_KEY  key for the local model; any placeholder if it checks none
  MEDICI_LOCAL_BASE_URL       optional loopback base URL for the local model
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from medici.model.anthropic_client import ANTHROPIC_BASE_URL, HAIKU_MODEL, AnthropicModelClient
from medici.model.client import ModelClient, ModelError
from medici.model.http import is_loopback_url
from medici.model.openai_compatible_client import OpenAICompatibleClient
from medici.settings import keys

DEFAULT_PROVIDER = "anthropic"


@dataclass(frozen=True, slots=True)
class Provider:
    name: str
    base_url: str
    key_variable: str


# Adding a provider here lets it receive real people's details: the owner must approve it first.
APPROVED_PROVIDERS: Mapping[str, Provider] = {
    provider.name: provider
    for provider in (
        Provider("anthropic", ANTHROPIC_BASE_URL, "ANTHROPIC_API_KEY"),
        # Synthetic tests only.
        Provider("local", "http://127.0.0.1:11434/v1", "MEDICI_LOCAL_MODEL_API_KEY"),
    )
}


def client_from_env(env: Mapping[str, str] | None = None) -> ModelClient:
    """Return the configured client, or raise ``ModelError`` before any request is sent."""
    settings = os.environ if env is None else env

    def read(name: str) -> str:
        return settings.get(name, "").strip()

    provider = APPROVED_PROVIDERS.get(read("MEDICI_MODEL_PROVIDER") or DEFAULT_PROVIDER)
    if provider is None:
        # The value is not repeated: a key pasted into the wrong setting would be shown.
        approved = ", ".join(APPROVED_PROVIDERS)
        raise ModelError(f"MEDICI_MODEL_PROVIDER is not an approved provider ({approved})")
    api_key = read(provider.key_variable)
    if env is None and provider.name == "anthropic":
        api_key = keys.current(keys.ANTHROPIC)
    if not api_key:
        raise ModelError(f"{provider.key_variable} is missing")
    model = read("MEDICI_MODEL")

    if provider.name == "anthropic":
        return AnthropicModelClient(api_key=api_key, model=model or HAIKU_MODEL)

    if not model:
        raise ModelError(f"MEDICI_MODEL is required for provider {provider.name}")
    base_url = read("MEDICI_LOCAL_BASE_URL") or provider.base_url
    if not is_loopback_url(base_url):
        raise ModelError("MEDICI_LOCAL_BASE_URL must be a loopback address")
    return OpenAICompatibleClient(base_url=base_url, model=model, api_key=api_key)
