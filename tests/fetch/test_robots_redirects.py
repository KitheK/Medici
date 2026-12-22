"""Redirected robots.txt files (issue E3-6)."""

from __future__ import annotations

from email.message import EmailMessage
from io import BytesIO
from urllib.error import HTTPError

import pytest

from medici.fetch.fetcher import Fetcher, Page, Skipped

WWW = "https://www.brightloom.example.test"
APEX = "https://brightloom.example.test"
PARTNER = "https://brightloom-careers.example.invalid"
ALLOW = b"User-agent: *\nAllow: /"
PRIVATE = b"User-agent: *\nDisallow: /private/"


class FakeWeb:
    """Serves bytes, or redirects when the value is a string. Anything else is a failure."""

    def __init__(self, urls):
        self.urls = urls
        self.requested: list[str] = []

    def __call__(self, req, timeout=0):  # noqa: ARG002
        url = req.full_url
        self.requested.append(url)
        if url not in self.urls:
            raise AssertionError(f"unexpected request: {url}")
        answer = self.urls[url]
        if not isinstance(answer, bytes):
            headers = EmailMessage()
            if answer:
                headers["Location"] = answer
            raise HTTPError(url, 301, "Moved", headers, None)
        return _Response(url, answer)


class _Response(BytesIO):
    def __init__(self, url, body):
        super().__init__(body)
        self.url = url
        self.headers = EmailMessage()
        self.headers["content-type"] = "text/html; charset=utf-8"

    def geturl(self):
        return self.url


def fetcher_for(web, *hosts, clock=None):
    now = clock if clock is not None else [0.0]

    def sleep(seconds):
        now[0] += seconds

    return Fetcher(
        company_hosts=frozenset(hosts), urlopen_fn=web, clock=lambda: now[0], sleep=sleep
    )


@pytest.mark.parametrize(("start", "other"), [(WWW, APEX), (APEX, WWW)])
def test_redirect_between_www_and_bare_domain_is_followed(start, other):
    web = FakeWeb({
        f"{start}/robots.txt": f"{other}/robots.txt",
        f"{other}/robots.txt": ALLOW,
        f"{start}/team/": b"<p>Our team</p>",
    })
    result = fetcher_for(web).get(f"{start}/team/")
    assert isinstance(result, Page)
    assert "Our team" in result.markdown


def test_relative_redirect_is_followed():
    web = FakeWeb({
        f"{APEX}/robots.txt": "/static/robots.txt",
        f"{APEX}/static/robots.txt": ALLOW,
        f"{APEX}/team/": b"<p>Our team</p>",
    })
    assert isinstance(fetcher_for(web).get(f"{APEX}/team/"), Page)


def test_rules_found_after_a_redirect_are_obeyed():
    web = FakeWeb({
        f"{WWW}/robots.txt": f"{APEX}/robots.txt",
        f"{APEX}/robots.txt": PRIVATE,
    })
    assert isinstance(fetcher_for(web).get(f"{WWW}/private/"), Skipped)


def test_redirect_to_another_named_company_host_is_followed():
    web = FakeWeb({
        f"{APEX}/robots.txt": f"{PARTNER}/robots.txt",
        f"{PARTNER}/robots.txt": ALLOW,
        f"{APEX}/team/": b"<p>Our team</p>",
    })
    fetcher = fetcher_for(web, "brightloom.example.test", "brightloom-careers.example.invalid")
    assert isinstance(fetcher.get(f"{APEX}/team/"), Page)


@pytest.mark.parametrize(
    "target",
    [
        "https://evil.example/robots.txt",
        "https://brightloom.example.test.evil.example/robots.txt",
        "https://www.other.example.test/robots.txt",
        "ftp://brightloom.example.test/robots.txt",
        "file://brightloom.example.test/robots.txt",
        "https://[broken/robots.txt",
        None,
    ],
)
def test_redirect_that_leaves_the_site_blocks_it_without_a_request(target):
    web = FakeWeb({f"{APEX}/robots.txt": target})
    assert isinstance(fetcher_for(web).get(f"{APEX}/team/"), Skipped)
    assert web.requested == [f"{APEX}/robots.txt"]


def test_second_hop_that_leaves_the_site_blocks_it():
    web = FakeWeb({
        f"{WWW}/robots.txt": f"{APEX}/robots.txt",
        f"{APEX}/robots.txt": "https://evil.example/robots.txt",
    })
    assert isinstance(fetcher_for(web).get(f"{WWW}/team/"), Skipped)


def test_redirect_loop_blocks_the_site():
    web = FakeWeb({
        f"{WWW}/robots.txt": f"{APEX}/robots.txt",
        f"{APEX}/robots.txt": f"{WWW}/robots.txt",
    })
    assert isinstance(fetcher_for(web).get(f"{WWW}/team/"), Skipped)
    assert len(web.requested) == 2


def test_endless_chain_of_redirects_blocks_the_site():
    web = FakeWeb({f"{APEX}/robots.txt": "/r0"} | {f"{APEX}/r{n}": f"/r{n + 1}" for n in range(50)})
    assert isinstance(fetcher_for(web).get(f"{APEX}/team/"), Skipped)
    assert len(web.requested) <= 6


def test_each_robots_hop_on_one_host_is_rate_limited():
    clock = [0.0]
    web = FakeWeb({
        f"{APEX}/robots.txt": "/static/robots.txt",
        f"{APEX}/static/robots.txt": ALLOW,
        f"{APEX}/team/": b"ok",
    })
    fetcher_for(web, clock=clock).get(f"{APEX}/team/")
    assert clock[0] == 2.0
