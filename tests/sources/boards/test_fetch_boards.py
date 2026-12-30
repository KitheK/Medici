import json
import threading
from datetime import timedelta
from urllib.error import HTTPError

import board_feeds as feeds
import pytest

from medici.fetch.ratelimit import RateLimiter
from medici.sources.boards import BoardCompany, BoardsUnavailable, fetch_boards

GH = BoardCompany("greenhouse", "maple")
LV = BoardCompany("lever", "birch", "Birch Systems")
AS = BoardCompany("ashby", "cedar")


class Web:
    """Answers from a dict; anything else fails like a dead company page."""

    def __init__(self, pages):
        self.pages = pages
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        page = self.pages.get(url)
        if page is None:
            raise OSError("HTTP 404")
        return page


class Clock(threading.local):
    """Each thread has its own time, so waits for different hosts do not add up."""

    now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def run(pages, *companies, **options):
    clock = Clock()
    limiter = RateLimiter(clock=clock, sleep=clock.sleep)
    return fetch_boards(Web(pages), companies, now=feeds.NOW, limiter=limiter, **options)


def greenhouse(*jobs, **options):
    return run({feeds.GREENHOUSE.format("maple"): feeds.greenhouse(*jobs)}, GH, **options)


def lever(*jobs):
    return run({feeds.LEVER.format("birch"): feeds.lever(*jobs)}, LV)


def ashby(*jobs):
    return run({feeds.ASHBY.format("cedar"): feeds.ashby(*jobs)}, AS)


def test_reads_greenhouse():
    (role,) = greenhouse(feeds.greenhouse_job())
    assert role.source == "boards"
    assert role.company == "Maple Labs"
    assert role.title == "Software Intern 1"
    assert role.url == "https://job-boards.greenhouse.io/maple/jobs/1"
    assert role.locations == ("Toronto, ON",)
    assert role.posted_at == feeds.ago(1)
    assert role.company_domain is None
    assert role.description == "Build & test.\n- Python"


def test_any_posting_date_is_kept():
    (old,) = greenhouse(feeds.greenhouse_job(days=400))
    assert old.posted_at == feeds.ago(400)


def test_a_role_without_a_date_is_kept_without_one():
    # Greenhouse's `updated_at` is never used instead: any edit would make an old role look new.
    (role,) = greenhouse(feeds.greenhouse_job(first_published=None))
    assert role.posted_at is None


def test_reads_lever():
    (role,) = lever(feeds.lever_job())
    assert role.company == "Birch Systems"
    assert role.url == "https://jobs.lever.co/birch/1"
    assert role.locations == ("Toronto",)
    assert role.posted_at == feeds.ago(1)
    assert role.description == "Build things.\n\nYou have\n- Python\n- Curiosity\n\nApply soon."


def test_lever_country_decides_when_the_city_is_unclear():
    london = {"location": "London", "allLocations": ["London"]}
    vancouver = {"location": "Vancouver", "allLocations": ["Vancouver"]}
    assert len(lever(feeds.lever_job(categories=london, country="CA"))) == 1
    assert lever(feeds.lever_job(categories=london, country="GB")) == []
    assert lever(feeds.lever_job(categories=vancouver, country="US")) == []
    assert len(lever(feeds.lever_job(categories=vancouver, country=None))) == 1


def test_lever_other_locations_count():
    places = {"location": "New York", "allLocations": ["New York", "Toronto"]}
    (role,) = lever(feeds.lever_job(categories=places, country="US"))
    assert role.locations == ("New York", "Toronto")


def test_european_lever_companies_use_the_european_feed():
    company = BoardCompany("lever-eu", "birch")
    pages = {feeds.LEVER_EU.format("birch"): feeds.lever(feeds.lever_job())}
    assert len(run(pages, company)) == 1


def test_reads_ashby():
    (role,) = ashby(feeds.ashby_job())
    assert role.company == "Cedar"
    assert role.url == "https://jobs.ashbyhq.com/cedar/1"
    assert role.locations == ("Toronto Headquarters",)
    assert role.posted_at == feeds.ago(1)
    assert role.description == "Build things."


def test_ashby_skips_unlisted_jobs():
    assert ashby(feeds.ashby_job(isListed=False)) == []


@pytest.mark.parametrize("nested", [True, False])
def test_ashby_secondary_locations_count(nested):
    address = {"addressCountry": "Canada"}
    second = {"location": "HQ2", "address": {"postalAddress": address} if nested else address}
    job = feeds.ashby_job(
        location="New York",
        address={"postalAddress": {"addressCountry": "United States"}},
        secondaryLocations=[second],
    )
    (role,) = ashby(job)
    assert role.locations == ("New York", "HQ2")


def test_ashby_names_with_spaces_are_quoted():
    pages = {feeds.ASHBY.format("Cedar%20Labs%20Inc"): feeds.ashby(feeds.ashby_job())}
    assert len(run(pages, BoardCompany("ashby", "Cedar Labs Inc"))) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "Senior Software Engineer"},
        {"location": {"name": "Ontario, CA"}},
        {"location": None},
        {"absolute_url": "javascript:alert(1)"},
        {"title": None},
    ],
)
def test_one_unusable_job_is_dropped_and_the_rest_kept(changes):
    roles = greenhouse(feeds.greenhouse_job(1, **changes), None, feeds.greenhouse_job(2))
    assert [r.title for r in roles] == ["Software Intern 2"]


def test_a_date_without_a_time_zone_is_read_as_utc():
    stamp = feeds.ago(1).replace(tzinfo=None).isoformat()
    (role,) = greenhouse(feeds.greenhouse_job(first_published=stamp))
    assert role.posted_at == feeds.ago(1)


def test_scripts_never_reach_the_description():
    content = "&lt;script&gt;steal()&lt;/script&gt;&lt;p&gt;Hello&lt;/p&gt;"
    (role,) = greenhouse(feeds.greenhouse_job(content=content))
    assert role.description == "Hello"


def test_a_missing_description_is_none():
    (role,) = greenhouse(feeds.greenhouse_job(content=""))
    assert role.description is None


def test_newest_first_across_boards():
    pages = {
        feeds.GREENHOUSE.format("maple"): feeds.greenhouse(
            feeds.greenhouse_job(1, days=5), feeds.greenhouse_job(2, days=1)
        ),
        feeds.LEVER.format("birch"): feeds.lever(feeds.lever_job(3, days=3)),
        feeds.ASHBY.format("cedar"): feeds.ashby(feeds.ashby_job(4, days=0)),
    }
    pages[feeds.ASHBY.format("cedar")] = feeds.ashby(
        feeds.ashby_job(4, days=0), feeds.ashby_job(5, publishedAt=None)
    )
    titles = [r.title for r in run(pages, GH, LV, AS)]
    assert titles == [f"Software Intern {n}" for n in (4, 2, 3, 1, 5)]


def test_never_more_than_200_even_when_asked():
    jobs = [feeds.greenhouse_job(n, days=n / 100) for n in range(1, 251)]
    roles = greenhouse(*jobs, limit=500)
    assert len(roles) == 200
    assert roles[0].title == "Software Intern 1"
    assert roles[-1].title == "Software Intern 200"
    assert len(greenhouse(*jobs)) == 200
    assert len(greenhouse(*jobs, limit=3)) == 3
    assert greenhouse(*jobs, limit=0) == []


def test_duplicates_are_removed_before_the_limit_and_the_newest_kept():
    same_link = feeds.greenhouse_job(1, days=2)
    posted_twice = feeds.greenhouse_job(9, days=1, title="Software Intern 1")
    other_city = feeds.greenhouse_job(
        5, days=3, title="Software Intern 1", location={"name": "Montreal, QC"}
    )
    roles = greenhouse(same_link, same_link, posted_twice, other_city, limit=2)
    assert [r.url.rsplit("/", 1)[1] for r in roles] == ["9", "5"]


@pytest.mark.parametrize("bad", [None, "<html>", "{}", "[]", '{"jobs": 3}', "x" * 50])
def test_one_failing_company_does_not_stop_the_run(bad, caplog):
    pages = {feeds.LEVER.format("birch"): feeds.lever(feeds.lever_job())}
    if bad is not None:
        pages[feeds.GREENHOUSE.format("maple")] = bad
    with caplog.at_level("INFO"):
        assert len(run(pages, GH, LV)) == 1
    assert "maple" in caplog.text
    assert "1 of 2 job boards could not be read" in caplog.text


def test_an_oversized_feed_is_skipped(monkeypatch):
    monkeypatch.setattr("medici.sources.boards.settings.MAX_FEED_CHARS", 2_000)
    big = feeds.greenhouse(*[feeds.greenhouse_job(n) for n in range(50)])
    pages = {
        feeds.GREENHOUSE.format("maple"): big,
        feeds.LEVER.format("birch"): feeds.lever(feeds.lever_job()),
    }
    assert [r.company for r in run(pages, GH, LV)] == ["Birch Systems"]


def test_a_board_that_has_closed_is_not_a_failure(caplog):
    lever = feeds.LEVER.format("birch")

    def get_text(url):
        if url == lever:
            return feeds.lever(feeds.lever_job())
        raise HTTPError(url, 404, "Not Found", {}, None)

    with caplog.at_level("INFO"):
        assert len(fetch_boards(get_text, [GH, AS, LV], now=feeds.NOW)) == 1
    assert "2 of 3 job boards have closed" in caplog.text
    assert "could not be read" not in caplog.text


def test_every_board_closed_at_once_is_an_error_too():
    """That is a feed whose address changed, not a day without jobs."""

    def get_text(url):
        raise HTTPError(url, 404, "Not Found", {}, None)

    with pytest.raises(BoardsUnavailable):
        fetch_boards(get_text, [GH, LV], now=feeds.NOW)


def test_hosts_are_read_at_the_same_time():
    both = threading.Barrier(2, timeout=10)

    def get_text(url):
        both.wait()
        return "[]" if "lever" in url else '{"jobs": []}'

    assert fetch_boards(get_text, [GH, LV], now=feeds.NOW) == []


def test_stopping_the_run_stops_every_host():
    asked = []

    def get_text(url):
        asked.append(url)
        raise KeyboardInterrupt

    companies = [BoardCompany("greenhouse", f"c{n}") for n in range(50)]
    with pytest.raises(KeyboardInterrupt):
        fetch_boards(get_text, companies, now=feeds.NOW)
    assert len(asked) == 1


def test_every_company_failing_is_an_error_not_an_empty_day():
    with pytest.raises(BoardsUnavailable):
        run({}, GH, LV)


def test_no_companies_is_an_empty_list():
    assert run({}) == []


def test_at_most_one_request_a_second_to_each_host():
    clock = Clock()
    asked = []

    def get_text(url):
        asked.append((url.split("/")[2], clock.now))
        return json.dumps([]) if "lever" in url else json.dumps({"jobs": []})

    companies = [BoardCompany(b, f"c{n}") for n in range(4) for b in ("greenhouse", "lever")]
    fetch_boards(
        get_text,
        companies,
        now=feeds.NOW,
        limiter=RateLimiter(clock=clock, sleep=clock.sleep),
    )
    assert len(asked) == 8
    for host in {h for h, _ in asked}:
        times = [t for h, t in asked if h == host]
        steps = [b - a for a, b in zip(times, times[1:], strict=False)]
        assert steps == [1, 1, 1]  # and no waiting for the other host


def test_the_role_filter_and_the_age_are_plain_settings(monkeypatch):
    baker = feeds.greenhouse_job(title="Senior Baker", days=20)
    assert greenhouse(baker) == []
    monkeypatch.setattr(
        "medici.sources.boards.settings.ROLE_FILTER", lambda title, *, team, job_type: True
    )
    assert len(greenhouse(baker)) == 1
    monkeypatch.setattr("medici.sources.boards.settings.MAX_POSTING_AGE", timedelta(days=14))
    assert greenhouse(baker) == []
    assert greenhouse(feeds.greenhouse_job(first_published=None)) == []
    edge = feeds.ago(14).isoformat()
    assert len(greenhouse(feeds.greenhouse_job(first_published=edge))) == 1
