"""Which provider writes, and which one searches the web. Kept beside the keys, and never a key.

``MEDICI_MODEL_PROVIDER`` and ``MEDICI_SEARCH_PROVIDER`` in the terminal win.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from medici.model.providers import IN_APP, PROVIDERS
from medici.settings import keystore
from medici.settings.keystore import KeyStoreError

DEFAULT = "anthropic"
NO_SEARCH = "none"  # for MEDICI_SEARCH_PROVIDER
WRITING_ENV, SEARCH_ENV = "MEDICI_MODEL_PROVIDER", "MEDICI_SEARCH_PROVIDER"
_FILE = "providers.json"


@dataclass(frozen=True, slots=True)
class Choice:
    writing: str
    search: str | None  # None: Medici reads the company's own site and searches nowhere
    agreed: frozenset[str] = frozenset()
    source: str = "medici"  # or "terminal"


class ChoiceRefused(Exception):
    """What was chosen cannot be used. The message is for the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _path() -> Path:
    try:
        return keystore.default_directory() / _FILE
    except RuntimeError:  # no home folder
        raise KeyStoreError("there is no folder to keep settings in") from None


def _can_search(name: str) -> bool:
    return name in IN_APP and PROVIDERS[name].search is not None


def _follow(writing: str) -> str | None:
    """Who searches when nobody chose: the one that writes, if it can. Never another provider."""
    return writing if _can_search(writing) else None


def saved() -> Choice:
    """What was chosen in the app. A missing or damaged file means nothing was."""
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        writing, search, agreed = data["writing"], data["search"], data["agreed"]
        if writing not in IN_APP or not (search is None or _can_search(search)):
            raise ValueError
        return Choice(writing, search, frozenset(name for name in agreed if name in IN_APP))
    except (OSError, ValueError, KeyError, TypeError, KeyStoreError):
        return Choice(DEFAULT, _follow(DEFAULT))


def current(env: Mapping[str, str] | None = None) -> Choice:
    """The choice in use. A name the terminal gives is passed on as it is, to be refused later."""
    settings = os.environ if env is None else env
    writing = settings.get(WRITING_ENV, "").strip()
    search = settings.get(SEARCH_ENV, "").strip()
    kept = saved() if env is None else Choice(DEFAULT, _follow(DEFAULT))
    if not writing and not search:
        return kept
    if search:
        searching = None if search == NO_SEARCH else search
    else:
        searching = _follow(writing) if writing else kept.search
    return Choice(writing or kept.writing, searching, kept.agreed, "terminal")


def save(writing: object, search: object, agreed: Iterable[Any] = ()) -> Choice:
    """Keep a choice. A provider with conditions needs the user's word, given now or before."""
    if writing not in IN_APP or not (
        search is None or (isinstance(search, str) and _can_search(search))
    ):
        raise ChoiceRefused("invalid", "Choose one of the providers listed.")
    given = saved().agreed | {name for name in agreed if name in IN_APP}
    if PROVIDERS[str(writing)].agreement and writing not in given:
        label = PROVIDERS[str(writing)].label
        raise ChoiceRefused("agreement_needed", f"Read and accept the note on {label} first.")
    choice = Choice(str(writing), search, frozenset(given))  # type: ignore[arg-type]
    _write({"writing": choice.writing, "search": choice.search, "agreed": sorted(choice.agreed)})
    return choice


def forget() -> None:
    """Back to the usual choice, with nothing agreed."""
    try:
        _path().unlink(missing_ok=True)
    except OSError:
        raise KeyStoreError("the choice of provider could not be removed") from None


def _write(data: dict[str, Any]) -> None:
    path, temporary = _path(), ""
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(prefix=".choice-", dir=path.parent)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(data, file)
        os.replace(temporary, path)
        temporary = ""
    except OSError:
        raise KeyStoreError("the choice of provider could not be saved") from None
    finally:
        if temporary:
            Path(temporary).unlink(missing_ok=True)
