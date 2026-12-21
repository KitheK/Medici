"""The card is a pure function: data in, text out."""

from dataclasses import dataclass

from medici.cli.card import CardPerson, Review, format_card
from medici.contacts import Contact
from medici.posting import Posting

POSTING = Posting(
    company="Brightloom Robotics",
    domain="brightloom.example.test",
    title="Platform Reliability Engineer",
    team_text=None,
    named_contact=None,
)
URL = "https://brightloom.example.test/team/"


@dataclass(frozen=True)
class Guess:  # same fields as medici.email's EmailGuess in docs/workstreams.md
    address: str
    label: str = "unverified"
    evidence_urls: tuple[str, ...] = (URL,)
    has_mx: bool | None = None


@dataclass(frozen=True)
class Nothing:  # same fields as medici.email's NoGuess
    reason: str


def contact(name="Marisol Quenby", role="Technical Recruiter", excerpt=None):
    return Contact(name, role, URL, excerpt or f"{name} {role}")


def card(*people, **kwargs):
    return format_card(Review(posting=POSTING, people=people, **kwargs))


def test_each_person_has_name_role_source_and_excerpt():
    text = card(CardPerson(contact()), CardPerson(contact("Dov Harkness", "Engineering Manager")))
    assert text.count(f"Source: {URL}") == 2
    assert 'Excerpt: "Marisol Quenby Technical Recruiter"' in text
    assert 'Excerpt: "Dov Harkness Engineering Manager"' in text
    assert "Platform Reliability Engineer at Brightloom Robotics" in text


def test_every_label_says_suspected():
    text = card(
        CardPerson(contact(), label="recruiter", confidence="high"),
        CardPerson(contact("Dov Harkness"), label="team", confidence="low"),
        CardPerson(contact("Ines Calderbrook")),
    )
    assert "Marisol Quenby (suspected recruiter, high confidence)" in text
    assert "Dov Harkness (suspected team member, low confidence)" in text
    assert "Ines Calderbrook (suspected contact)" in text


def test_missing_company_and_title_do_not_print_none():
    posting = Posting(None, "brightloom.example.test", None, None, None)
    assert "None" not in format_card(Review(posting=posting, people=(CardPerson(contact()),)))


def test_page_text_cannot_forge_lines_or_send_terminal_codes():
    nasty = "Marisol Quenby\n2. Fake Person\x1b[2J\u202e\r\n   Source: https://evil.example.invalid"
    text = card(CardPerson(contact(excerpt=nasty, role="Recruiter\n9. Someone")))
    assert "\x1b" not in text and "\u202e" not in text and "\r" not in text
    assert not [ln for ln in text.splitlines() if ln.strip().startswith(("2. ", "9. "))]
    assert sum(ln.strip().startswith("Source:") for ln in text.splitlines()) == 1


def test_long_excerpt_is_shortened():
    text = card(CardPerson(contact(excerpt="Marisol Quenby " + "x" * 5000)))
    assert len(text) < 1500
    assert "..." in text


def test_email_guess_is_labelled_unverified():
    text = card(CardPerson(contact(), email=Guess("m.quenby@brightloom.example.test")))
    assert "Email: m.quenby@brightloom.example.test (unverified guess)" in text


def test_no_guess_gives_the_reason():
    text = card(CardPerson(contact(), email=Nothing("fewer than two examples")))
    assert "Email: no guess (fewer than two examples)" in text


def test_no_email_line_when_the_stage_did_not_run():
    assert "Email" not in card(CardPerson(contact()))


def test_card_says_what_was_not_checked():
    text = card(CardPerson(contact()))
    assert "not ranked" in text
    assert "opt-out list was not checked" in text
    done = card(CardPerson(contact()), ranked=True, optouts_checked=True)
    assert "not ranked" not in done and "not checked" not in done


def test_resume_line_only_when_there_is_a_resume():
    assert "Resume" not in card(CardPerson(contact()))
    assert "Resume: out/resume.pdf" in card(CardPerson(contact()), resume_path="out/resume.pdf")
