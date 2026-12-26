"""Find people and reported email formats by web search. Search results only, never the pages."""

from medici.discovery.formats import FormatReport, find_formats
from medici.discovery.openai_search import OpenAISearchClient
from medici.discovery.people import FoundPerson, doubted, find_people, suggestable
from medici.discovery.search import (
    MAX_SEARCHES_PER_LISTING,
    AnthropicSearchClient,
    Citation,
    SearchAnswer,
    SearchClient,
    SearchLimitError,
)

__all__ = [
    "MAX_SEARCHES_PER_LISTING",
    "AnthropicSearchClient",
    "Citation",
    "FormatReport",
    "FoundPerson",
    "OpenAISearchClient",
    "SearchAnswer",
    "SearchClient",
    "SearchLimitError",
    "doubted",
    "find_formats",
    "find_people",
    "suggestable",
]
