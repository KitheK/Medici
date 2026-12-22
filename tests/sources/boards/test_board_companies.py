import pytest

from medici.sources.boards import BoardCompany, companies_from_links


@pytest.mark.parametrize(
    ("url", "board", "slug"),
    [
        ("https://boards.greenhouse.io/maple/jobs/1?gh_src=x", "greenhouse", "maple"),
        ("https://job-boards.greenhouse.io/maple/jobs/1", "greenhouse", "maple"),
        ("https://job-boards.eu.greenhouse.io/maple/jobs/1", "greenhouse", "maple"),
        ("https://boards.greenhouse.io/embed/job_app?for=maple&token=1", "greenhouse", "maple"),
        ("https://jobs.lever.co/maple/0-1/apply", "lever", "maple"),
        ("https://jobs.eu.lever.co/maple/0-1", "lever-eu", "maple"),
        ("https://jobs.ashbyhq.com/maple.tech/0-1/application?embed=true", "ashby", "maple.tech"),
        ("https://jobs.ashbyhq.com/Maple%20Labs%20Inc/0-1", "ashby", "Maple Labs Inc"),
    ],
)
def test_finds_the_board_behind_a_link(url, board, slug):
    assert companies_from_links([url]) == [BoardCompany(board, slug)]


@pytest.mark.parametrize(
    "url",
    [
        "https://maple.wd3.myworkdayjobs.com/careers/job/1",
        "https://maple.example.test/jobs?gh_jid=1",
        "https://boards.greenhouse.io/embed/job_app?token=1",
        "https://jobs.lever.co/",
        "https://jobs.lever.co.example.test/maple/1",
        "https://jobs.ashbyhq.com/..%2F..%2Fadmin/1",
        "https://jobs.ashbyhq.com/a%3Fb%23c/1",
        "https://[broken",
        "",
    ],
)
def test_ignores_links_with_no_supported_board(url):
    assert companies_from_links([url]) == []


def test_each_board_appears_once_in_a_stable_order():
    urls = [
        "https://jobs.lever.co/maple/2",
        "https://jobs.lever.co/Maple/1",
        "https://jobs.ashbyhq.com/maple/1",
    ]
    assert companies_from_links(urls) == [
        BoardCompany("lever", "maple"),
        BoardCompany("ashby", "maple"),
    ]


def test_a_mapping_of_links_also_gives_the_company_names():
    links = {"https://jobs.lever.co/mpl/1": "Maple Labs"}
    assert companies_from_links(links) == [BoardCompany("lever", "mpl", "Maple Labs")]
