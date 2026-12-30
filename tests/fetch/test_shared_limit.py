"""One request a second to a site, whichever part of the program asks (E15-12)."""

from __future__ import annotations

import threading

import pytest

from medici.fetch import ratelimit
from medici.fetch.fetcher import Fetcher
from medici.fetch.ratelimit import RateLimiter, limiter_for, site_key
from medici.logos.source import Sites
from medici.sources.postings.read import PostingReader


class Clock:
    def __init__(self) -> None:
        self.now = 50.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)


def test_threads_that_ask_at_the_same_moment_go_one_after_the_other():
    clock = Clock()  # time stands still, so each has to wait for all those before it
    all_asked = threading.Barrier(4, timeout=10)

    def sleep(seconds: float) -> None:
        clock.sleep(seconds)
        all_asked.wait()

    limiter = RateLimiter(clock=clock, sleep=sleep)
    threads = [threading.Thread(target=limiter.wait, args=("a.example",)) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert sorted(clock.slept) == [1, 2, 3, 4]


def test_every_part_that_reads_company_or_job_pages_shares_one_limit():
    shared = ratelimit.PROGRAM
    assert limiter_for(None, None) is shared
    assert Sites()._limiter is shared
    assert PostingReader()._limiter is shared
    assert Fetcher(company_hosts=frozenset({"a.example"}))._limiter is shared


def test_a_part_with_its_own_clock_has_its_own_limit():
    clock = Clock()
    assert limiter_for(clock, clock.sleep) is not ratelimit.PROGRAM


@pytest.mark.parametrize(
    ("host", "key"),
    [
        ("www.oakmoss.example", "oakmoss.example"),
        ("Oakmoss.Example:443", "oakmoss.example"),
        ("jobs.lever.co", "lever.co"),
        ("a.wd3.myworkdayjobs.com", "myworkdayjobs.com"),
        ("127.0.0.1:8000", "127.0.0.1"),
        ("localhost", "localhost"),
    ],
)
def test_all_names_of_a_site_count_as_one(host, key):
    assert site_key(host) == key


def test_the_shared_limit_counts_by_site(monkeypatch):
    clock = Clock()
    shared = RateLimiter(clock=clock, sleep=clock.sleep, key=site_key)
    for host in ("www.oakmoss.example", "oakmoss.example", "other.example"):
        shared.wait(host)
    assert clock.slept == [1]
