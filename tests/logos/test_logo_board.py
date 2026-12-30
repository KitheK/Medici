"""The company's address on its own job board (E15-12). The pages are invented."""

from __future__ import annotations

import pytest

from medici.logos.board import board_page, website_in

LEVER = """<a class="main-header-logo" href="/oakmoss"><img alt="Oakmoss logo"></a>
<div class="main-footer-text"><p><a href="http://www.oakmoss.example">Oakmoss Home Page</a></p>
<a href="https://lever.co/">Jobs powered by Lever</a></div>"""
GREENHOUSE = """<a href="https://www.oakmoss.example/" target="_blank" class="logo"><img></a>
<a class="footer-logo-link" href="https://www.greenhouse.com">Powered by</a>"""
ASHBY = (
    '<script>window.__appData = {"organization":{"publicWebsite":"https://oakmoss.example/?a=b"}}'
)


@pytest.mark.parametrize("page", [LEVER, GREENHOUSE, ASHBY])
def test_the_address_the_employer_put_on_its_board(page):
    assert website_in(page, "Oakmoss") == "oakmoss.example"


def test_a_site_that_others_only_link_to_is_the_own_one_of_its_company():
    page = GREENHOUSE.replace("www.oakmoss.example", "about.gitlab.com")
    assert website_in(page, "GitLab") == "gitlab.com"
    assert website_in(page, "Oakmoss") is None


@pytest.mark.parametrize(
    "page",
    [
        "",
        '{"publicWebsite":null}',
        GREENHOUSE.replace("www.oakmoss.example", "www.linkedin.com/company/oakmoss"),
        GREENHOUSE.replace("www.oakmoss.example", "boards.greenhouse.io/oakmoss"),
        GREENHOUSE.replace("www.oakmoss.example", "www.facebook.com/oakmoss"),
        GREENHOUSE.replace("www.oakmoss.example", "127.0.0.1"),
        '<a href="https://oakmoss.example/">Our news</a>',
    ],
)
def test_a_board_that_names_no_site_of_the_company(page):
    assert website_in(page, "Oakmoss") is None


@pytest.mark.parametrize(
    ("link", "page"),
    [
        ("https://jobs.lever.co/oakmoss/1-2?x=y", "https://jobs.lever.co/oakmoss"),
        ("https://jobs.eu.lever.co/oakmoss/1", "https://jobs.eu.lever.co/oakmoss"),
        ("https://jobs.ashbyhq.com/Oakmoss%20Labs/1/", "https://jobs.ashbyhq.com/Oakmoss%20Labs"),
        ("https://boards.greenhouse.io/oakmoss/jobs/1", "https://job-boards.greenhouse.io/oakmoss"),
        (
            "https://job-boards.greenhouse.io/oakmoss/jobs/1",
            "https://job-boards.greenhouse.io/oakmoss",
        ),
        (
            "https://boards.eu.greenhouse.io/oakmoss/jobs/1",
            "https://job-boards.eu.greenhouse.io/oakmoss",
        ),
        (
            "https://boards.greenhouse.io/embed/job_app?for=oakmoss",
            "https://job-boards.greenhouse.io/oakmoss",
        ),
        ("https://boards.greenhouse.io/embed/job_app?for=a/../b", None),
        ("https://boards.greenhouse.io/embed/job_app", None),
        ("https://jobs.lever.co/", None),
        ("https://jobs.lever.co/../x", None),
        ("http://jobs.lever.co/oakmoss/1", None),
        ("https://oakmoss.wd3.myworkdayjobs.com/x/1", None),
        ("", None),
        (None, None),
    ],
)
def test_the_board_behind_a_posting(link, page):
    assert board_page(link) == page
