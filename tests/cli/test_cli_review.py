"""The pipeline joins stages it is handed; each one can be swapped."""

from dataclasses import dataclass, replace
from urllib.error import HTTPError, URLError

import pytest

from medici.cli.review import ReviewError, Stages, run_review
from medici.contacts import Contact
from medici.fetch import Fetcher, Page, Skipped
from medici.model import FakeModelClient, ModelError, TransportError

NAMES = ["Marisol Quenby", "Tobias Wrenfield", "Ines Calderbrook", "Dov Harkness", "Pilar Oakhaven"]
DOMAIN = "brightloom.example.test"
TEXT = f"Engineer at Brightloom Robotics, {DOMAIN}"


@dataclass(frozen=True)
class Scored:  # same fields as medici.scoring's ScoredContact in docs/workstreams.md
    contact: Contact
    label: str
    confidence: str


class StubFetcher:
    def __init__(self, result=None):
        self.result = result
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result or Page(" ".join(NAMES), url, 0.0)


class BrokenModel:
    def __init__(self, error):
        self.error = error

    def complete_json(self, prompt, schema):
        raise self.error


def posting_reply(domain=DOMAIN):
    return {
        "company": "Brightloom Robotics",
        "domain": domain,
        "title": "Engineer",
        "team_text": "",
        "named_contact": "",
    }


def people_reply(names=NAMES):
    return {"contacts": [{"name": n, "role_text": "Engineer", "excerpt": n} for n in names]}


def stages(*, names=NAMES, domain=DOMAIN, fetcher=None, **kwargs):
    client = FakeModelClient([posting_reply(domain), people_reply(names)])
    return Stages(client=client, fetcher=fetcher or StubFetcher(), **kwargs)


def shown(review):
    return [p.contact.name for p in review.people]


def test_default_stages_show_sourced_people_and_at_most_three():
    review = run_review(TEXT, stages())
    assert shown(review) == NAMES[:3]
    assert all(p.contact.source_url.startswith(f"https://{DOMAIN}/") for p in review.people)
    assert all(p.label is None for p in review.people)
    assert not review.ranked and not review.optouts_checked


def test_a_person_missing_from_the_page_is_not_shown():
    review = run_review(TEXT, stages(names=["Rowan Blockwell", "Dov Harkness"]))
    assert shown(review) == ["Dov Harkness"]


def test_posting_without_domain_fetches_nothing():
    fetcher = StubFetcher()
    with pytest.raises(ReviewError, match="no company web domain"):
        run_review(TEXT, stages(domain="", fetcher=fetcher))
    assert fetcher.urls == []


def test_robots_block_is_explained():
    blocked = StubFetcher(Skipped("robots", "https://x.example.test/"))
    with pytest.raises(ReviewError, match="robots.txt"):
        run_review(TEXT, stages(fetcher=blocked))


def test_robots_block_is_explained_for_any_crawler_that_returns_no_pages():
    def crawl(start_url, fetcher, *, budget=10):
        return [p for p in [fetcher.get(start_url)] if isinstance(p, Page)]

    blocked = StubFetcher(Skipped("robots", "https://x.example.test/"))
    with pytest.raises(ReviewError, match="robots.txt"):
        run_review(TEXT, stages(fetcher=blocked, crawl=crawl))


def test_empty_crawl_without_a_robots_block_does_not_blame_robots():
    with pytest.raises(ReviewError) as err:
        run_review(TEXT, stages(crawl=lambda url, fetcher: []))
    assert "robots" not in str(err.value)


def test_no_contacts_is_explained():
    with pytest.raises(ReviewError, match="No contacts found"):
        run_review(TEXT, stages(names=[]))


def test_host_off_the_allowlist_is_refused_before_any_request():
    def no_network(*args, **kwargs):
        raise AssertionError("a request was made")

    text = "Engineer, company.invalid"
    with pytest.raises(ReviewError, match="not on the allowlist"):
        run_review(text, stages(domain="company.invalid", fetcher=Fetcher(urlopen_fn=no_network)))


@pytest.mark.parametrize(
    "error",
    [
        HTTPError("https://x.example.test/Marisol", 404, "Marisol Quenby", {}, None),
        URLError("Marisol Quenby"),
        TimeoutError("Marisol Quenby"),
    ],
)
def test_page_failures_are_clear_and_carry_no_details(error):
    with pytest.raises(ReviewError, match="could not be read") as err:
        run_review(TEXT, stages(fetcher=StubFetcher(error)))
    assert "Marisol" not in str(err.value)


@pytest.mark.parametrize("error", [ModelError("Marisol Quenby"), TransportError("Marisol Quenby")])
def test_model_failures_are_clear_and_carry_no_details(error):
    broken = replace(stages(), client=BrokenModel(error))
    with pytest.raises(ReviewError, match="model") as err:
        run_review(TEXT, broken)
    assert "Marisol" not in str(err.value)


def test_scoring_stage_gets_everyone_and_the_optout_check():
    seen = {}

    def choose_people(posting, contacts, *, is_suppressed):
        seen["count"] = len(contacts)
        kept = [c for c in contacts if not is_suppressed(c)]
        return [Scored(kept[1], "recruiter", "high"), Scored(kept[0], "team", "low")]

    review = run_review(
        TEXT,
        stages(choose_people=choose_people, is_suppressed=lambda c: c.name == "Marisol Quenby"),
    )
    assert seen["count"] == len(NAMES)
    assert shown(review) == ["Ines Calderbrook", "Tobias Wrenfield"]
    assert [(p.label, p.confidence) for p in review.people] == [
        ("recruiter", "high"),
        ("team", "low"),
    ]
    assert review.ranked and review.optouts_checked


def test_opted_out_person_is_hidden_even_without_scoring():
    review = run_review(TEXT, stages(is_suppressed=lambda c: c.name == "Marisol Quenby"))
    assert shown(review) == NAMES[1:4]


def test_opted_out_person_is_hidden_even_if_scoring_lets_them_through():
    def careless(posting, contacts, *, is_suppressed):
        return [Scored(c, "team", "low") for c in contacts[:2]]

    review = run_review(
        TEXT, stages(choose_people=careless, is_suppressed=lambda c: c.name == "Marisol Quenby")
    )
    assert shown(review) == ["Tobias Wrenfield"]


def test_cap_holds_even_if_scoring_returns_too_many():
    def greedy(posting, contacts, *, is_suppressed):
        return [Scored(c, "recruiter", "low") for c in contacts[:2]] + [
            Scored(c, "team", "low") for c in contacts[2:]
        ] * 2

    review = run_review(TEXT, stages(choose_people=greedy))
    assert [p.label for p in review.people] == ["recruiter", "team", "team"]


def test_email_stage_runs_only_for_people_shown():
    calls = []

    def guess_email(name, domain, pages):
        calls.append((name, domain, len(pages)))
        return f"guess for {name}"

    review = run_review(TEXT, stages(guess_email=guess_email))
    assert calls == [(n, DOMAIN, 1) for n in NAMES[:3]]
    assert review.people[0].email == "guess for Marisol Quenby"


def test_resume_stage_result_reaches_the_review():
    review = run_review(TEXT, stages(make_resume=lambda posting: f"{posting.title}.pdf"))
    assert review.resume_path == "Engineer.pdf"


def test_every_crawled_page_is_read():
    client = FakeModelClient([posting_reply(), people_reply(NAMES[:1]), people_reply(NAMES[1:2])])
    pages = [Page(NAMES[i], f"https://a.example.test/{i}", 0.0) for i in range(2)]
    review = run_review(
        TEXT, Stages(client=client, fetcher=StubFetcher(), crawl=lambda url, fetcher: pages)
    )
    assert [p.contact.source_url for p in review.people] == [p.url for p in pages]
