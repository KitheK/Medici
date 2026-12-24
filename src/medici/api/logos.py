"""Company logos (E15-3). Until then every company shows its letters."""

from __future__ import annotations

from typing import Any

from medici.api.schemas import ApiError

# (method, address, the function below that answers it)
ROUTES: tuple[tuple[str, str, str], ...] = (("GET", "/api/listings/{id}/logo", "company_logo"),)


def company_logo(_service: Any, _listing_id: int, _body: Any) -> Any:
    raise ApiError(404, "no_logo", "There is no logo for this company.")
