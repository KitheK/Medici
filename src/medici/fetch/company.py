"""The one way to build a fetcher for a company's own site."""

from __future__ import annotations

from medici.fetch.allowlist import company_host
from medici.fetch.connect import Resolve
from medici.fetch.fetcher import Fetcher


def company_fetcher(domain: str, *, resolve: Resolve | None = None) -> Fetcher:
    """A fetcher allowed to read the company's own site, named by a posting, and nothing else.

    Raises ``DomainRefused`` when the name cannot be a company's site (see ``company_host``).
    ``www.`` and the bare name count as the same site. ``resolve`` is for tests; whatever it
    answers is checked as usual.
    """
    bare = company_host(domain).removeprefix("www.")
    return Fetcher(company_hosts=frozenset({bare, f"www.{bare}"}), resolve=resolve)
