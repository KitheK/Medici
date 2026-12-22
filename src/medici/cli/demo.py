"""Stages for ``--demo``: the fixture site on this computer and the fake model. All invented."""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

from medici.cli.review import ReviewError, Stages
from medici.fetch import Fetcher
from medici.model import FakeModelClient

BANNER = (
    "DEMO: invented people, a local test site and a fake model. Nothing here is real.\n"
    "The test site runs only during this command, so its source links stop working afterwards."
)

_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
_SITE_DOMAIN = "brightloom.example.test"
# What the fake model "finds" on the fixture team page; each is checked against the page as usual.
_TEAM = (
    ("Marisol Quenby", "Technical Recruiter"),
    ("Tobias Wrenfield", "Senior Software Engineer, Fleet Software"),
    ("Ines Calderbrook", "Software Engineer, Fleet Software"),
    ("Dov Harkness", "Engineering Manager, Perception"),
    ("Saskia Penhallow", "Head of Talent"),
)


def _load_fixture_server() -> ModuleType:
    spec = importlib.util.spec_from_file_location("medici_fixture_server", _FIXTURES / "serve.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _model_replies(posting_text: str) -> list[dict]:
    folder = _FIXTURES / "postings"
    for case in json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["cases"]:
        if (folder / case["file"]).read_text(encoding="utf-8").strip() == posting_text.strip():
            fields = {name: value or "" for name, value in case["expected"].items()}
            rows = [{"name": n, "role_text": r, "excerpt": f"{n} {r}"} for n, r in _TEAM]
            return [fields, {"contacts": rows}]
    raise ReviewError("The demo only knows the invented postings in fixtures/postings.")


@contextmanager
def demo_stages(posting_text: str) -> Iterator[Stages]:
    if not (_FIXTURES / "serve.py").is_file():
        raise ReviewError("The demo needs a clone of the Medici repository with its fixtures.")
    replies = _model_replies(posting_text)
    server, base = _load_fixture_server().start_in_thread()

    def start_url_for(domain: str) -> str:
        if domain != _SITE_DOMAIN and not domain.endswith("." + _SITE_DOMAIN):
            raise ReviewError("The demo site only covers Brightloom Robotics postings.")
        return f"{base}/team/"

    try:
        yield Stages(
            client=FakeModelClient(replies),
            fetcher=Fetcher(allow_fixture_hosts=True),
            start_url_for=start_url_for,
        )
    finally:
        server.shutdown()
        server.server_close()
