"""Tests for the multi-page crawl (issue E3-1)."""

from __future__ import annotations

from http.client import RemoteDisconnected
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

import pytest

from fixtures.serve import start_in_thread
from medici.crawl.crawler import MAX_PAGES, crawl
from medici.fetch.allowlist import NotAllowed
from medici.fetch.fetcher import Fetcher, Page, ResponseTooLarge, Skipped, TooManyRedirects

BASE = "https://brightloom.example.test"


class StubFetcher:
    """Answers every URL with a page unless ``answers`` gives that path something else."""

    def __init__(self, answers=None):
        self.answers = answers or {}
        self.requested: list[str] = []

    def get(self, url):
        self.requested.append(url)
        answer = self.answers.get(urlsplit(url).path, url)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, Skipped):
            return answer
        return Page(markdown="text", url=answer, fetched_at=1.0)


class EmptySite(StubFetcher):
    """Every page is missing, so the crawl tries every address it knows."""

    def get(self, url):
        self.requested.append(url)
        raise HTTPError(url, 404, "", {}, None)


def paths(urls):
    return [urlsplit(u).path for u in urls]


def test_visits_start_page_then_each_main_section():
    fetcher = StubFetcher()
    pages = crawl(BASE + "/", fetcher)
    assert paths(p.url for p in pages) == [
        "/", "/team/", "/about/", "/careers/", "/blog/", "/press/",
    ]


def test_stops_after_ten_attempts():
    fetcher = EmptySite()
    assert crawl(BASE + "/", fetcher) == []
    assert len(fetcher.requested) == 10


@pytest.mark.parametrize("start", ["/", "/careers/fleet-intern.html"])
def test_career_and_press_are_tried_within_the_budget(start):
    fetcher = EmptySite()
    crawl(BASE + start, fetcher)
    assert {"/career/", "/press/"} <= set(paths(fetcher.requested))
    assert len(fetcher.requested) == 10


def test_other_names_are_tried_only_for_sections_not_found():
    fetcher = StubFetcher({"/careers/": HTTPError(BASE, 404, "", {}, None)})
    pages = crawl(BASE + "/", fetcher)
    assert paths(fetcher.requested)[-1] == "/career/"
    assert paths(p.url for p in pages)[-1] == "/career/"
    assert not {"/our-team/", "/about-us/", "/jobs/"} & set(paths(fetcher.requested))


def test_section_that_redirects_home_counts_as_not_found():
    fetcher = StubFetcher({"/team/": BASE + "/"})
    crawl(BASE + "/", fetcher)
    assert "/our-team/" in paths(fetcher.requested)


def test_caller_cannot_raise_the_cap():
    fetcher = EmptySite()
    crawl(BASE + "/careers/fleet-intern.html", fetcher, budget=500)
    assert len(fetcher.requested) == MAX_PAGES == 10


@pytest.mark.parametrize(("budget", "expected"), [(3, 3), (1, 1), (0, 0), (-1, 0)])
def test_smaller_budget_is_respected(budget, expected):
    fetcher = StubFetcher()
    crawl(BASE + "/", fetcher, budget=budget)
    assert len(fetcher.requested) == expected


def test_failed_and_skipped_pages_use_up_the_budget():
    fetcher = StubFetcher({
        "/team/": Skipped(reason="robots", url=BASE + "/team/"),
        "/about/": HTTPError(BASE + "/about/", 404, "", {}, None),
    })
    pages = crawl(BASE + "/", fetcher, budget=4)
    assert paths(fetcher.requested) == ["/", "/team/", "/about/", "/careers/"]
    assert paths(p.url for p in pages) == ["/", "/careers/"]


@pytest.mark.parametrize(
    "error",
    [
        HTTPError(BASE, 500, "", {}, None),
        URLError("refused"),
        TimeoutError(),
        RemoteDisconnected(),
        ResponseTooLarge(1),
        TooManyRedirects(BASE),
        NotAllowed(BASE),
        LookupError("unknown encoding: x"),
        ValueError("bad redirect"),
    ],
    ids=lambda e: type(e).__name__,
)
def test_fetch_error_does_not_stop_the_crawl(error):
    pages = crawl(BASE + "/", StubFetcher({"/": error}), budget=2)
    assert paths(p.url for p in pages) == ["/team/"]


def test_every_request_stays_on_the_start_host():
    fetcher = StubFetcher()
    crawl("http://127.0.0.1:8765/careers/", fetcher)
    assert {u.split("/")[2] for u in fetcher.requested} == {"127.0.0.1:8765"}


def test_start_page_outside_the_allowlist_is_not_fetched():
    fetcher = StubFetcher()
    crawl(BASE + "/private/", fetcher)
    assert "/private/" not in paths(fetcher.requested)
    assert "/team/" in paths(fetcher.requested)


def test_start_query_is_kept_and_fragment_dropped():
    fetcher = StubFetcher()
    crawl(BASE + "/careers/?job=7#apply", fetcher, budget=1)
    assert fetcher.requested == [BASE + "/careers/?job=7"]


def test_start_section_is_not_fetched_twice():
    fetcher = StubFetcher()
    crawl(BASE + "/team", fetcher)
    assert [p.rstrip("/") for p in paths(fetcher.requested)].count("/team") == 1


@pytest.mark.parametrize(
    "landed",
    ["https://other.example.test/team/", BASE + ":8443/team/", BASE + "/login"],
)
def test_page_redirected_off_the_site_or_allowlist_is_dropped(landed):
    pages = crawl(BASE + "/", StubFetcher({"/team/": landed}), budget=2)
    assert paths(p.url for p in pages) == ["/"]


def test_redirect_to_www_is_the_same_site():
    landed = "https://www.brightloom.example.test/team/"
    pages = crawl(BASE + "/", StubFetcher({"/team/": landed}), budget=2)
    assert pages[1].url == landed


def test_two_paths_landing_on_one_page_return_it_once():
    fetcher = StubFetcher({"/about/": BASE + "/team"})
    pages = crawl(BASE + "/", fetcher, budget=3)
    assert paths(p.url for p in pages) == ["/", "/team/"]


@pytest.mark.parametrize("url", ["brightloom.example.test", "ftp://brightloom.example.test/", ""])
def test_start_url_must_be_a_web_address(url):
    with pytest.raises(ValueError, match="http"):
        crawl(url, StubFetcher())


@pytest.mark.integration
def test_crawls_the_fixture_site():
    server, base = start_in_thread()
    try:
        fetcher = Fetcher(allow_fixture_hosts=True, sleep=lambda _s: None)
        pages = crawl(base + "/careers/fleet-intern.html", fetcher)
    finally:
        server.shutdown()
        server.server_close()
    found = paths(p.url for p in pages)
    assert found == ["/careers/fleet-intern.html", "/team/", "/about/", "/careers/", "/blog/", "/"]
    assert "Marisol Quenby" in pages[1].markdown
