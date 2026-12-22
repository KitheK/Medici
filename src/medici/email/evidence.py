"""Collect the addresses a company published on its own, already crawled pages."""

from __future__ import annotations

import re
from collections.abc import Sequence

from medici.fetch import Page

# The lookbehind stops a match from starting inside a longer word, which also keeps the scan linear.
_ADDRESS = re.compile(
    r"(?<![\w.%+-])([A-Za-z0-9._%+-]{1,64})@([A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+)"
)
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")

# Words that name a mailbox or a department, not a person.
ROLE_WORDS = frozenset(
    """
    abuse academy accessibility accounting accounts admin administrator ads advertising analytics
    applications apply billing board booking bookings brand business career careers ceo cfo clients
    community company compliance contact contactus cto customer customers data department desk dev
    developer developers development director dpo education engineering enquiries enquiry events
    everyone feedback finance founders general hardware head hello help helpdesk hey hi hire hiring
    hostmaster hr info information inquiries inquiry internship internships investor investors
    invoices it job jobs join legal mail mailbox management manager marketing media meet
    member membership news newsletter noreply office officer operations ops orders our partner
    partners partnership partnerships payroll people postmaster president press privacy
    procurement product products program purchasing recruiter recruiting recruitment relations
    reply research returns robotics root sales science security service services shop software
    staff store studio subscribe success support sysadmin talent team tech technical technology
    the training unsubscribe us vacancies web webmaster welcome work
    """.split()
)


def normalise_domain(domain: str) -> str | None:
    """Return the lower-case host name, or None when it is not a plain ASCII domain."""
    name = domain.strip().lower().removesuffix(".")
    labels = name.split(".")
    if len(name) > 253 or len(labels) < 2 or labels[-1].isdigit():
        return None
    return name if all(_LABEL.fullmatch(label) for label in labels) else None


def _is_role(local: str) -> bool:
    return any(word in ROLE_WORDS for word in re.split(r"[^a-z]+", local))


def collect_addresses(pages: Sequence[Page], domain: str) -> dict[str, tuple[str, ...]]:
    """Map each personal-looking local part at exactly ``domain`` to the pages that show it.

    Role addresses such as ``jobs@`` say nothing about how people's addresses are built, so they
    are left out. Repeats of one address are one entry.
    """
    wanted = normalise_domain(domain)
    found: dict[str, dict[str, None]] = {}
    if wanted is None:
        return {}
    for page in pages:
        for match in _ADDRESS.finditer(page.markdown):
            local, host = match[1].lower(), match[2].lower()
            if host == wanted and not _is_role(local):
                found.setdefault(local, {})[page.url] = None
    return {local: tuple(urls) for local, urls in found.items()}
