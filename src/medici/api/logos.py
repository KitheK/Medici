"""Company logos. Anything that goes wrong means "no logo", and the page keeps its letters.

``/api/logos/{id}`` says where a role's logo is, and how many pixels it has along its longer side
(null for a drawing). It has one looked for when there is none yet.
``/api/logo?domain=`` gives a logo that is kept here, and never has anything fetched.
"""

from __future__ import annotations

import hashlib
import os
import threading
from typing import Any
from urllib.parse import parse_qs, quote
from weakref import WeakKeyDictionary

from medici.api.schemas import ApiError
from medici.logos.worker import Logos, Role

# (method, address, the function below that answers it)
ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/logos/{id}", "logo_of_role"),
    ("GET", "/api/logo", "kept_logo"),
)
SWITCH = "MEDICI_LOGOS"
_lock = threading.Lock()
_logos: WeakKeyDictionary[Any, Logos] = WeakKeyDictionary()  # one per Service


def _role(listing: Any) -> Role:
    return Role(
        listing.raw.company, listing.raw.url, listing.raw.company_domain, listing.raw.description
    )


def _logos_for(service: Any) -> Logos:
    from medici.logos import folder

    stages, clock = service._stages, service._clock
    if stages.demo:  # the folder holds the user's real logos
        raise RuntimeError("the demo keeps no logos")

    def role_of(listing_id: int) -> Role | None:
        with stages.connect() as conn:
            listing = stages.store.get_listing(conn, listing_id, now=clock())
        return None if listing is None else _role(listing)

    with _lock:
        if service not in _logos:
            _logos[service] = Logos(folder.Folder(folder.default_directory()), role_of=role_of)
        return _logos[service]


def _switched_off(service: Any) -> bool:
    # The demo's companies are invented, so nobody is asked about them.
    return service._stages.demo or os.environ.get(SWITCH, "").strip().lower() == "off"


def logo_of_role(service: Any, listing_id: int, _body: Any) -> Any:
    """Never an error: browsers write every 404 in their console, one for each role."""
    from medici.api.service import Answer
    from medici.logos.images import sharpness

    logo, size, looking = None, None, False
    if not _switched_off(service):
        try:
            with service._stages.connect() as conn:
                role = _role(service._live(conn, listing_id))
            logos = _logos_for(service)
            domain, looking = logos.get(listing_id, role)
            kept = logos.kept(domain) if domain else None
            if kept:
                # The browser keeps an image for 30 days, so a new one needs another address.
                version = hashlib.sha256(kept[1]).hexdigest()[:12]
                logo, size = f"/api/logo?domain={quote(domain)}&v={version}", sharpness(kept[1])
        except (ApiError, OSError, RuntimeError):  # it is gone, or there is no folder for logos
            pass
    return Answer(200, {"logo": logo, "size": size, "looking": looking})


def kept_logo(service: Any, query: str) -> Any:
    from medici.api.service import Answer

    domains = parse_qs(query or "").get("domain", [])
    image = None
    if len(domains) == 1 and not _switched_off(service):
        try:
            image = _logos_for(service).kept(domains[0])
        except (OSError, RuntimeError):
            pass
    if image is None:
        raise ApiError(404, "no_logo", "There is no logo for this address.")
    return Answer(200, image=image)
