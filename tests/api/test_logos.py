"""Logos through the API: where one is, or none, at once (E15-11)."""

from __future__ import annotations

import dataclasses
import re
import threading
import time

import pytest

from medici.api.demo import demo_stages
from medici.logos.folder import DIRECTORY_ENV, Folder, logo_name
from medici.logos.source import Sites
from medici.logos.worker import WORKER_NAME, WORKERS
from tests.logos.test_logo_source import png

pytestmark = pytest.mark.integration
PNG = png(180)
NONE = {"logo": None, "size": None, "looking": False}


@pytest.fixture
def folder(monkeypatch, tmp_path) -> Folder:
    monkeypatch.setenv(DIRECTORY_ENV, str(tmp_path / "logos"))
    monkeypatch.delenv("MEDICI_LOGOS", raising=False)
    return Folder(tmp_path / "logos")


@pytest.fixture
def asked(monkeypatch) -> list[str]:
    """The companies looked for. Each site has a logo, at an address made from the name."""
    names: list[str] = []

    def find(_self, company, _sites, *, still_listed):
        assert still_listed()
        names.append(company)
        return f"{company.split()[0].lower()}.example", PNG

    monkeypatch.setattr(Sites, "find", find)
    return names


@pytest.fixture
def app(start, folder):
    """The demo's listings, but with files, as the real app has."""
    return start(dataclasses.replace(demo_stages(delay=0), demo=False))


def listing(client) -> dict:
    return client.get("/api/listings").json["listings"][0]


def wait_for(client, listing_id) -> str:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        answer = client.get(f"/api/logos/{listing_id}").json
        if answer["logo"]:
            return answer["logo"]
        time.sleep(0.02)
    raise AssertionError("no logo came")


def test_a_role_says_where_its_logo_is_once_it_is_kept(app, asked):
    row = listing(app)
    first = app.get(f"/api/logos/{row['id']}")
    assert (first.status, first.json) == (200, {"logo": None, "size": None, "looking": True})
    assert first.headers["cache-control"] == "no-store"
    address = wait_for(app, row["id"])
    where, _and, version = address.partition("&v=")
    assert where == f"/api/logo?domain={row['company'].split()[0].lower()}.example"
    assert re.fullmatch("[0-9a-f]{12}", version)
    assert app.get(f"/api/logos/{row['id']}").json["size"] == 180
    reply = app.get(address)
    assert (reply.status, reply.headers["content-type"], reply.body) == (200, "image/png", PNG)
    assert reply.headers["cache-control"] == "private, max-age=2592000, immutable"
    assert asked == [row["company"]]


def test_a_logo_that_changes_gets_another_address(app, asked, folder):
    """The browser keeps an image for 30 days, so the old address would show the old one."""
    row = listing(app)
    before = wait_for(app, row["id"])
    drawing = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"/>'
    folder.write(logo_name(before.partition("&")[0].partition("=")[2]), drawing)
    after = app.get(f"/api/logos/{row['id']}").json
    assert after["logo"] != before and after["size"] is None  # a drawing has no size
    assert app.get(after["logo"]).body == drawing


def test_a_domain_may_be_written_as_an_address(app, folder):
    folder.write(logo_name("oakmoss.example"), PNG)
    for written in (
        "oakmoss.example",
        "https%3A%2F%2Fwww.Oakmoss.example%2Fcareers",
        "jobs.oakmoss.example",
    ):
        assert app.get(f"/api/logo?domain={written}").body == PNG


@pytest.mark.privacy
@pytest.mark.parametrize(
    "query",
    [
        "?domain=unknown.example",
        "?domain=boards.greenhouse.io",
        "?domain=127.0.0.1",
        "?domain=",
        "?domain=..%2F..%2Fetc%2Fpasswd",
        "?domain=a.example&domain=b.example",
        "",
    ],
)
def test_asking_for_a_domain_never_makes_medici_fetch_anything(app, asked, folder, query):
    """Otherwise any address could be tried out through Medici."""
    reply = app.get(f"/api/logo{query}")
    assert (reply.status, reply.json["error"]["code"]) == (404, "no_logo")
    assert asked == [] and not folder.exists()


@pytest.mark.privacy
def test_nothing_in_a_drawing_can_run_or_load(app, folder):
    drawing = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0h9v9z"/></svg>'
    folder.write(logo_name("oakmoss.example"), drawing)
    reply = app.get("/api/logo?domain=oakmoss.example")
    assert (reply.headers["content-type"], reply.body) == ("image/svg+xml", drawing)
    policy = reply.headers["content-security-policy"]
    assert policy == "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    assert reply.headers["x-content-type-options"] == "nosniff"


def test_a_role_that_is_gone_has_no_logo_and_nothing_is_asked(app, asked, folder):
    reply = app.get("/api/logos/999999")
    assert (reply.status, reply.json) == (200, NONE)  # a 404 would stand in the browser's console
    assert asked == [] and not folder.exists()


def test_logos_can_be_switched_off(app, asked, folder, monkeypatch):
    monkeypatch.setenv("MEDICI_LOGOS", "off")
    folder.write(logo_name("oakmoss.example"), PNG)
    assert app.get(f"/api/logos/{listing(app)['id']}").json == NONE
    assert app.get("/api/logo?domain=oakmoss.example").status == 404
    assert asked == []


@pytest.mark.privacy
def test_the_demo_asks_nobody_and_shows_letters(client, asked, folder):
    workers = threading.active_count()
    folder.write(logo_name("oakmoss.example"), PNG)
    assert client.get(f"/api/logos/{listing(client)['id']}").json == NONE
    assert client.get("/api/logo?domain=oakmoss.example").status == 404
    assert asked == [] and threading.active_count() <= workers + 4  # only request threads


def test_no_folder_to_keep_logos_in_means_no_logo(app, asked, monkeypatch):
    def nowhere():
        raise RuntimeError("no home folder")

    monkeypatch.setattr("medici.logos.folder.default_directory", nowhere)
    assert app.get(f"/api/logos/{listing(app)['id']}").json == NONE
    assert asked == []


def test_each_part_of_the_app_has_its_own_few_workers(app, asked):
    before = threading.enumerate()  # the threads, not their numbers: those are used again
    rows = app.get("/api/listings").json["listings"]
    for row in rows:
        app.get(f"/api/logos/{row['id']}")
    workers = [
        thread
        for thread in threading.enumerate()
        if thread.name == WORKER_NAME and thread not in before
    ]
    # The made-up web goes when this test ends, so the worker must be done with it by then.
    companies = {row["company"] for row in rows}
    deadline = time.monotonic() + 10
    while len(asked) < len(companies) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert 1 <= len(workers) <= WORKERS
    assert sorted(asked) == sorted(companies)
