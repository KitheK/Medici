"""Finding people from cited search results, on an invented company."""

from __future__ import annotations

from dataclasses import replace

import pytest
from larkspur import CORIN, JUNIPER, MARA, OREN, PEOPLE_TEXT, POSTING, FakeSearchClient, answer

from medici.discovery import find_people, suggestable

URL = "https://profiles.example.test/in/someone"


def find(text, *sources, posting=POSTING):
    return find_people(posting, FakeSearchClient(answer(text, *sources)))


def person(cited, *, title="Profiles", role="Recruiter", status="CURRENT", name="Mara Quill", **kw):
    return find(f"PERSON | {name} | {role} | {status}", (URL, title, cited), **kw)


def test_the_whole_case():
    found = find(PEOPLE_TEXT, MARA, OREN, JUNIPER, CORIN)
    assert [(p.contact.name, p.may_have_left) for p in found] == [
        ("Mara Quill", False),
        ("Oren Tansley", False),
        ("Juniper Ashdown", False),
        ("Corin Vale", True),
    ]
    assert found[0].contact.role_text == "Talent Acquisition Specialist"
    for p, source in zip(found, (MARA, OREN, JUNIPER, CORIN), strict=True):
        assert (p.contact.source_url, p.contact.excerpt) == (source[0], source[2])
    assert [c.name for c in suggestable(found)] == ["Mara Quill", "Oren Tansley", "Juniper Ashdown"]


def test_people_without_a_citation_are_dropped():
    assert [p.contact.name for p in find(PEOPLE_TEXT, OREN)] == ["Oren Tansley"]
    assert find(PEOPLE_TEXT) == []


def test_the_quote_or_the_title_of_their_own_page_must_name_the_person():
    assert person("Recruiter at Larkspur Imaging.", title="Larkspur Imaging") == []
    assert person("Recruiter at Larkspur Imaging.", title="News about Mara Quill") == []


@pytest.mark.parametrize(
    "cited",
    [
        "Tamara Quill, Recruiter at Larkspur Imaging",
        "Mara Quillfeather, Recruiter at Larkspur Imaging",
        "Mara Quill-Stone, Recruiter at Larkspur Imaging",
        "Mara Q., Recruiter at Larkspur Imaging",
    ],
)
def test_nearly_the_same_name_is_not_a_match(cited):
    assert person(cited) == []


def test_company_may_be_named_by_the_title_or_own_the_page():
    assert len(person("Mara Quill. Recruiter.", title="Mara Quill - Larkspur Imaging")) == 1
    source = ("https://www.larkspur.example.test/team", "Team", "Mara Quill, Recruiter")
    assert len(find("PERSON | Mara Quill | Recruiter | CURRENT", source)) == 1


@pytest.mark.parametrize(
    "other",
    [
        "Larkspur Dental",
        "Larkspur Imaging Systems",
        "New Larkspur Imaging",
        "Larkspur Imaging-Dental",
        "Larkspur",
    ],
)
def test_similar_company_names_are_not_this_company(other):
    assert person(f"Mara Quill, Recruiter at {other}.") == []


@pytest.mark.parametrize(
    "host", ["larkspur.example.test.evil.example.test", "notlarkspur.example.test"]
)
def test_similar_hosts_are_not_the_company_site(host):
    source = (f"https://{host}/team", "Team", "Mara Quill, Recruiter")
    assert find("PERSON | Mara Quill | Recruiter | CURRENT", source) == []


@pytest.mark.parametrize(
    "written",
    [
        "Mara Quill, Recruiter at Larkspur Imaging Inc.",
        "Recruiter Larkspur Imaging - Mara Quill",
        "Mara Quill | Recruiter | LARKSPUR IMAGING",
        "Mara Quill is Larkspur Imaging's Recruiter",
    ],
)
def test_ordinary_ways_to_write_the_company(written):
    assert len(person(written)) == 1


def test_one_word_company_does_not_match_an_ordinary_word_or_a_longer_name():
    posting = replace(POSTING, company="Clarity Inc.", domain=None)
    assert person("Mara Quill, Recruiter, brings clarity to hiring", posting=posting) == []
    assert person("Mara Quill, Recruiter at Clarity Partners", posting=posting) == []
    assert len(person("Mara Quill, Recruiter at Clarity", posting=posting)) == 1


def test_role_comes_from_the_source_and_not_from_the_model():
    cited = "Mara Quill, talent partner at Larkspur Imaging"
    assert person(cited, role="Head of Recruiting") == []
    assert person(cited, role="Talent Partner")[0].contact.role_text == "talent partner"


def test_role_may_come_from_the_title_of_the_same_source():
    found = person("Mara Quill works at Larkspur Imaging", title="Mara Quill - Recruiter")
    assert found[0].contact.role_text == "Recruiter"


@pytest.mark.parametrize("name", ["Mara", "Larkspur Imaging", "Talent Team", "M Quill", ""])
def test_things_that_are_not_full_names_are_dropped(name):
    assert person(f"{name}, Recruiter at Larkspur Imaging", name=name) == []


def test_the_same_person_is_returned_once():
    text = "PERSON | Mara Quill | Talent Acquisition Specialist | CURRENT\n" * 3
    assert len(find(text, MARA, MARA)) == 1


def test_bullets_and_bold_are_accepted():
    found = find("- **PERSON | Mara Quill | Talent Acquisition Specialist | CURRENT**", MARA)
    assert len(found) == 1


@pytest.mark.parametrize(
    ("cited", "signal"),
    [
        ("Mara Quill, Recruiter at Larkspur Imaging", "none"),
        ("Mara Quill, Recruiter at Larkspur Imaging. Previously at Kestrel Labs.", "none"),
        ("Mara Quill, Recruiter at Larkspur Imaging, studied at University of Fernhill", "none"),
        ("Mara Quill, former Recruiter at Larkspur Imaging", "clear"),
        ("Mara Quill, ex-Larkspur Imaging Recruiter", "clear"),
        ("Recruiter Mara Quill has left Larkspur Imaging", "clear"),
        ("Farewell to Mara Quill, Recruiter at Larkspur Imaging", "clear"),
        ("Mara Quill, Recruiter, now at Kestrel Labs. Larkspur Imaging alumni", "clear"),
        ("Mara Quill, Recruiter at Kestrel Labs. Larkspur Imaging", "unclear"),
        ("Mara Quill, Recruiter, Larkspur Imaging, 2019 - 2022", "unclear"),
        ("Mara Quill, Recruiter, Larkspur Imaging, 2019 - Present", "none"),
        ("Mara Quill, Recruiter, Larkspur Imaging (former)", "unclear"),
    ],
)
def test_signs_of_having_left(cited, signal):
    found = person(cited)
    assert [p.left_signal for p in found] == [signal]
    assert found[0].may_have_left is (signal != "none")


@pytest.mark.parametrize("status", ["LEFT", "UNSURE"])
def test_the_model_alone_can_only_make_it_unclear(status):
    found = person("Mara Quill, Recruiter at Larkspur Imaging", status=status)
    assert found[0].left_signal == "unclear"
    assert suggestable(found) == []


def test_the_model_cannot_clear_a_sign_in_the_source():
    found = person("Mara Quill, former Recruiter at Larkspur Imaging", status="CURRENT")
    assert found[0].may_have_left


def test_a_farewell_in_another_source_counts():
    farewell = (URL, "Post", "Mara Quill: today is my last day at Larkspur Imaging")
    assert find(PEOPLE_TEXT, MARA, farewell)[0].left_signal == "clear"


def test_excerpts_with_an_email_address_are_not_used():
    assert person("Mara Quill, Recruiter at Larkspur Imaging, mq@larkspur.example.test") == []


@pytest.mark.parametrize(
    ("title", "signal"),
    [
        ("Mara Quill - Kestrel Labs | Profiles", "unclear"),
        ("Mara Quill - Recruiter - Kestrel Labs | Profiles", "unclear"),
        ("Mara Quill - Recruiter | Profiles", "none"),
        ("Mara Quill - Larkspur Imaging | Profiles", "none"),
    ],
)
def test_a_profile_title_with_another_employer_is_a_hint(title, signal):
    found = person("Mara Quill. Recruiter. Experience: Larkspur Imaging", title=title)
    assert [p.left_signal for p in found] == [signal]


@pytest.mark.parametrize(
    ("url", "count"),
    [
        ("https://blog.example.test/@mara/hello", 1),
        ("https://directory.example.test/mq@larkspur.example.test", 0),
        ("https://larkspur.example.test@evil.example.test/", 0),
        ("javascript:alert(1)", 0),
        ("https://[bad", 0),
    ],
)
def test_source_urls_must_be_plain_web_links(url, count):
    source = (url, "Post", "Mara Quill, Recruiter at Larkspur Imaging")
    assert len(find("PERSON | Mara Quill | Recruiter | CURRENT", source)) == count


def test_prompt_uses_company_and_role_words_only():
    client = FakeSearchClient(answer(""))
    team = "Cloud team, Python and Django, led by Petra Holloway"
    find_people(replace(POSTING, team_text=team, named_contact="Petra Holloway"), client)
    prompt, limit = client.calls[0]
    assert "Larkspur Imaging" in prompt and "Django" in prompt
    assert "Petra" not in prompt
    assert limit == 3
    assert len(client.calls) == 1


def test_no_company_means_no_search():
    client = FakeSearchClient(answer(PEOPLE_TEXT, MARA))
    assert find_people(replace(POSTING, company=None), client) == []
    assert client.calls == []
