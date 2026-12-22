"""Decide whether a location written by hand is in Canada.

`CA` is California unless something else in the same place says Canada: `Ontario, CA` is a
Californian city, `Toronto, CA` and `Toronto, Ontario, CA` are not. When a place is unclear
(`London`, `Remote`, `North America`) the answer is no.
"""

from __future__ import annotations

import re
import unicodedata

_PLACES = re.compile(r"[/;|]|\s+(?:or|and|ou|et)\s+")
_PARTS = re.compile(r"\s*[,()]\s*|\s+[-–—:]\s+|(?<=\b[A-Z]{2})-|(?<=\b[A-Z]{3})-|\s+in\s+")
_WORK_STYLE = re.compile(r"(?:fully )?remote|hybrid|on-?\s?site|in-?office", re.IGNORECASE)

_CODES = frozenset({"ON", "BC", "QC", "AB", "MB", "NS", "NB", "PEI", "YT", "NU"})
_SHARED_CODES = frozenset({"NL", "SK", "PE", "NT"})  # also Netherlands, Slovakia, Peru, Australia
_PROVINCES = re.compile(
    r"\b(?:alberta|british columbia|manitoba|new brunswick|newfoundland|nova scotia|ontario"
    r"|prince edward island|quebec|saskatchewan|yukon|nunavut|northwest territories)\b"
)
# Only names that mean the Canadian city when nothing else is written. London, Cambridge, Hamilton,
# Halifax, Windsor and Victoria need a province.
_CITIES = re.compile(
    r"\b(?:toronto|montreal|vancouver|ottawa|calgary|edmonton|mississauga|winnipeg|waterloo"
    r"|kitchener|markham|kanata|burnaby|gatineau|saskatoon|regina|brampton|etobicoke|longueuil"
    r"|sherbrooke|oakville|north york|fredericton|moncton|charlottetown"
    r"|st\.? john['’]?s|guelph|kelowna|laval|brossard)\b"
)
_US_CODES = frozenset(
    "AL AK AZ AR CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM"
    " NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY US USA UK".split()
)
_ELSEWHERE = re.compile(
    r"\b(?:california|washington|illinois|iowa|kansas|michigan|new jersey|new york|ohio|oregon"
    r"|texas|virginia|wisconsin|pennsylvania|united states|u\.s\.?|united kingdom|england|scotland"
    r"|ireland|france|belgium|netherlands|australia|new zealand|jamaica|antigua|germany|india)\b"
)


def is_canadian(location: str) -> bool:
    """True when any place in the text is in Canada, or is remote in Canada."""
    return any(_place_is_canadian(place) for place in _PLACES.split(location))


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text)
    return "".join(c for c in folded if not unicodedata.combining(c)).lower()


def _place_is_canadian(place: str) -> bool:
    text = _plain(place)
    if re.search(r"\bcanada\b", text) and not re.search(r"\bla canada\b", text):
        return True
    parts = [_WORK_STYLE.sub("", part).strip(" .-") for part in _PARTS.split(place)]
    parts = [part for part in parts if part]
    if any(p in _US_CODES for p in parts) or _ELSEWHERE.search(text):
        return False
    if "CAN" in parts or _CITIES.search(text):
        return True
    if len(parts) > 1 and _plain(parts[0]).endswith("ontario") and parts[1] == "CA":
        return False
    if _PROVINCES.search(text):
        return True
    return len(parts) > 1 and any(p in _CODES for p in parts)
