"""Opening each posting once, politely, against an invented web (E10-5)."""

from __future__ import annotations

import json
import threading
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from http.client import IncompleteRead
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

import pytest

from medici.listings.models import RawListing
from medici.listings.store import add_listings, init_listings, list_live
from medici.optout.service import opt_out_person
from medici.sources.postings import read as page_reader
from medici.sources.postings.read import MAX_PAGES, PostingReader, fetch_descriptions
from medici.store.db import connect, init_schema
from medici.store.identity import PersonKey

NOW = datetime(2026, 12, 30, tzinfo=UTC)
TEXT = "You will write Python with a small team that ships every week. " * 4
PAGE = (
    '<script type="application/ld+json">'
    + json.dumps({"@type": "JobPosting", "description": TEXT})
    + "</script>"
).encode()
URL = "https://careers.oakmoss.example/job/1"


LATER_TODAY = format_datetime(datetime.now(UTC) + timedelta(hours=5), usegmt=True)


class Response(BytesIO):
    status = 200


class Web:
    def __init__(self, pages: dict) -> None:
        self.pages = pages
        self.asked: list[str] = []
        self.sent: list[tuple[str, float]] = []
        self.now = 100.0
        self.retry_after = ""
        self._lock = threading.Lock()

    def open(self, request, timeout=None):
        url = request.full_url
        assert url.isascii()
        with self._lock:
            self.asked.append(url)
            self.sent.append((urlsplit(url).netloc, self.now))
        answer = self.pages.get(url, 404)
        if isinstance(answer, list):  # one answer after the other
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Response):
            return answer
        if isinstance(answer, bytes):
            return Response(answer)
        if isinstance(answer, Exception):
            raise answer
        location = answer if isinstance(answer, str) else ""
        code = 302 if isinstance(answer, str) else answer
        raise HTTPError(
            url, code, "no", {"Location": location, "Retry-After": self.retry_after}, None
        )

    def sleep(self, seconds: float) -> None:
        with self._lock:
            self.now += seconds

    def reader(self) -> PostingReader:
        return PostingReader(urlopen_fn=self.open, clock=lambda: self.now, sleep=self.sleep)

    @property
    def opened(self) -> list[str]:
        return [url for url in self.asked if not url.endswith("/robots.txt")]


def listing(url: str = URL, **changes) -> RawListing:
    return replace(
        RawListing("simplify", "Oakmoss", "Intern", url, ("Toronto",), NOW, None, None), **changes
    )


@pytest.fixture
def conn(tmp_path):
    conn = connect(tmp_path / "medici.db")
    init_schema(conn)
    init_listings(conn)
    yield conn
    conn.close()


def run(conn, web: Web, *rows: RawListing) -> list[str | None]:
    """What a refresh does. Returns the descriptions the listings then have, in their order."""
    add_listings(conn, rows, now=NOW)
    add_listings(conn, fetch_descriptions(conn, web.reader, now=NOW), now=NOW)
    found = {row.raw.url: row.raw.description for row in list_live(conn, now=NOW)}
    return [found[row.url] for row in rows]


def test_a_listing_without_a_description_gets_the_one_on_its_page(conn):
    assert run(conn, Web({URL: PAGE}), listing()) == [TEXT.strip()]


def test_only_live_listings_without_one_are_opened_and_never_pasted_ones(conn):
    web = Web({})
    have = listing("https://a.example/1", description="Here already.")
    pasted = listing("https://b.example/1", source="pasted")
    run(conn, web, have, pasted)
    assert web.asked == []


@pytest.mark.privacy
def test_a_description_blanked_for_someone_who_opted_out_is_not_read_again(conn):
    web = Web({URL: PAGE})
    run(conn, web, listing(description="Ask Wren Tallow."))
    conn.execute("UPDATE listings SET description = ''")  # what forgetting a person leaves
    conn.commit()
    run(conn, web)
    assert web.asked == []


def test_a_page_without_one_is_not_opened_again(conn):
    web = Web({URL: b"<html>Loading</html>"})
    assert run(conn, web, listing()) == [None]
    run(conn, web)
    assert web.opened == [URL]


@pytest.mark.parametrize("gone", [404, 403, 410])
def test_a_page_that_refuses_is_not_opened_again(conn, gone):
    web = Web({URL: gone})
    run(conn, web, listing())
    run(conn, web)
    assert web.opened == [URL]


@pytest.mark.parametrize("failure", [URLError("offline"), TimeoutError(), 500, 503, 429])
def test_a_page_that_could_not_be_reached_is_tried_at_the_next_refresh(conn, failure):
    web = Web({URL: failure})
    assert run(conn, web, listing()) == [None]
    web.pages[URL] = PAGE
    run(conn, web)
    assert list_live(conn, now=NOW)[0].raw.description == TEXT.strip()


@pytest.mark.parametrize("failure", [URLError("offline"), TimeoutError(), 500])
def test_being_offline_does_not_mean_a_page_has_none(conn, failure):
    """Without robots.txt nothing is opened, but that is no answer about the page."""
    second = "https://careers.oakmoss.example/job/2"
    web = Web({"https://careers.oakmoss.example/robots.txt": failure, URL: PAGE, second: PAGE})
    assert run(conn, web, listing(), listing(second)) == [None, None]
    assert web.opened == []
    del web.pages["https://careers.oakmoss.example/robots.txt"]
    run(conn, web)
    assert sorted(web.opened) == [URL, second]


@pytest.mark.parametrize("busy", [429, 503])
@pytest.mark.parametrize("where", ["page", "robots"])
def test_a_busy_site_is_left_alone_for_a_minute_and_then_until_the_next_refresh(conn, busy, where):
    """All customers of a hiring service count: it is one site to them too."""
    first, second = "https://a.jobsite.example/1", "https://b.jobsite.example/2"
    asked = first if where == "page" else "https://a.jobsite.example/robots.txt"
    web = Web({asked: busy, first: busy, second: PAGE})
    assert run(conn, web, listing(first), listing(second)) == [None, None]
    assert second not in web.asked
    times = [at for (_host, at), url in zip(web.sent, web.asked, strict=True) if url == asked]
    assert len(times) == 3
    assert all(b - a >= 60 for a, b in zip(times, times[1:], strict=False))


def test_a_site_that_was_busy_for_a_moment_is_read(conn):
    web = Web({URL: [429, PAGE]})
    assert run(conn, web, listing()) == [TEXT.strip()]


@pytest.mark.parametrize(
    ("said", "least"),
    [
        ("90", 90),
        ("5", 5),
        ("soon", 60),
        ("86400", None),
        ("99999999999", None),
        (LATER_TODAY, None),
    ],
)
def test_a_site_may_say_how_long_to_wait(conn, said, least):
    web = Web({URL: [429, PAGE]})
    web.retry_after = said
    found = run(conn, web, listing())
    if least is None:  # too long for one refresh
        assert found == [None] and web.now < 1000
    else:
        times = [at for (_h, at), url in zip(web.sent, web.asked, strict=True) if url == URL]
        assert found == [TEXT.strip()] and least <= times[1] - times[0] <= least + 1


def test_one_request_a_second_for_each_site(conn):
    hosts = ["a.jobsite.example", "b.jobsite.example", "a.jobsite.example"]
    web = Web({f"https://{host}/{n}": PAGE for n, host in enumerate(hosts)})
    found = run(conn, web, *(listing(f"https://{h}/{n}") for n, h in enumerate(hosts)))
    assert found == [TEXT.strip()] * 3
    times = [at for _host, at in web.sent]
    assert len(times) == 5  # two robots.txt and three pages
    assert all(b - a >= 1 for a, b in zip(times, times[1:], strict=False))


def test_robots_txt_is_obeyed(conn):
    rules = b"User-agent: *\nDisallow: /job\n"
    web = Web({"https://careers.oakmoss.example/robots.txt": rules, URL: PAGE})
    assert run(conn, web, listing()) == [None]
    assert web.opened == []


@pytest.mark.parametrize(
    "url",
    [
        "http://careers.oakmoss.example/1",
        "https://www.linkedin.com/jobs/view/1",
        "https://ca.linkedin.com/jobs/view/1",
        "https://127.0.0.1/1",
        "https://printer.local/1",
        "https://careers.oakmoss.example:8443/1",
        "https://user:secret@jobs.example.test/1",
    ],
)
def test_an_address_medici_may_not_read_is_never_asked(conn, url):
    web = Web({url: PAGE})
    assert run(conn, web, listing(url)) == [None]
    assert web.asked == []


def test_one_page_that_cannot_be_read_does_not_cost_the_others_theirs(conn, monkeypatch):
    second = "https://careers.oakmoss.example/job/2"
    read = page_reader.description_in

    def fails_on_the_first(page):
        if "BAD" in page:
            raise AssertionError("careers.oakmoss.example")
        return read(page)

    monkeypatch.setattr(page_reader, "description_in", fails_on_the_first)
    web = Web({URL: b"BAD", second: PAGE})
    assert run(conn, web, listing(), listing(second)) == [None, TEXT.strip()]
    run(conn, web)
    assert sorted(web.opened) == [URL, second]


class Cut(Response):
    """The connection is lost while the body is read."""

    def read(self, *_args):
        raise TimeoutError


def test_rules_that_were_cut_off_do_not_mean_a_page_has_none(conn):
    robots = "https://careers.oakmoss.example/robots.txt"
    web = Web({robots: Cut(b""), URL: PAGE})
    assert run(conn, web, listing()) == [None]
    web.pages[robots] = b""
    assert run(conn, web, listing()) == [TEXT.strip()]


def test_rules_cut_off_by_the_server_do_not_mean_a_page_has_none(conn):
    robots = "https://careers.oakmoss.example/robots.txt"
    web = Web({robots: IncompleteRead(b"User"), URL: PAGE})
    assert run(conn, web, listing()) == [None]
    del web.pages[robots]
    assert run(conn, web, listing()) == [TEXT.strip()]


def test_a_listing_that_goes_meanwhile_does_not_cost_the_others_theirs(conn):
    second = "https://careers.oakmoss.example/job/2"
    add_listings(conn, [listing(), listing(second)], now=NOW)
    web = Web({second: PAGE})
    path = conn.execute("PRAGMA database_list").fetchone()[2]

    def reader():
        with closing(connect(path)) as other:
            other.execute("DELETE FROM listings WHERE url = ?", (URL,))
            other.commit()
        return web.reader()

    assert [raw.url for raw in fetch_descriptions(conn, reader, now=NOW)] == [second]


def test_pages_are_opened_with_the_opener_that_checks_addresses(monkeypatch):
    local = [(2, 1, 6, "", ("127.0.0.1", 443))]
    monkeypatch.setattr("socket.getaddrinfo", lambda *_args, **_options: local)
    monkeypatch.setattr("socket.socket.connect", lambda *_args: pytest.fail("it connected"))
    with pytest.raises(page_reader.Later):
        PostingReader(sleep=lambda _seconds: None).description(URL)


def test_endless_rules_are_not_read_to_the_end(conn):
    robots = "https://careers.oakmoss.example/robots.txt"
    sizes = []

    class Endless(Response):
        def read(self, size=-1):
            sizes.append(size)
            return b"# x\n" * (size // 4)

    assert run(conn, Web({robots: Endless(b""), URL: PAGE}), listing()) == [TEXT.strip()]
    assert sizes and all(0 < size <= 1_000_000 for size in sizes)


def test_a_redirect_is_followed_on_the_same_host_only(conn):
    web = Web({URL: "/job/1-en?a=b", f"{URL}-en?a=b": PAGE})
    assert run(conn, web, listing()) == [TEXT.strip()]
    other = "https://b.oakmoss.example/2"
    web = Web({other: "https://login.elsewhere.example/"})
    assert run(conn, web, listing(other)) == [None]
    assert not [url for url in web.asked if "elsewhere" in url]


def test_a_redirect_to_plain_http_on_the_same_host_is_followed_over_https(conn):
    web = Web({URL: "http://careers.oakmoss.example/job/1-en", f"{URL}-en": PAGE})
    assert run(conn, web, listing()) == [TEXT.strip()]
    assert all(url.startswith("https://") for url in web.asked)


def test_robots_txt_may_move_within_the_host_only(conn):
    robots = "https://careers.oakmoss.example/robots.txt"
    web = Web({robots: "/en/robots.txt", URL: PAGE})
    assert run(conn, web, listing()) == [TEXT.strip()]
    other = "https://b.oakmoss.example"
    web = Web({f"{other}/robots.txt": "https://elsewhere.example/robots.txt", f"{other}/1": PAGE})
    assert run(conn, web, listing(f"{other}/1")) == [None]


def test_a_redirect_to_an_address_with_accents(conn):
    """A server sends the bytes as they are; the library reads them as Latin-1."""
    raw = "/job/Développeur 1".encode().decode("latin-1")
    web = Web({URL: raw, "https://careers.oakmoss.example/job/D%C3%A9veloppeur%201": PAGE})
    assert run(conn, web, listing()) == [TEXT.strip()]


def test_a_page_too_large_is_left(conn):
    assert run(conn, Web({URL: PAGE + b" " * 6_000_000}), listing()) == [None]


def test_bamboohr_is_asked_for_its_public_json(conn):
    url = "https://oakmoss.bamboohr.com/careers/260/"
    data = json.dumps({"result": {"jobOpening": {"description": TEXT}}}).encode()
    web = Web({"https://oakmoss.bamboohr.com/careers/260/detail": data})
    assert run(conn, web, listing(url)) == [TEXT.strip()]


def test_a_refresh_opens_a_bounded_number_and_the_next_one_goes_on(conn, monkeypatch):
    monkeypatch.setattr("medici.sources.postings.read.MAX_PAGES", 2)
    urls = [f"https://careers.oakmoss.example/job/{n}" for n in range(3)]
    web = Web(dict.fromkeys(urls, PAGE))
    assert run(conn, web, *map(listing, urls)).count(None) == 1
    run(conn, web)
    assert sorted(web.opened) == urls
    assert MAX_PAGES >= 200


@pytest.mark.privacy
def test_nothing_about_a_posting_is_logged(conn, caplog, capfd):
    caplog.set_level("DEBUG")
    web = Web({URL: URLError("careers.oakmoss.example")})
    run(conn, web, listing())
    assert "akmoss" not in caplog.text + "".join(capfd.readouterr())


@pytest.mark.privacy
def test_no_page_is_opened_while_nobody_can_tell_who_opted_out(conn, monkeypatch, tmp_path):
    """Its text could not be kept, so the visit would be for nothing, at every refresh."""
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", "invented-opt-out-key-of-32-bytes-or-more")
    opt_out_person(conn, PersonKey(name="Wren Tallow", company="Oakmoss"))
    monkeypatch.delenv("MEDICI_SUPPRESSION_KEY")
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "no-keys"))
    web = Web({URL: PAGE})
    assert run(conn, web, listing()) == [None]
    assert web.asked == []
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", "invented-opt-out-key-of-32-bytes-or-more")
    assert run(conn, web, listing()) == [TEXT.strip()]


@pytest.mark.privacy
def test_a_page_that_names_someone_who_opted_out_is_opened_once_and_not_kept(conn, monkeypatch):
    monkeypatch.setenv("MEDICI_SUPPRESSION_KEY", "invented-opt-out-key-of-32-bytes-or-more")
    opt_out_person(conn, PersonKey(name="Wren Tallow", company="Oakmoss"))
    web = Web({URL: PAGE.replace(b"small team", b"small team of Wren Tallow")})
    assert run(conn, web, listing()) == [None]
    run(conn, web)
    assert web.opened == [URL]
