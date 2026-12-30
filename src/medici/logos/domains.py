"""Which web address may stand for a company. Nothing here asks anyone.

A posting is untrusted, and most link to a hiring site. A wrong logo is worse than letters, so an
address is trusted only when it is named after the company, or is on the short list below. Any
other is checked against its own home page first (``source.py``).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

from medici.fetch.allowlist import DomainRefused, company_host

# Sites that host the job pages of many companies. A new one that is missing here is still caught,
# because its home page does not name the company.
HIRING_SITES = frozenset(
    "adp.com applytojob.com ashbyhq.com avature.net bamboohr.com breezy.hr brassring.com"
    " careers-page.com ceridian.com clearcompany.com comeet.com csod.com dayforcehcm.com"
    " eightfold.ai fountain.com gem.com greenhouse.io gusto.com hibob.com hireology.com icims.com"
    " indeed.com jazz.co jazzhr.com jobvite.com join.com lever.co linkedin.com myworkday.com"
    " myworkdayjobs.com myworkdaysite.com njoyn.com oraclecloud.com paycomonline.net paylocity.com"
    " personio.com personio.de phenompeople.com pinpointhq.com recruitee.com rippling.com"
    " silkroad.com simplify.jobs smartrecruiters.com successfactors.com successfactors.eu"
    " taleo.net teamtailor.com ultipro.ca ultipro.com ukg.com welcometothejungle.com workable.com"
    " workday.com workdayjobs.com zohorecruit.com".split()
)
# With a two-letter ending, these come before it: "oakmoss.co.uk", "canada.gc.ca".
_SECOND = frozenset("ac co com edu gc gob gov gouv ne net or org".split())
# Words that only say what kind of business it is, or where. They count only at the end of a name.
_ENDINGS = frozenset(
    "ab ag bv canada co company corp corporation gmbh inc incorporated kk limited llc llp lp ltd"
    " nv oy plc pty sa sas spa srl ulc".split()
)
# "Royal Bank of Canada", "Air Canada": without the country it is another name.
_BEFORE_CANADA = frozenset("air elections health of parks statistics transport".split())
# A site often adds one of these to its name, or leaves it out. They stay in a guessed address.
_COMMON = frozenset("group holdings technologies technology".split())
_GUESSES = ("com", "ca")
# Large employers whose address cannot be made from their name. A name must match in full.
KNOWN = {
    "Analog Devices": "analog.com",
    "Bank of Montreal": "bmo.com",
    "Canadian National Railway": "cn.ca",
    "iA Financial Group": "ia.ca",
    "Kepler Communications": "kepler.space",
    "MaRS Discovery District": "marsdd.com",
    "McGill University": "mcgill.ca",
    "Royal Bank of Canada": "rbc.com",
}


@dataclass(frozen=True, slots=True)
class Site:
    domain: str
    trusted: bool  # False: its home page must name the company first


def site_of(address: object) -> str | None:
    """The company's own domain in an address: no protocol, path or subdomain. None for a hiring
    site, a number, a local name, or anything else that cannot be a company's."""
    if not isinstance(address, str) or not address.strip():
        return None
    text = address.strip()
    try:
        host = urlsplit(text if "://" in text else f"https://{text}").hostname or ""
        host = company_host(host).encode("idna").decode("ascii").rstrip(".").lower()
    except (DomainRefused, UnicodeError, ValueError):
        return None
    labels = host.split(".")
    second = len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in _SECOND
    domain = ".".join(labels[-3:] if second else labels[-2:])
    return None if domain in HIRING_SITES or not re.search("[a-z]", labels[-1]) else domain


def _words(name: object) -> list[str]:
    if not isinstance(name, str):
        return []
    plain = unicodedata.normalize("NFKD", name).casefold().replace("&", " and ")
    plain = "".join(c for c in plain if not unicodedata.combining(c) and c not in ".'’")
    words = re.findall(r"\w+", plain)
    while len(words) > 1 and words[-1] in _ENDINGS and words[-2] not in _BEFORE_CANADA:
        words.pop()
    return words


def same_company(asked: object, found: object) -> bool:
    """True only when the names agree, apart from case, accents, spacing and "Inc." or the like."""
    names = []
    for words in (_words(asked), _words(found)):
        while len(words) > 1 and words[-1] in _COMMON:
            words.pop()
        names.append("".join(words))
    return bool(names[0]) and names[0] == names[1]


def _named_after(domain: str, company: str) -> bool:
    """Whether the domain's own word is the company's whole name."""
    return same_company(company, " ".join(domain.split(".")[0].split("-"))) or (
        domain.split(".")[0].replace("-", "") == "".join(_words(company))
    )


def sites_for(company: str, link: str | None, given: str | None) -> list[Site]:
    """The addresses to try, best first: a well-known one, the posting's, its link's, guesses."""
    words = _words(company)
    found: dict[str, Site] = {}
    known = next((KNOWN[name] for name in KNOWN if same_company(company, name)), None)
    if known:
        found.setdefault(known, Site(known, trusted=True))
    own = site_of(given)
    if own:
        found.setdefault(own, Site(own, trusted=_named_after(own, company)))
    linked = site_of(link)
    if linked and words:
        found.setdefault(linked, Site(linked, trusted=_named_after(linked, company)))
    name = "".join(words)
    if re.search(r"\w", company) and re.fullmatch(r"[a-z0-9]{2,40}", name):
        for guess in (f"{name}.{ending}" for ending in _GUESSES):
            if site_of(guess) == guess:  # a company may be a hiring site, or LinkedIn
                found.setdefault(guess, Site(guess, trusted=False))
    return list(found.values())
