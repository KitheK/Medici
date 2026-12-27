"""The postings to compare on, from a JSON list. A script is never run."""

from __future__ import annotations

import json
from pathlib import Path

from medici.posting import Posting

MOST = 100
_FORMAT = '[{"company": "...", "title": "..."}]'


class NoPostings(Exception):
    """No posting could be read. The message is for the user and quotes nothing from the file."""


def read_postings(path: Path) -> list[Posting]:
    if not path.is_file():
        raise NoPostings(f"There is no file at {path}.")
    if path.suffix.lower() == ".py":
        raise NoPostings(f"A script is not read. Give a JSON file with your postings: {_FORMAT}")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        found = [
            Posting(str(one["company"]), one.get("domain"), str(one["title"]), None, None)
            for one in data
        ]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise NoPostings(f"The file must be a JSON list such as {_FORMAT}") from None
    if not found:
        raise NoPostings(f"The list in that file is empty. It must be such as {_FORMAT}")
    return found[:MOST]
