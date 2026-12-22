"""check_draft: which model answers are refused."""

from __future__ import annotations

import dataclasses

import pytest
from draft_samples import (
    ASK,
    FACT,
    FACTS,
    GOOD,
    LINK,
    OPENING,
    POSTING,
    RECRUITER_ROLE,
    SUBJECT,
    with_extra,
)

from medici.drafts.validate import check_draft


def _problems(message=GOOD, subject=SUBJECT, posting=POSTING, facts=FACTS, role=RECRUITER_ROLE):
    return check_draft(subject, message, posting=posting, person_role=role, facts=facts)


def _assert_flags(problems, text):
    assert any(text in p for p in problems), problems


def test_good_message_has_no_problems():
    assert _problems() == []


@pytest.mark.parametrize(
    ("sentence", "flagged"),
    [
        ("I also spent a term at Brightforge.", "Brightforge"),
        ("Brightforge gave me my first job.", "Brightforge"),
        ("I also spent a term at Quillmark Labs.", "Labs"),
        ("I also took courses at Loominary University.", "University"),
        ("I also took courses at the University of Quillmark.", "University"),
        ("I am starting a PhD soon.", "PhD"),
        ("I also wrote a tool called Moonjar.", "Moonjar"),
        ("I also know Terraform.", "Terraform"),
        ("I also know kubernetes well.", "kubernetes"),
        ("I built it with react.", "react"),
        ("Kubernetes is part of my week.", "Kubernetes"),
        ("I also like working in TypeScript.", "TypeScript"),
        ("I started there in March.", "March"),
        ("I started there in 2019.", "2019"),
        ("It ran for 300 people.", "300"),
        ("It ran for 40 people.", "40"),
        ("It also saved 55% of the time.", "55%"),
        ("It ran for three hundred people.", "three"),
        ("I did this for two years.", "two"),
        ("It doubled our speed.", "doubled"),
        ("I built it last summer.", "last summer"),
    ],
)
def test_invented_detail_is_refused(sentence, flagged):
    _assert_flags(_problems(with_extra(sentence)), flagged)


@pytest.mark.parametrize(
    ("sentence", "flagged"),
    [
        ("I also spent a term at brightforge.", "brightforge"),
        ("My internship at brightforge taught me a lot.", "brightforge"),
        ("I joined brightforge for a term.", "brightforge"),
        ("I'm also a part-time student at riverbend.", "riverbend"),
        ("I also took courses at riverbend college.", "riverbend college"),
        ("I also took night classes at a riverbend college.", "riverbend college"),
        ("I also know elixir.", "elixir"),
        ("I also wrote a service in elixir.", "elixir"),
        ("I've used elixir and Python together.", "elixir"),
        ("I also built a parser using zorblang.", "zorblang"),
        ("It ran on haskell.", "haskell"),
        ("At brightforge I learned a lot.", "brightforge"),
        ("My previous employer was brightforge.", "brightforge"),
        ("My employer, brightforge, makes invoices.", "brightforge"),
        ("My last job was at brightforge.", "brightforge"),
        ("My internship was with brightforge.", "brightforge"),
        ("Before that I worked for brightforge.", "brightforge"),
        ("I also interned for brightforge.", "brightforge"),
        ("I was employed by brightforge.", "brightforge"),
        ("My company is brightforge.", "brightforge"),
        ("I studied at riverbend before this.", "riverbend"),
        ("I graduated from riverbend.", "riverbend"),
        ("My school was riverbend.", "riverbend"),
        ("My college is called riverbend.", "riverbend"),
        ("The app was built with elixir.", "elixir"),
        ("That project was written in zorblang.", "zorblang"),
        ("The service runs on zorblang.", "zorblang"),
    ],
)
def test_invented_lower_case_name_or_tool_is_refused(sentence, flagged):
    _assert_flags(_problems(with_extra(sentence)), flagged)


@pytest.mark.parametrize(
    "sentence",
    [
        "I worked on it at home in the evenings.",
        "I built most of it at night.",
        "I wrote it in a weekend.",
        "I've worked with messy data before.",
        "I learned a lot at a small startup.",
        "I took classes at a community college before university.",
        "I went to high school nearby.",
        "I know enough to read the code.",
        "I used it at work every day.",
        "At home I built a small version first.",
        "Looking at invoices, I learned a lot.",
        "My employer was small, so I did a bit of everything.",
        "My school is nearby.",
        "I worked for a small team there.",
        "I studied at home for most of it.",
        "I graduated from high school in 2025.",
        "The job was built with care.",
        "It was written in Python and runs on Docker.",
        "My internship was at Loominary Labs.",
        "I worked for Loominary Labs as a Developer Intern.",
        "I wrote it in python and tested it with docker.",
        "I'd like to learn more about invoices in practice.",
    ],
)
def test_ordinary_lower_case_sentences_pass(sentence):
    assert _problems(with_extra(sentence)) == []


def test_invented_detail_in_the_subject_is_refused():
    _assert_flags(_problems(subject="Question from a Brightforge intern"), "Brightforge")


@pytest.mark.parametrize(
    "sentence",
    [
        "I also use Docker and Git.",
        "I also use Docker-based tests.",
        "That was in August 2026.",
        "The Kafka side is new to me.",
        "I have not used Kafka yet.",
        "The role is listed for Summer 2027 in Toronto.",
        "I'd be happy to share the code.",
        "One small project, Tidepool, is a queue in Go.",
        "I finish my BSc in 2028.",
        "It cut errors by 40 percent.",
        "I had one or two questions about the work.",
        "I study CS.",
        "I would like to copy records to Kafka myself.",
        "I'm a student interested in the Software Engineer Intern role.",
        "I'm a student looking at the Software Engineer Intern role.",
        "I'd use Kafka if the team does.",
    ],
)
def test_real_details_and_ordinary_sentences_pass(sentence):
    assert _problems(with_extra(sentence)) == []


@pytest.mark.parametrize(
    ("sentence", "flagged"),
    [
        ("I have used Kafka for a while.", "Kafka"),
        ("I've built services with Python, Docker, and Kafka.", "Kafka"),
        ("I have experience with Kafka.", "Kafka"),
        ("I previously worked at Quillmark.", "Quillmark"),
        ("I've been using Kafka at home.", "Kafka"),
        ("Before that I'd used Kafka.", "Kafka"),
        ("I was a Software Engineer Intern at Loominary Labs.", "Engineer"),
        ("I worked as a Software Engineer Intern there.", "Engineer"),
    ],
)
def test_detail_only_in_the_posting_cannot_be_claimed_as_the_users_own(sentence, flagged):
    _assert_flags(_problems(with_extra(sentence)), flagged)


def test_own_experience_next_to_a_posting_detail_passes():
    sentence = "I used Python at Loominary Labs, and the Kafka work at Quillmark looks new to me."
    assert _problems(with_extra(sentence)) == []


@pytest.mark.parametrize(
    "sentence",
    [
        "A mutual friend mentioned the team.",
        "I was referred by someone on the team.",
        "It was great meeting you.",
        "As we discussed, I can start soon.",
        "I saw your profile online.",
        "I read your post about invoices.",
        "I know you lead hiring there.",
        "I noticed that you joined recently.",
        "I found your email online.",
        "I guessed your address from the company format.",
        "I am a fellow student.",
        "I have already applied for the role.",
        "I have attached my resume.",
    ],
)
def test_untrue_or_personal_claims_are_refused(sentence):
    _assert_flags(_problems(with_extra(sentence)), "claim")


@pytest.mark.parametrize(
    "sentence",
    [
        "I hope this email finds you well.",
        "I am reaching out about the role.",
        "I am passionate about invoices.",
        "I admire what the company does.",
        "The team is doing amazing things.",
        "I would be a perfect fit.",
        "It would be a dream job.",
    ],
)
def test_flattery_and_stock_phrases_are_refused(sentence):
    _assert_flags(_problems(with_extra(sentence)), "phrase")


NATURAL_DRAFTS = {
    "recruiter": """I'm in my third year of computer science at North Example University, and I'm \
applying for the Software Engineer Intern role on Quillmark's Billing team.

At Loominary Labs, I wrote a Python job that checks 1,200 invoices every night. The tricky part \
wasn't the code. It was figuring out what counted as a real mismatch. By the end, errors were down \
40%.

Your posting mentions moving invoice data from Kafka into PostgreSQL. I've used PostgreSQL a fair \
bit, but Kafka would be new to me, and I'd like to learn it properly.

When you look at applications for this role, is there anything in particular the team wants to see \
first?""",
    "team member": """I study computer science at North Example University, and I'd like to apply \
for the Software Engineer Intern position in Toronto for Summer 2027.

On the side I made Tidepool, a small queue written in Go. It's not fancy. It taught me how easy it \
is to lose a message when a worker dies halfway through, and I spent a few evenings fixing exactly \
that.

Since the Billing team moves invoices from Kafka into PostgreSQL, I imagine you deal with the same \
problem, only with real money involved.

How does the team make sure an invoice doesn't get processed twice?""",
}


@pytest.mark.parametrize("message", NATURAL_DRAFTS.values(), ids=NATURAL_DRAFTS.keys())
def test_natural_drafts_are_not_refused(message):
    assert _problems(message) == []


def test_length_limits():
    _assert_flags(_problems("\n\n".join((OPENING, ASK))), "words")
    _assert_flags(_problems("\n\n".join((OPENING, FACT, LINK, LINK, LINK, ASK))), "words")


@pytest.mark.parametrize("ask", ["Thank you for reading.", f"{ASK} Can we talk?"])
def test_exactly_one_question(ask):
    _assert_flags(_problems("\n\n".join((OPENING, FACT, LINK, LINK, ask))), "one question")


def test_a_short_call_can_be_the_ask():
    ask = "Could I ask you about the role in a 15 minute call?"
    assert _problems("\n\n".join((OPENING, FACT, LINK, ask))) == []


def test_must_be_about_this_role():
    message = GOOD.replace("Software Engineer Intern role", "job").replace(" at Quillmark", "")
    _assert_flags(_problems(message, subject="Question about a job"), "company or the role")


def test_must_use_a_fact_from_the_user():
    message = "\n\n".join(
        (
            "I'm a student and I'm interested in the Software Engineer Intern role at Quillmark.",
            LINK.replace("PostgreSQL", "one place"),
            LINK.replace("PostgreSQL", "one place"),
            ASK,
        )
    )
    _assert_flags(_problems(message), "own facts")


@pytest.mark.parametrize("subject", ["", "a\nb", "Question " * 12, "Re: the role", "Fwd: the role"])
def test_bad_subject_is_refused(subject):
    _assert_flags(_problems(subject=subject), "subject")


@pytest.mark.parametrize(
    "message",
    [
        f"Hi there,\n\n{GOOD}",
        f"Dear Billing team,\n\n{GOOD}",
        f"{GOOD}\n\nBest regards,\nBilling",
        f"{GOOD}\n\nThanks,",
        f"To: Billing\n\n{GOOD}",
        with_extra("My name is [name]."),
    ],
)
def test_greeting_signoff_and_blanks_are_added_by_code_only(message):
    assert _problems(message)


def test_company_whose_name_looks_like_a_domain_can_be_named():
    posting = dataclasses.replace(POSTING, company="Quillmark.io")
    assert _problems(GOOD.replace("Quillmark.", "Quillmark.io."), posting=posting) == []


def test_node_js_is_not_a_link():
    facts = dataclasses.replace(FACTS, tools=(*FACTS.tools, "Node.js"))
    assert _problems(with_extra("I also use Node.js."), facts=facts) == []


# Invented names in lower case, wherever they sit (PR 109 review): no source vouches for them.
@pytest.mark.parametrize(
    "sentence",
    [
        "I was on the brightforge team.",
        "I go to riverbend.",
        "I write nim every day.",
        "The brightforge team was kind to me.",
        "Last year I shipped a zorblang service.",
        "I write rust every day.",
    ],
)
def test_an_invented_lower_case_name_is_refused_anywhere(sentence):
    problems = _problems(with_extra(sentence))
    assert any("word not in the posting, the role or your facts" in p for p in problems), problems


def test_words_from_the_posting_and_facts_are_allowed_in_any_form():
    # "invoice" is vouched for by the posting's "invoices"; "loominary" by the facts.
    assert _problems(with_extra("Each invoice at Loominary Labs had to match.")) == []
