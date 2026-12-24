"""Logos through the API: an image, or nothing, at once (E15-3)."""

from __future__ import annotations

import dataclasses
import threading
import time

import pytest

from medici.api.demo import demo_stages
from medici.logos.folder import DIRECTORY_ENV, Folder, file_name
from medici.logos.source import LogoDev
from medici.logos.worker import WORKER_NAME
from medici.settings import keys

pytestmark = pytest.mark.integration
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40
KEY = "sk_invented_000001"


@pytest.fixture
def folder(monkeypatch, tmp_path) -> Folder:
    monkeypatch.setenv(DIRECTORY_ENV, str(tmp_path / "logos"))
    monkeypatch.delenv("MEDICI_LOGO_KEY", raising=False)
    return Folder(tmp_path / "logos")


@pytest.fixture
def asked(monkeypatch) -> list[str]:
    """The companies Logo.dev was asked about. It always has a logo."""
    names: list[str] = []

    def find(_self, company, _key, *, still_listed):
        assert still_listed()
        names.append(company)
        return PNG

    monkeypatch.setattr(LogoDev, "find", find)
    return names


@pytest.fixture
def app(start, folder):
    """The demo's listings, but with a key store, as the real app has."""
    return start(dataclasses.replace(demo_stages(delay=0), demo=False))


def listing(client) -> dict:
    return client.get("/api/listings").json["listings"][0]


def wait_for(client, path):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        reply = client.get(path)
        if reply.headers["content-type"].startswith("image/"):
            return reply
        time.sleep(0.02)
    raise AssertionError("no logo came")


def test_a_logo_is_missing_at_first_and_there_later(app, asked, monkeypatch):
    monkeypatch.setenv("MEDICI_LOGO_KEY", KEY)
    row = listing(app)
    first = app.get(f"/api/listings/{row['id']}/logo")
    assert (first.status, first.json["error"]["code"]) == (404, "no_logo")
    reply = wait_for(app, f"/api/listings/{row['id']}/logo")
    assert (reply.status, reply.headers["content-type"], reply.body) == (200, "image/png", PNG)
    assert asked == [row["company"]]


def test_the_pages_own_address_is_never_an_error(app, asked, monkeypatch):
    """Browsers note every 404 in their console, so the page asks where 'none' is an answer."""
    row = listing(app)
    for path in (f"/api/logos/{row['id']}", "/api/logos/999999"):
        reply = app.get(path)
        assert (reply.status, reply.json) == (200, {"logo": None})
        assert reply.headers["cache-control"] == "no-store"
    monkeypatch.setenv("MEDICI_LOGO_KEY", KEY)
    assert wait_for(app, f"/api/logos/{row['id']}").body == PNG


def test_a_role_that_is_gone_has_no_logo_and_nothing_is_asked(app, asked, folder, monkeypatch):
    monkeypatch.setenv("MEDICI_LOGO_KEY", KEY)
    assert app.get("/api/listings/999999/logo").status == 404
    assert asked == [] and not folder.exists()


def test_a_logo_kept_here_is_not_shown_without_a_key(app, asked, folder):
    row = listing(app)
    folder.write(file_name(row["company"]), PNG)
    assert app.get(f"/api/listings/{row['id']}/logo").status == 404
    assert asked == []


def test_the_demo_asks_nobody_and_shows_letters(client, asked, folder, monkeypatch):
    monkeypatch.setenv("MEDICI_LOGO_KEY", KEY)
    monkeypatch.setattr(keys, "current", lambda _name: pytest.fail("the demo looked for a key"))
    workers = threading.active_count()
    row = listing(client)
    folder.write(file_name(row["company"]), PNG)
    assert client.get(f"/api/listings/{row['id']}/logo").status == 404
    assert client.get(f"/api/logos/{row['id']}").json == {"logo": None}
    assert asked == [] and threading.active_count() <= workers + 4  # only request threads


def test_no_folder_to_keep_logos_in_means_no_logo(app, asked, monkeypatch):
    monkeypatch.setenv("MEDICI_LOGO_KEY", KEY)

    def nowhere():
        raise RuntimeError("no home folder")

    monkeypatch.setattr("medici.logos.folder.default_directory", nowhere)
    row = listing(app)
    assert app.get(f"/api/listings/{row['id']}/logo").status == 404
    assert asked == []


def test_each_part_of_the_app_has_one_worker(app, asked, monkeypatch):
    monkeypatch.setenv("MEDICI_LOGO_KEY", KEY)
    before = threading.enumerate()  # the threads, not their numbers: those are used again
    rows = app.get("/api/listings").json["listings"]
    for row in rows:
        app.get(f"/api/logos/{row['id']}")
    workers = [
        thread
        for thread in threading.enumerate()
        if thread.name == WORKER_NAME and thread not in before
    ]
    # The made-up Logo.dev goes when this test ends, so the worker must be done with it by then.
    deadline = time.monotonic() + 10
    while len(asked) < len(rows) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert (len(workers), len(asked)) == (1, len(rows))
