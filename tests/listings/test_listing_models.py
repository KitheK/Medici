"""Listing keys spot the same posting behind different links."""

from __future__ import annotations

import pytest

from medici.listings.models import ListingPerson, listing_key

POSTING = "https://jobs.example.test/acme/123"


@pytest.mark.parametrize(
    "url",
    [
        "http://jobs.example.test/acme/123",
        "https://www.jobs.example.test/acme/123/",
        "HTTPS://Jobs.Example.Test:443/acme/123",
        POSTING + "?utm_source=Simplify&ref=Simplify",
        POSTING + "?gh_src=abc123&lever-source=board",
        POSTING + "#apply",
        POSTING + "/apply",
        POSTING + "/application?utm_medium=x",
        "  " + POSTING + "\n",
    ],
)
def test_the_same_posting_has_one_key(url):
    assert listing_key(url) == listing_key(POSTING)


@pytest.mark.parametrize(
    "url",
    [
        "https://jobs.example.test/acme/124",
        "https://jobs.example.test/ACME/123",
        POSTING + "?gh_jid=9",
        POSTING + "?ref=55120",
        POSTING + "#/job/9",
    ],
)
def test_different_postings_have_different_keys(url):
    assert listing_key(url) != listing_key(POSTING)


def test_query_order_does_not_matter():
    assert listing_key(POSTING + "?a=1&b=2") == listing_key(POSTING + "?b=2&a=1")


def test_both_greenhouse_hosts_are_the_same_board():
    old = listing_key("https://boards.greenhouse.io/acme/jobs/1")
    assert listing_key("https://job-boards.greenhouse.io/acme/jobs/1") == old


def test_workday_language_does_not_matter():
    plain = listing_key("https://acme.wd3.myworkdayjobs.com/Careers/job/Toronto/Intern_R1")
    english = "https://acme.wd3.myworkdayjobs.com/en-US/Careers/job/Toronto/Intern_R1"
    assert listing_key(english) == plain


def test_an_unreadable_link_still_has_a_key():
    assert listing_key("https://[broken/1") != listing_key("https://[broken/2")


@pytest.mark.privacy
def test_person_repr_shows_no_details():
    person = ListingPerson(
        id=1,
        name="Pat Opt",
        role_text="Recruiter",
        label="recruiter",
        confidence="low",
        source_url="https://example.test/pat",
        excerpt="Pat Opt, Recruiter",
        company_confirmed=True,
        email="pat@example.test",
        email_alternate="popt@example.test",
        email_sources=(),
        no_guess_reason=None,
    )
    shown = repr(person).lower()
    assert "pat" not in shown and "opt@" not in shown
