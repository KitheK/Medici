"""Company logos. Anything that goes wrong means "no logo", and the page keeps its letters.

The answers are agreed in docs/frontend-plan.md.
"""

from __future__ import annotations

import threading
from typing import Any
from weakref import WeakKeyDictionary

from medici.api.schemas import ApiError
from medici.logos.worker import Logos

# (method, address, the function below that answers it)
ROUTES: tuple[tuple[str, str, str], ...] = (
    ("GET", "/api/listings/{id}/logo", "company_logo"),
    ("GET", "/api/logos/{id}", "logo_or_none"),
)
_lock = threading.Lock()
_logos: WeakKeyDictionary[Any, Logos] = WeakKeyDictionary()  # one, with one worker, per Service


def _logos_for(service: Any) -> Logos:
    from medici.logos import folder
    from medici.settings import keys

    stages, clock = service._stages, service._clock
    if stages.demo:  # the folder holds the user's real logos
        raise RuntimeError("the demo keeps no logos")

    def company_of(listing_id: int) -> str | None:
        with stages.connect() as conn:
            listing = stages.store.get_listing(conn, listing_id, now=clock())
        return None if listing is None else listing.raw.company

    def companies() -> list[str]:
        with stages.connect() as conn:
            return [listing.raw.company for listing in stages.store.list_live(conn, now=clock())]

    with _lock:
        if service not in _logos:
            _logos[service] = Logos(
                folder.Folder(folder.default_directory()),
                company_of=company_of,
                companies=companies,
                key=lambda: keys.current(keys.LOGOS),
            )
        return _logos[service]


def _image(service: Any, listing_id: int) -> tuple[str, bytes] | None:
    # The demo's companies are invented, so nobody is asked about them.
    if service._stages.demo:
        return None
    with service._stages.connect() as conn:
        company = service._live(conn, listing_id).raw.company
    try:
        return _logos_for(service).get(listing_id, company)
    except (OSError, RuntimeError):  # there is no folder to keep logos in
        return None


def company_logo(service: Any, listing_id: int, _body: Any) -> Any:
    from medici.api.service import Answer

    image = _image(service, listing_id)
    if image is None:
        raise ApiError(404, "no_logo", "There is no logo for this company.")
    return Answer(200, image=image)


def logo_or_none(service: Any, listing_id: int, body: Any) -> Any:
    """The same, for the page: browsers write every 404 in their console, one for each role."""
    from medici.api.service import Answer

    try:
        return company_logo(service, listing_id, body)
    except ApiError:
        return Answer(200, {"logo": None})
