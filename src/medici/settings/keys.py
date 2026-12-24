"""The user's keys: where each comes from, and what may be done with it.

A key set in the terminal always wins over one stored here. The opt-out key turns people into the
hashes that keep them left out, so a new one would forget them all: it is made once, and never
shown, replaced or removed.
"""

from __future__ import annotations

import os
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass

from medici.settings import keystore
from medici.settings.keystore import KeyStore, KeyStoreError

ANTHROPIC, LOGOS, OPT_OUTS = "anthropic", "logos", "opt_outs"
# Any of these being set means the key comes from the terminal.
_VARIABLES = {
    ANTHROPIC: ("ANTHROPIC_API_KEY",),
    LOGOS: ("MEDICI_LOGO_KEY",),
    OPT_OUTS: ("MEDICI_SUPPRESSION_KEY", "MEDICI_SUPPRESSION_KEY_FILE"),
}
NAMES = tuple(_VARIABLES)
_VALUE = re.compile(r"[!-~]{8,500}")

Ask = Callable[[str, dict[str, str]], int]  # address, headers -> HTTP status


@dataclass(frozen=True, slots=True)
class Key:
    name: str
    state: str  # set, not_set or lost
    source: str | None  # medici, terminal or None


class KeyRefused(Exception):
    """What was asked is not allowed. The message is for the user and never holds a key."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _store() -> KeyStore:
    try:
        return KeyStore(keystore.default_directory())
    except RuntimeError:  # no home folder
        raise KeyStoreError("there is no folder to keep keys in") from None


def stored(name: str) -> str | None:
    """The key kept on this computer. Raises KeyStoreError when there is one it cannot read."""
    return _store().read(name)


def is_kept(name: str) -> bool:
    """Whether a file here holds this key, whatever the terminal says."""
    try:
        return _store().has(name)
    except KeyStoreError:
        return False


def in_terminal(name: str) -> bool:
    return any(os.environ.get(variable, "").strip() for variable in _VARIABLES[name])


def current(name: str) -> str:
    """The Anthropic or logo key to use now, or "" when there is none that can be read."""
    if in_terminal(name):
        return os.environ[_VARIABLES[name][0]].strip()
    try:
        return stored(name) or ""
    except KeyStoreError:
        return ""


def _known(name: str) -> None:
    if name not in _VARIABLES:
        raise KeyRefused("unknown", "Medici has no key with this name.")


def state(name: str, *, opt_outs_exist: bool = False) -> Key:
    _known(name)
    if in_terminal(name):
        usable = name != OPT_OUTS or _opt_out_key_works()
        return Key(name, "set" if usable else "not_set", "terminal")
    try:
        if stored(name):
            return Key(name, "set", "medici")
    except KeyStoreError:
        # Any other key can simply be entered again.
        if name == OPT_OUTS:
            return Key(name, "lost", None)
    if name == OPT_OUTS and opt_outs_exist:
        return Key(name, "lost", None)
    return Key(name, "not_set", None)


def _opt_out_key_works() -> bool:
    from medici.store.suppression import suppression_key_from_env

    try:
        suppression_key_from_env()
    except RuntimeError:
        return False
    return True


def save(name: str, value: object) -> Key:
    _known(name)
    if name == OPT_OUTS:
        raise KeyRefused("fixed", "The opt-out key cannot be entered or replaced here.")
    text = value.strip() if isinstance(value, str) else ""
    if not _VALUE.fullmatch(text):
        raise KeyRefused(
            "invalid", "This does not look like a key. Copy it again, with nothing before or after."
        )
    _store().write(name, text)
    return state(name)


def create(name: str, *, opt_outs_exist: bool) -> Key:
    _known(name)
    if name != OPT_OUTS:
        raise KeyRefused("fixed", "This key comes from the service. Medici cannot make one.")
    now = state(name, opt_outs_exist=opt_outs_exist)
    if now.state == "lost":
        raise KeyRefused(
            "lost",
            "People have asked to be left out, but the key that remembers them is missing or cannot"
            " be read. A new key would forget them, so none was made. Put the old key back.",
        )
    if now != Key(name, "not_set", None) or not _store().create(name, secrets.token_hex(32)):
        raise KeyRefused("already_set", "There is already an opt-out key.")
    return state(name)


def delete(name: str) -> Key:
    """Remove the key stored here. One set in the terminal stays in use."""
    _known(name)
    if name == OPT_OUTS:
        raise KeyRefused("fixed", "The opt-out key stays: without it every opt-out is forgotten.")
    _store().delete(name)
    return state(name)


def test(name: str, *, ask: Ask | None = None) -> str:
    """Ask the service whether it accepts the key: accepted, refused or unreachable.

    One fixed question for each service. It runs no model and says nothing about the user.
    """
    from medici.model.client import TransportError

    _known(name)
    if name == OPT_OUTS:
        raise KeyRefused("fixed", "The opt-out key is used only on this computer.")
    key = current(name)
    if not key:
        raise KeyRefused("not_set", "Add the key first.")
    if name == ANTHROPIC:
        from medici.model.anthropic_client import ANTHROPIC_BASE_URL, ANTHROPIC_VERSION

        url = f"{ANTHROPIC_BASE_URL}/v1/models?limit=1"
        headers = {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
    else:
        url = "https://api.logo.dev/v2/search?q=logo.dev"
        headers = {"Authorization": f"Bearer {key}"}
    try:
        status = (ask or get_status)(url, headers)
    except TransportError:
        return "unreachable"
    if 200 <= status < 300:
        return "accepted"
    return "refused" if status in (401, 403) else "unreachable"


def get_status(url: str, headers: dict[str, str]) -> int:
    from medici.model.http import get_status as ask

    return ask(url, headers)
