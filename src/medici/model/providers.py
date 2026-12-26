"""Every AI provider Medici can use. To add one: a client file, an entry here, a contract test case.

An entry says where its client is, not what is in it: a client is imported when it is first used.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from importlib import import_module
from typing import Any

from medici.model.client import ModelClient, ModelError


@dataclass(frozen=True, slots=True)
class Prices:
    """US dollars per million tokens, and for one web search. List prices, December 2026."""

    input: Decimal
    output: Decimal
    search: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Provider:
    name: str  # also the name of its key in the key store
    label: str
    key_variable: str
    base_url: str
    client: str  # "module:class", built with api_key and model
    default_model: str | None
    prices: Prices
    search: str | None = None  # "module:class", built with api_key; None: cannot search for people
    key_check: str = ""  # an address that lists models: free, and it sends nothing about the user
    key_header: str = "authorization"
    key_prefix: str = ""
    extra_headers: tuple[tuple[str, str], ...] = ()
    refused: tuple[int, ...] = (401, 403)  # answers that mean the key is wrong
    agreement: str | None = None  # what the user has to agree to first
    in_app: bool = True  # offered on the Keys page

    def check(self, key: str) -> tuple[str, dict[str, str]]:
        """The one fixed question that shows whether the service accepts a key."""
        headers = {self.key_header: f"{self.key_prefix}{key}", **dict(self.extra_headers)}
        return f"{self.base_url}{self.key_check}", headers

    def build(self, api_key: str, model: str = "") -> ModelClient:
        return _load(self.client)(api_key=api_key, model=model or self.default_model)

    def build_search(self, api_key: str) -> Any:
        if self.search is None:
            raise ValueError(f"{self.label} cannot search for people")
        return _load(self.search)(api_key=api_key)


def _load(where: str) -> Any:
    module, _, name = where.partition(":")
    try:
        return getattr(import_module(module), name)
    except ModuleNotFoundError as error:
        if error.name != module:
            raise  # the client is there, and something it needs is not
        raise ModelError("this version of Medici cannot use that provider yet") from None


GEMINI_AGREEMENT = (
    "On Gemini's free tier Google uses what is sent to improve its products, and people may read"
    " it. Medici sends names it finds on public pages. Use a key from a project with billing on."
)

_ALL = (
    Provider(
        name="anthropic",
        label="Anthropic",
        key_variable="ANTHROPIC_API_KEY",
        base_url="https://api.anthropic.com",
        client="medici.model.anthropic_client:AnthropicModelClient",
        search="medici.discovery.search:AnthropicSearchClient",
        default_model="claude-haiku-5-5",
        prices=Prices(Decimal("0.10"), Decimal("0.50"), Decimal("0.01")),
        key_check="/v1/models?limit=1",
        key_header="x-api-key",
        extra_headers=(("anthropic-version", "2023-06-01"),),
    ),
    Provider(
        name="openai",
        label="OpenAI",
        key_variable="OPENAI_API_KEY",
        base_url="https://api.openai.com",
        client="medici.model.openai_client:OpenAIClient",
        search="medici.discovery.openai_search:OpenAISearchClient",
        default_model="gpt-6-luna",
        prices=Prices(Decimal("0.10"), Decimal("0.50"), Decimal("0.01")),
        key_check="/v1/models",
        key_prefix="Bearer ",
    ),
    # No web search: Google's terms forbid collecting its links or keeping its results, and it
    # returns no text from the source to check a quote against.
    Provider(
        name="gemini",
        label="Gemini",
        key_variable="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com",
        client="medici.model.gemini_client:GeminiClient",
        default_model="gemini-3.5-flash-lite",
        prices=Prices(Decimal("0.30"), Decimal("2.50")),
        key_check="/v1beta/models?pageSize=1",
        key_header="x-goog-api-key",
        refused=(400, 401, 403),
        agreement=GEMINI_AGREEMENT,
    ),
    # A model on this computer, for tests with invented data.
    Provider(
        name="local",
        label="Local model",
        key_variable="MEDICI_LOCAL_MODEL_API_KEY",
        base_url="http://127.0.0.1:11434/v1",
        client="medici.model.openai_compatible_client:OpenAICompatibleClient",
        default_model=None,
        prices=Prices(Decimal(0), Decimal(0)),
        in_app=False,
    ),
)
PROVIDERS: Mapping[str, Provider] = {provider.name: provider for provider in _ALL}
IN_APP = tuple(provider.name for provider in _ALL if provider.in_app)
