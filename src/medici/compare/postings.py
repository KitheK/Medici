"""The postings to compare on: a JSON file, or the owner's own test script.

The script is run once with a made-up search, only to see which postings it asks about. Its
web requests are refused, it is given a made-up key, and files it opens to write are not changed.
"""

from __future__ import annotations

import builtins
import contextlib
import getpass
import io
import json
import os
import runpy
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from medici.model.providers import PROVIDERS
from medici.posting import Posting

MOST = 100
_NO_KEY = "no-key-is-needed-here"


class NoPostings(Exception):
    """No posting could be read. The message is for the user and quotes nothing from the file."""


def read_postings(path: Path) -> list[Posting]:
    if not path.is_file():
        raise NoPostings(f"There is no file at {path}.")
    found = _from_script(path) if path.suffix == ".py" else _from_json(path)
    if not found:
        raise NoPostings(
            "No posting was found in that file. Give a JSON file such as"
            ' [{"company": "...", "title": "..."}] instead.'
        )
    return found[:MOST]


def _from_json(path: Path) -> list[Posting]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return [
            Posting(str(one["company"]), one.get("domain"), str(one["title"]), None, None)
            for one in data
        ]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise NoPostings(
            'The file must be a JSON list such as [{"company": "...", "title": "..."}].'
        ) from None


def _from_script(path: Path) -> list[Posting]:
    seen: dict[tuple[str, str], Posting] = {}

    def answer(_url: str, _headers: Any, body: dict[str, Any], **_more: Any) -> dict[str, Any]:
        with contextlib.suppress(KeyError, IndexError, TypeError):
            prompt = body["messages"][0]["content"]
            if "\nJob title: " in prompt:
                company, domain, title = (
                    _line(prompt, name) for name in ("Company", "Website", "Job title")
                )
                posting = Posting(company, domain or None, title, None, None)
                seen.setdefault((company, title), posting)
        return {
            "content": [{"type": "text", "text": "NOBODY"}],
            "stop_reason": "end_turn",
            "usage": {},
        }

    with _harmless(path, answer):
        try:
            runpy.run_path(str(path), run_name="__main__")
        except SystemExit:
            pass
        except Exception as error:  # noqa: BLE001 - its message could quote the postings
            if not seen:
                raise NoPostings(
                    f"The script stopped with {type(error).__name__} before it named a posting."
                ) from None
    return list(seen.values())


def _line(prompt: str, name: str) -> str:
    return prompt.split(f"\n{name}: ", 1)[1].split("\n", 1)[0].strip()


@contextlib.contextmanager
def _harmless(path: Path, answer: Any) -> Iterator[None]:
    """While the script runs: no network, no key asked for, nothing printed or written."""
    real_open = io.open

    def read_only(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if set(mode) & set("wax+"):
            file = os.devnull
            mode = mode.replace("x", "w")
        return real_open(file, mode, *args, **kwargs)

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise OSError("no network while the postings are read")

    quiet = io.StringIO()
    with (
        mock.patch("medici.discovery.search.default_post_json", answer),
        mock.patch("urllib.request.OpenerDirector.open", refuse),
        mock.patch("socket.socket.connect", refuse),
        mock.patch("socket.getaddrinfo", refuse),
        mock.patch.dict(os.environ, {one.key_variable: _NO_KEY for one in PROVIDERS.values()}),
        mock.patch.object(builtins, "input", lambda *_: "yes"),
        mock.patch.object(getpass, "getpass", lambda *_a, **_k: _NO_KEY),
        mock.patch.object(builtins, "open", read_only),
        mock.patch.object(io, "open", read_only),
        mock.patch.object(time, "sleep", lambda _seconds: None),
        mock.patch.object(sys, "argv", [str(path)]),
        mock.patch.object(sys, "path", [str(path.parent), *sys.path]),
        contextlib.redirect_stdout(quiet),
        contextlib.redirect_stderr(quiet),
    ):
        yield
