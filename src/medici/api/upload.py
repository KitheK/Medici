"""An uploaded resume becomes text, which goes back to the page and nowhere else (E5-9).
The answers are agreed in docs/resume-plan.md."""

from __future__ import annotations

from typing import Any

from medici.api.schemas import ApiError
from medici.profile.read_file import MAX_FILE, Unreadable, read_file

ROUTES: tuple[tuple[str, str, str], ...] = (("POST", "/api/profile/read-file", "read_upload"),)

# The only requests whose body is a file and not JSON, and how big it may be.
FILES = {"read_upload": MAX_FILE}


def too_big() -> ApiError:
    return ApiError(422, "unreadable", "This file is too big. Medici reads files up to 5 MB.")


def read_upload(service: Any, body: bytes) -> Any:
    """Nothing is stored or logged. One file at a time, so that reading cannot use up the memory."""
    from medici.api.service import Answer

    with service._busy.job("read_file", 0):
        try:
            found = read_file(body)
        except Unreadable as error:
            raise ApiError(422, "unreadable", str(error)) from None
    return Answer(200, {"text": found.text, "kind": found.kind, "shortened": found.shortened})
