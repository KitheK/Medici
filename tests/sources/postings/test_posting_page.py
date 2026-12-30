"""The description a posting's page publishes for programs (E10-5). Everything here is invented."""

from __future__ import annotations

import json

import pytest

from medici.sources.postings.page import description_in

LONG = "You will write Python with a small team that ships every week. " * 4


def ld(*blocks: object) -> str:
    scripts = "".join(
        f'<script type="application/ld+json">{json.dumps(b)}</script>' for b in blocks
    )
    return f"<html><head>{scripts}</head><body>Menu Cookies</body></html>"


def job(description: str = LONG, **more: object) -> dict:
    return {"@context": "https://schema.org", "@type": "JobPosting", "title": "Intern"} | {
        "description": description,
        **more,
    }


def test_json_for_programs():
    assert description_in(ld(job())) == LONG.strip()


@pytest.mark.parametrize(
    "block",
    [
        [{"@type": "Organization"}, job()],
        {"@graph": [{"@type": "WebPage"}, job()]},
        {**job(), "@type": ["JobPosting", "Thing"]},
    ],
)
def test_the_job_is_found_wherever_it_stands(block):
    assert description_in(ld(block)) == LONG.strip()


def test_html_in_it_becomes_text_even_when_escaped_twice():
    for text in (f"<p>{LONG}</p><ul><li>SQL</li></ul>", f"&lt;p&gt;{LONG}&lt;/p&gt;&lt;li&gt;SQL"):
        assert description_in(ld(job(text))) == f"{LONG.strip()}\n- SQL"


def test_a_damaged_block_does_not_hide_a_good_one():
    page = '<script type="application/ld+json">{oops</script>' + ld(job())
    assert description_in(page) == LONG.strip()


def test_line_breaks_inside_the_json_are_allowed():
    block = json.dumps(job("X")).replace('"X"', f'"{LONG}\n\nSQL"')
    found = description_in(f'<script type="application/ld+json">{block}</script>')
    assert found.endswith("SQL")


def test_marked_up_html():
    page = f"""
    <div itemscope itemtype="http://schema.org/JobPosting"><h1 itemprop="title">Intern</h1>
    <div itemprop="description"><h2>About</h2><p>Oakmoss makes maps.<br>Really.</div>
    <div>Share this job</div>
    <div itemprop="responsibilities"><div><p>{LONG}</p></div><script>track()</script></div>
    <span itemprop="qualifications">Python &amp; SQL</span></div><p>Cookies</p>"""
    assert description_in(page) == (
        f"About\nOakmoss makes maps.\nReally.\n{LONG.strip()}\nPython & SQL"
    )


def test_a_mark_on_a_tag_that_never_closes_does_not_take_the_rest_of_the_page():
    start = '<div itemtype="https://schema.org/JobPosting">'
    meta = f'{start}<meta itemprop="description" content="Short"><p>{LONG}</p>'
    assert description_in(meta) is None
    marked = f'{meta}<div itemprop="description">{LONG}<br><img src="x"></div><p>Cookies</p>'
    assert description_in(marked) == LONG.strip()


def test_a_marked_up_description_that_is_not_a_job_is_left():
    page = f'<div itemtype="http://schema.org/Product"><p itemprop="description">{LONG}</p></div>'
    assert description_in(page) is None


def test_a_hiring_service_that_puts_its_data_in_the_page():
    data = json.dumps({"Title": "Intern", "Description": f"<p>{LONG}</p>"})
    page = f"<script>var opportunity = new US.Opportunity.CandidateOpportunityDetail({data});"
    assert description_in(page + "</script>") == LONG.strip()


def test_the_public_json_of_a_posting():
    text = json.dumps({"result": {"jobOpening": {"description": f"<p>{LONG}</p>"}}})
    assert description_in(text) == LONG.strip()


@pytest.mark.parametrize(
    "page",
    [
        "",
        "<html><body>Loading</body></html>",
        ld({"@type": "Organization", "description": LONG}),
        ld(job("Apply now")),  # too short to say anything
        ld(job(5)),
        ld(job(), job("A different role. " * 20, title="Manager")),  # a list of jobs: which one?
        "[]",
        "{",
        "[" * 100_000,
    ],
)
def test_no_description(page):
    assert description_in(page) is None


def test_half_a_letter_in_the_json_can_still_be_stored():
    """A page that cuts an emoji in two gives a letter that no file or database takes."""
    found = description_in(ld(job(LONG + "\ud83d")))
    assert found.encode("utf-8") and found.startswith("You will write")


def test_the_same_job_given_twice_is_one_job():
    assert description_in(ld(job(), job())) == LONG.strip()
