"""Results that are about the right person at the right company, written in ordinary ways."""

from __future__ import annotations

import logging
from dataclasses import replace

import pytest
from larkspur import CORIN, MARA, POSTING, FakeSearchClient, answer

from medici.discovery import find_people, suggestable
from medici.discovery.evidence import Company

URL = "https://directory.example.test/mara-quill"
LINE = "PERSON | Mara Quill | Recruiter | CURRENT"


def find(cited, *, title="Profiles", company="Larkspur Imaging", domain=None, line=LINE):
    posting = replace(POSTING, company=company, domain=domain)
    return find_people(posting, FakeSearchClient(answer(line, (URL, title, cited))))


# The company's name


@pytest.mark.parametrize(
    ("company", "written"),
    [
        ("Royal Fernhill of Kestrel (RFK)", "Royal Fernhill of Kestrel"),
        ("Royal Fernhill of Kestrel (RFK)", "RFK"),
        ("RFK (Royal Fernhill of Kestrel)", "RFK"),
        ("RFK (Royal Fernhill of Kestrel)", "Royal Fernhill of Kestrel"),
        ("Tallow (formerly Suttle)", "Tallow"),
        ("Tallow (formerly Suttle)", "Suttle"),
        ("Tallow (formerly Suttle)", "Tallow (formerly Suttle)"),
        ("Tallow (formerly Suttle) Inc", "Suttle"),
        ("Royal Fernhill of Kestrel (RFK) Ltd.", "RFK"),
        ("Fkbank", "FK Bank"),
        ("Larkspur Imaging", "LarkspurImaging"),
        ("Larkspur Imaging LP", "Larkspur Imaging"),
        ("Larkspur Imaging", "Larkspur Imaging Canada"),
        ("FKO Canada", "FKO"),
        ("Larkspur Imaging (Toronto)", "Larkspur Imaging"),
    ],
)
def test_other_ways_to_write_the_same_company(company, written):
    found = find(f"Mara Quill, Recruiter @ {written} (May 2026 - Present)", company=company)
    assert [p.left_signal for p in found] == ["none"]


@pytest.mark.parametrize(
    ("company", "written"),
    [
        ("Larkspur Imaging (Toronto)", "Toronto"),
        ("Larkspur Imaging (Kestrel)", "Kestrel"),
        ("Royal Fernhill of Kestrel (RFK)", "RFK Partners"),
        ("Royal Fernhill of Kestrel", "RFK"),
        ("Tallow (formerly Suttle)", "Suttle Dental"),
        ("Fkbank", "Fk bank"),
        ("Fkbank", "FK Bank Partners"),
        ("Larkspur International LP", "Larkspur"),
        ("Air Canada", "Air"),
        ("Health Canada", "Health"),
        ("Larkspur Imaging", "Larkspur Imaging Canada Dental"),
        ("Larkspur Imaging", "Larkspur Imaging Talent Partners"),
        ("Larkspur Imaging", "Larkspur Imaging People"),
        ("Larkspur Imaging", "Larkspur Imaging Talent Acquisition Partners"),
        ("Larkspur Imaging", "Larkspur Imaging Talent Acquisition & Staffing Partners"),
        ("Larkspur Imaging", "Larkspur Imaging Human Resources Consulting"),
        ("Larkspur Imaging", "Larkspur Imaging Technical Recruiters Inc"),
    ],
)
def test_a_different_company_is_still_not_this_one(company, written):
    assert find(f"Mara Quill, Recruiter at {written}.", company=company) == []


def test_a_short_name_counts_when_it_is_the_companys_own_domain():
    cited = "Mara Quill, Recruiter at Larkspur"
    long_name = "Larkspur International LP"
    assert len(find(cited, company=long_name, domain="larkspur.example.test")) == 1
    assert find(cited, company=long_name, domain="larkspurintl.example.test") == []
    assert find(cited, company="Larkspur Imaging", domain="larkspur-imaging.example.test") == []


@pytest.mark.parametrize("word", ["International", "Group", "Holdings", "Global", "Canada"])
def test_a_word_is_left_out_only_when_the_domain_agrees(word):
    cited = "Mara Quill, Recruiter at Larkspur"
    company = f"Larkspur {word}"
    assert len(find(cited, company=company, domain="larkspur.example.test")) == 1
    assert find(cited, company=company) == []
    assert find(cited, company=company, domain="larkspurdental.example.test") == []
    dental = "Mara Quill, Recruiter at Larkspur Dental"
    assert find(dental, company=company, domain="larkspur.example.test") == []


@pytest.mark.parametrize(
    "title",
    [
        "Mara Quill | Larkspur Imaging Talent Acquisition",
        "Mara Quill | Larkspur Imaging Senior Recruiter",
        "Mara Quill | Larkspur Imaging Human Resources",
        "Mara Quill | Larkspur Imaging Technical Recruiter Contact Information",
        "Mara Quill | Larkspur Imaging Talent Acquisition Partner",
        "Mara Quill | Larkspur Imaging Senior Recruiter Mara Quill",
        "Mara Quill | Larkspur Imaging Human Resources Manager",
        "Mara Quill | Larkspur Imaging Human Resources Business Partner",
        "Mara Quill | Larkspur Imaging Talent Acquisition Contact Information",
    ],
)
def test_a_job_may_follow_the_company_name(title):
    assert len(find("Mara Quill. Recruiter.", title=title)) == 1


def test_a_former_name_does_not_look_like_a_former_job():
    cited = "Mara Quill, Recruiter at Tallow (formerly Suttle)"
    assert find(cited, company="Tallow (formerly Suttle)")[0].left_signal == "none"
    left = "Mara Quill, formerly Recruiter at Suttle"
    assert find(left, company="Tallow (formerly Suttle)")[0].left_signal == "clear"


def test_very_odd_company_names_are_safe():
    for name in ("(", "()", "((RFK)", "(formerly )", "A (B) (C)", "*+?", "LP", "Inc (Ltd)"):
        assert not Company(name, None).is_named_in("Mara Quill, Recruiter at Larkspur Imaging")


# The person's name


@pytest.mark.parametrize(
    "title",
    [
        "Mara Quill - Larkspur Imaging | Profiles",
        "Mara Quill Email & Phone Number | Larkspur Imaging Recruiter Contact Information",
        "Mara Quill's profile",
        "Mara Quill - Recruiter | Directory",
        "Mara Quill | Directory",
        "Mara Quill",
    ],
)
def test_a_page_about_one_person_may_name_them_in_its_title(title):
    cited = "Recruiter @ Larkspur Imaging (May 2026 - Present)"
    (person,) = find(cited, title=title)
    assert person.left_signal == "none"
    # Both parts are the source's own words, so what is shown still names the person.
    assert person.contact.excerpt == f"{title}\n{cited}"


@pytest.mark.privacy
@pytest.mark.parametrize(
    ("title", "cited"),
    [
        ("Our team: Mara Quill and others", "Recruiter at Larkspur Imaging"),
        ("Mara Quill and Oren Tansley join", "Recruiter at Larkspur Imaging"),
        ("Mara Quill, Oren Tansley - Larkspur Imaging", "Recruiter at Larkspur Imaging"),
        ("Mara Quill & Oren Tansley - Larkspur Imaging", "Recruiter at Larkspur Imaging"),
        ("Mara Quillfeather - Larkspur Imaging", "Recruiter at Larkspur Imaging"),
        ("Mara Quill-Stone - Larkspur Imaging", "Recruiter at Larkspur Imaging"),
        ("Mara Quill mq@larkspur.example.test", "Recruiter at Larkspur Imaging"),
        ("Mara Quill - Larkspur Imaging", "Recruiter at Larkspur Imaging, x@larkspur.example.test"),
    ],
)
def test_a_title_that_may_mean_someone_else_is_not_enough(title, cited):
    assert find(cited, title=title) == []


@pytest.mark.privacy
def test_a_quote_about_another_person_is_not_given_to_the_page_owner():
    lines = f"{LINE}\nPERSON | Oren Tansley | Recruiter | CURRENT"
    cited = "People also viewed: Oren Tansley, Recruiter at Larkspur Imaging"
    found = find(cited, title="Mara Quill - Profiles", line=lines)
    assert [p.contact.name for p in found] == ["Oren Tansley"]


@pytest.mark.privacy
@pytest.mark.parametrize(
    "title",
    [
        "Mara Quill (Kestrel Labs)",
        "Mara Quill | Kestrel Labs",
        "Mara Quill | Kestrel Labs | Profiles",
        "Mara Quill - Kestrel Labs",
        "Mara Quill – Kestrel Labs | Profiles",
        "Mara Quill Email & Phone Number | Kestrel Labs Recruiter Contact Information",
    ],
)
def test_a_title_with_another_employer_is_never_suggested(title):
    assert suggestable(find("Recruiter. Larkspur Imaging", title=title)) == []


@pytest.mark.privacy
@pytest.mark.parametrize(
    "cited", ["Recruiter. Larkspur Imaging", "Mara Quill, Recruiter at Larkspur Imaging"]
)
@pytest.mark.parametrize(
    "title",
    [
        "Mara Quill - Kestrel Labs | Larkspur Imaging",
        "Mara Quill - Larkspur Imaging | Kestrel Labs",
        "Mara Quill - Larkspur Imaging - Kestrel Labs | Directory",
        "Mara Quill (Kestrel Labs) - Larkspur Imaging",
        "Mara Quill - Kestrel Labs, Larkspur Imaging",
    ],
)
def test_a_title_with_this_company_and_another_is_in_doubt(title, cited):
    (person,) = find(cited, title=title)
    assert person.left_signal == "unclear"
    assert suggestable([person]) == []


@pytest.mark.parametrize(
    "title",
    [
        "Mara Quill - Senior Recruiter - Larkspur Imaging | Directory",
        "Mara Quill - Talent Partner at Larkspur Imaging | Directory Canada",
        "Mara Quill (She/Her) - Larkspur Imaging | Directory",
        "Mara Quill - Larkspur Imaging | Western University",
        "Mara Quill - Larkspur Imaging",
    ],
)
def test_other_words_in_a_title_are_not_taken_for_an_employer(title):
    (person,) = find("Recruiter. Larkspur Imaging", title=title)
    assert person.left_signal == "none"


@pytest.mark.privacy
@pytest.mark.parametrize("words", ["People also viewed", "Colleagues", "Similar profiles"])
def test_a_list_of_other_people_on_their_page_is_not_about_them(words):
    title = "Mara Quill - Larkspur Imaging"
    assert find(f"{words}: O. T., Recruiter at Larkspur Imaging", title=title) == []


@pytest.mark.privacy
@pytest.mark.parametrize(
    "cited",
    [
        "Shay Alder — Recruiter @ Larkspur Imaging",
        "Shay Alder, Recruiter at Larkspur Imaging",
        "Works with Shay Alder (Recruiter) at Larkspur Imaging",
        "Shay Alder is a Recruiter at Larkspur Imaging",
        "Recruiter Shay Alder of Larkspur Imaging",
        "Recruiter: Shay Alder, Larkspur Imaging",
        "Our recruiter is Shay Alder at Larkspur Imaging",
        "A recruiter named Shay Alder works at Larkspur Imaging",
    ],
)
def test_a_colleague_the_model_did_not_mention_is_noticed(cited):
    assert find(cited, title="Mara Quill - Larkspur Imaging") == []


@pytest.mark.privacy
@pytest.mark.parametrize(
    "cited",
    [
        "Shay Alder works at Larkspur Imaging",
        "Shay Alder at Larkspur Imaging",
        "Shay Alder, Larkspur Imaging",
        "Shay Alder - Larkspur Imaging",
        "Shay Alder posted about life at Larkspur Imaging",
        "Larkspur Imaging: Shay Alder",
        "Larkspur Imaging's Shay Alder",
        "Shay Alder joined Larkspur Imaging. Recruiter.",
        "Shay Alder at Larkspur Imaging. Recruiter.",
    ],
)
def test_a_colleague_named_away_from_the_role_is_noticed(cited):
    assert find(cited, title="Mara Quill - Recruiter | Directory") == []


@pytest.mark.parametrize(
    "cited",
    [
        "Experience: Larkspur Imaging · Education: Western University · Location: Toronto",
        "Works at Larkspur Imaging. Greater Toronto Area",
        "Recruiter, Capital Markets at Larkspur Imaging",
        "Talent Acquisition at Larkspur Imaging",
    ],
)
def test_a_quote_that_names_nobody_still_counts(cited):
    assert len(find(cited, title="Mara Quill - Recruiter | Directory")) == 1


@pytest.mark.parametrize(
    "cited",
    [
        "Larkspur Imaging - Recruiter",
        "Vancouver, BC. Recruiter at Larkspur Imaging",
        "Human Resources, Recruiter at Larkspur Imaging",
        "Recruiter, Early Talent, Wealth Management at Larkspur Imaging",
        "Recruiter Larkspur Imaging",
    ],
)
def test_other_capitalised_words_are_not_taken_for_a_colleague(cited):
    assert len(find(cited, title="Mara Quill - Larkspur Imaging")) == 1


def test_a_quote_that_names_the_person_is_preferred_and_unchanged():
    title = "Mara Quill - Larkspur Imaging"
    bare = (URL, title, "Recruiter at Larkspur Imaging")
    named = (URL, title, "Mara Quill, Recruiter at Larkspur Imaging")
    (person,) = find_people(POSTING, FakeSearchClient(answer(LINE, bare, named)))
    assert person.contact.excerpt == named[2]


def test_a_sign_of_leaving_on_their_own_page_counts():
    title = "Mara Quill - Profiles"
    here = (URL, title, "Mara Quill, Recruiter at Larkspur Imaging")
    gone = (URL, title, "Former Recruiter at Larkspur Imaging")
    (person,) = find_people(POSTING, FakeSearchClient(answer(LINE, here, gone)))
    assert person.may_have_left and suggestable([person]) == []


# Counting


@pytest.mark.privacy
def test_the_log_counts_why_people_are_dropped_and_names_nobody(caplog):
    text = "\n".join(
        f"PERSON | {name} | {role} | {status}"
        for name, role, status in [
            ("Mara Quill", "Talent Acquisition Specialist", "CURRENT"),
            ("Corin Vale", "Software Engineer", "LEFT"),
            ("Mara", "Recruiter", "CURRENT"),
            ("Juniper Ashdown", "Developer", "CURRENT"),
            ("Oren Tansley", "Recruiter", "CURRENT"),
            ("Petra Holloway", "Chief Recruiter", "CURRENT"),
            ("Eve Mallory", "Recruiter", "UNSURE"),
        ]
    )
    sources = [
        MARA,
        CORIN,
        (URL, "x", "Oren Tansley, Recruiter at Kestrel Labs"),
        (URL, "x", "Petra Holloway, Recruiter at Larkspur Imaging"),
        (URL, "x", "Eve Mallory, Recruiter at Larkspur Imaging"),
    ]
    with caplog.at_level(logging.INFO, logger="medici.discovery.people"):
        find_people(POSTING, FakeSearchClient(answer(text, *sources)))
    (record,) = [r for r in caplog.records if r.name == "medici.discovery.people"]
    assert record.getMessage() == (
        "people search citations=5 proposed=7 suggestable=2 may_have_left=1 model_unsure=1"
        " not_a_full_name=1 not_named=1 address_in_quote=0 other_company=1 role_not_found=1"
        " unreadable_answer=0"
    )
