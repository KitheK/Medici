"""Choose the model client from settings. Only providers in ``medici.model.providers`` can be used.

Settings:
  MEDICI_MODEL_PROVIDER       a provider's name; without it, the one chosen in the app
  MEDICI_MODEL                model name; optional except for ``local``
  ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY
                              without it, the key stored on this computer
  MEDICI_LOCAL_MODEL_API_KEY  key for the local model; any placeholder if it checks none
  MEDICI_LOCAL_BASE_URL       optional loopback base URL for the local model
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from medici.model.client import ModelClient, ModelError
from medici.model.http import is_loopback_url
from medici.model.openai_compatible_client import OpenAICompatibleClient
from medici.model.providers import PROVIDERS
from medici.settings import choice, keys


def client_from_env(env: Mapping[str, str] | None = None) -> ModelClient:
    """Return the chosen client, or raise ``ModelError`` before any request is sent.

    With ``env`` only that is read: no key or choice stored on this computer.
    """
    settings = os.environ if env is None else env

    def read(name: str) -> str:
        return settings.get(name, "").strip()

    chosen = choice.current(env)
    provider = PROVIDERS.get(chosen.writing)
    if provider is None:
        # The value is not repeated: a key pasted into the wrong setting would be shown.
        approved = ", ".join(PROVIDERS)
        raise ModelError(f"{choice.WRITING_ENV} is not an approved provider ({approved})")
    if provider.agreement and provider.name not in chosen.agreed:
        raise ModelError(
            f"{provider.label} needs your agreement first: choose it under Keys in your profile"
        )
    if env is None and provider.in_app:
        api_key = keys.current(provider.name)
    else:
        api_key = read(provider.key_variable)
    if not api_key:
        raise ModelError(f"{provider.key_variable} is missing")
    model = read("MEDICI_MODEL")

    if provider.name == "local":
        return _local(model, api_key, read("MEDICI_LOCAL_BASE_URL") or provider.base_url)
    # The setting names a model of the provider the terminal names, or of the usual one.
    ours = read(choice.WRITING_ENV) or choice.DEFAULT
    return provider.build(api_key, model if ours == provider.name else "")


def _local(model: str, api_key: str, base_url: str) -> ModelClient:
    if not model:
        raise ModelError("MEDICI_MODEL is required for provider local")
    if not is_loopback_url(base_url):
        raise ModelError("MEDICI_LOCAL_BASE_URL must be a loopback address")
    return OpenAICompatibleClient(base_url=base_url, model=model, api_key=api_key)
