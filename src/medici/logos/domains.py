"""Which web address may stand for a company. Nothing here asks anyone.

A posting is untrusted, and most link to a hiring site. A wrong logo is worse than letters, so an
address is trusted only when it is named after the company, or is on the short list below. Any
other is checked against its own home page first (``source.py``).
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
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
# LinkedIn's other addresses, for its images and short links. Medici never asks LinkedIn anything.
_LINKEDIN = frozenset({"licdn.com", "lnkd.in"})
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
_SMALL = frozenset("and for of the".split())  # left out of initials
# Large employers whose address cannot be made from their name. A name must match in full.
KNOWN = {
    "Advanced Micro Devices": "amd.com",
    "Amazon Web Services": "amazon.com",
    "Analog Devices": "analog.com",
    "Bank of Montreal": "bmo.com",
    "Bank of Nova Scotia": "scotiabank.com",
    "Bell Canada": "bell.ca",
    "BMO": "bmo.com",
    "BMO Financial Group": "bmo.com",
    "Canadian Broadcasting Corporation": "cbc.ca",
    "Canadian Imperial Bank of Commerce": "cibc.com",
    "Canadian National Railway": "cn.ca",
    "CN": "cn.ca",
    "CN Rail": "cn.ca",
    "Electronic Arts": "ea.com",
    "Ernst & Young": "ey.com",
    "EY": "ey.com",
    "General Motors": "gm.com",
    "Hewlett Packard Enterprise": "hpe.com",
    "Hospital for Sick Children": "sickkids.ca",
    "HP": "hp.com",
    "iA Financial Group": "ia.ca",
    "Johnson & Johnson": "jnj.com",
    "Kepler Communications": "kepler.space",
    "Magna International": "magna.com",
    "MaRS Discovery District": "marsdd.com",
    "McGill University": "mcgill.ca",
    "McMaster University": "mcmaster.ca",
    "National Bank of Canada": "nbc.ca",
    "Ontario Power Generation": "opg.com",
    "Ontario Teachers' Pension Plan": "otpp.com",
    "PricewaterhouseCoopers": "pwc.com",
    "Procter & Gamble": "pg.com",
    "Queen's University": "queensu.ca",
    "RBC": "rbc.com",
    "Rogers Communications": "rogers.com",
    "Royal Bank of Canada": "rbc.com",
    "Simon Fraser University": "sfu.ca",
    "Sun Life Financial": "sunlife.com",
    "TD": "td.com",
    "TD Bank": "td.com",
    "Texas Instruments": "ti.com",
    "Toronto-Dominion Bank": "td.com",
    "University Health Network": "uhn.ca",
    "University of Alberta": "ualberta.ca",
    "University of British Columbia": "ubc.ca",
    "University of Calgary": "ucalgary.ca",
    "University of Toronto": "utoronto.ca",
    "University of Waterloo": "uwaterloo.ca",
    "Western University": "uwo.ca",
    "York University": "yorku.ca",
}
# Sites that postings name for other reasons. They are no company's own unless it has that name.
NOT_OWN = frozenset(
    "apple.com bit.ly bsky.app calendly.com canada.ca discord.com discord.gg dropbox.com"
    " facebook.com fb.com forms.gle github.com gitlab.com glassdoor.ca glassdoor.com gmail.com"
    " goo.gl google.com greenhouse.com hotmail.com instagram.com linktr.ee loom.com medium.com"
    " microsoft.com notion.site notion.so outlook.com pinterest.com reddit.com snapchat.com"
    " substack.com t.co telegram.org threads.com threads.net tiktok.com twitter.com"
    " typeform.com vimeo.com wa.me whatsapp.com wikipedia.org x.com yahoo.com youtu.be"
    " youtube.com zoom.us".split()
)
_MOST_IN_TEXT = 3
_IN_TEXT = re.compile(
    r"(?:https?://(?:www\.)?|\bwww\.|(?<=[\w.+-])@)((?:[a-z0-9-]+\.)+[a-z]{2,10})\b", re.I
)
# Else "It is built with rockets.com.This is" would name a site.
_ENDINGS_IN_TEXT = frozenset(
    "ai app biz cloud co com dev digital edu energy example finance fm games gov group health info"
    " io jobs net online org pro software solutions space studio systems team tech technology vc"
    " world xyz".split()
)


@dataclass(frozen=True, slots=True)
class Site:
    domain: str  # or, for a board, the address of its page
    trusted: bool  # False: its home page must name the company first
    guessed: bool = False  # made from the name alone
    board: bool = False  # the company's page at a hiring service, which may link to its site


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
    if domain in HIRING_SITES or domain in _LINKEDIN or not re.search("[a-z]", labels[-1]):
        return None
    return domain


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


def names(company: str, site: Site, said: str) -> bool:
    """Whether what a home page calls itself is this company. Its initials count when the address
    is those initials too, and did not come from a guess."""
    if same_company(company, said):
        return True
    short = "".join(_words(said))
    return not site.guessed and short == site.domain.split(".")[0] and short in _initials(company)


def _initials(company: str) -> set[str]:
    words = _words(company)
    if words[-2:] == ["of", "canada"]:
        words = words[:-2]
    found = {"".join(w[0] for w in words), "".join(w[0] for w in words if w not in _SMALL)}
    return {letters for letters in found if len(letters) >= 3}


def named_after(domain: str, company: str) -> bool:
    """Whether the domain is the company's whole name, as in "oakmoss.dev" or "oakmoss.ai" for
    "Oakmoss AI"."""
    label, _dot, ending = domain.partition(".")
    label, name = label.replace("-", ""), "".join(_words(company))
    return bool(name) and (name in {label, label + ending} or same_company(company, label))


def _in_text(text: str, company: str) -> list[Site]:
    """The sites a description names, the most named first."""
    found: Counter[str] = Counter()
    for address in _IN_TEXT.findall(text):
        domain = site_of(address)
        if domain is None or (domain in NOT_OWN and not named_after(domain, company)):
            continue
        ending = domain.rsplit(".", 1)[-1]
        if ending in _ENDINGS_IN_TEXT or ending in {"ca", "uk", "us", "eu", "fr", "de"}:
            found[domain] += 1
    sites = [Site(domain, named_after(domain, company)) for domain, _n in found.most_common()]
    return sorted(sites, key=lambda site: not site.trusted)[:_MOST_IN_TEXT]


def well_known(company: str) -> str | None:
    """The address on the short list, or None."""
    return next((KNOWN[name] for name in KNOWN if same_company(company, name)), None)


def sites_for(
    company: str, link: str | None, given: str | None, text: str | None = None
) -> list[Site]:
    """The addresses to try, best first: the one on its board, a well-known one, the posting's, its
    link's, those in its description, guesses."""
    from medici.logos.board import board_page

    found: dict[str, Site] = {}

    def add(domain: str | None, trusted: bool | None = None, **kind: bool) -> None:
        if domain:
            sure = named_after(domain, company) if trusted is None else trusted
            found.setdefault(domain, Site(domain, sure, **kind))

    if _words(company):
        add(board_page(link), True, board=True)
    add(well_known(company), True)
    add(site_of(given))
    if _words(company):
        add(site_of(link))
        for site in _in_text(text or "", company):
            found.setdefault(site.domain, site)
    name = "".join(_words(company))
    if re.search(r"\w", company) and re.fullmatch(r"[a-z0-9]{2,40}", name):
        for guess in (f"{name}.{ending}" for ending in _GUESSES):
            if site_of(guess) == guess:  # a company may be a hiring site, or LinkedIn
                add(guess, False, guessed=True)
    return list(found.values())
