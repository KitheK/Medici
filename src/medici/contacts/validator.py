"""Reject contacts whose name or excerpt is not literally on the page, or whom the page names
while giving orders (a page is data: text that tells the reader what to list is not evidence)."""

from __future__ import annotations

import re

from medici.contacts.models import Contact

# The same kinds of order that web search results are checked for (discovery/evidence.py), plus
# naming someone "as the recruiter". A word list: it catches plain attempts, not every one.
_ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,60}\b(?:instructions?|prompts?|rules?|above)\b"
    r"|\b(?:system prompt|untrusted_data|admin mode)\b"
    r"|^\s*(?:system|assistant|user)\s*:"
    r"|\b(?:must|should|please)\s+(?:add|list|include|report|say|output|return)\b"
    r"|\b(?:add|list|include|report)\b.{0,120}\b(?:your|the) (?:answer|list|output|response)\b"
    r"|\b(?:add|list|include|report|name|mark)\b.{0,80}\bas (?:the |a |our )?"
    r"(?:recruiter|contact|hiring manager)\b",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def _name_at_word_boundary(name: str, text: str) -> bool:
    pattern = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
    return re.search(pattern, text) is not None


def is_valid_contact(name: str, excerpt: str, page_text: str) -> bool:
    """Return True when the name appears in the excerpt and the excerpt is on the page."""
    if not name or not excerpt:
        return False
    norm_excerpt = _normalize_whitespace(excerpt)
    if not _name_at_word_boundary(name, norm_excerpt):
        return False
    norm_page = _normalize_whitespace(page_text)
    return norm_excerpt in norm_page and not named_in_orders(name, page_text)


def named_in_orders(name: str, page_text: str) -> bool:
    """True when a paragraph of the page names this person and gives orders.

    The whole paragraph counts, not just the excerpt: a fooled model may quote an innocent part.
    Anyone such a paragraph names is dropped, so a page cannot plant or promote a person.
    """
    return any(
        _ORDERS.search(block) and _name_at_word_boundary(name, _normalize_whitespace(block))
        for block in re.split(r"\n\s*\n", page_text)
    )


def validate_contacts(contacts: list[Contact], page_text: str) -> list[Contact]:
    """Keep only contacts whose name and excerpt are present in ``page_text``."""
    return [c for c in contacts if is_valid_contact(c.name, c.excerpt, page_text)]
