"""LaTeX renderer: Jake's template macros and resume JSON → .tex."""

from __future__ import annotations

from pathlib import Path

from medici.resume.render.escape import escape_latex
from medici.resume.render.render import (
    TEMPLATE_MACROS,
    load_template,
    render_resume,
)
from medici.resume.schema.facts import (
    EducationEntry,
    ExperienceEntry,
    ProjectEntry,
    ResumeDocument,
)

_REPO = Path(__file__).resolve().parents[2]
_TEMPLATE = _REPO / "templates" / "jakes.tex"

_SAMPLE = ResumeDocument(
    education=(
        EducationEntry(
            school="North Example Institute",
            degree="B.S. Computer Science",
            location="Sampleville, EX",
            dates="Sep 2015 -- May 2019",
        ),
    ),
    experience=(
        ExperienceEntry(
            employer="Loominary Labs",
            title="Platform Engineer",
            location="Ficton, EX",
            dates="Jun 2019 -- Present",
            bullets=("Shipped batch jobs on example.test.",),
        ),
    ),
    projects=(
        ProjectEntry(
            name="fixture-cache",
            dates="Jan 2018 -- Apr 2018",
            tools=("Python",),
            bullets=("Cached fixture payloads for tests.",),
        ),
    ),
    skills=("Python", "PostgreSQL", "Docker"),
)


def test_template_exists_with_named_macros():
    text = load_template(_TEMPLATE)
    for macro in TEMPLATE_MACROS:
        assert macro in text


def test_render_fills_all_macros():
    tex = render_resume(_SAMPLE, template_path=_TEMPLATE)
    for macro in TEMPLATE_MACROS:
        assert macro not in tex
    assert r"\section{Education}" in tex
    assert r"\section{Experience}" in tex
    assert escape_latex("North Example Institute") in tex
    assert escape_latex("Loominary Labs") in tex
    assert escape_latex("fixture-cache") in tex
    assert escape_latex("Python") in tex


def test_render_escapes_hostile_bullets():
    hostile = ResumeDocument(
        education=(),
        experience=(
            ExperienceEntry(
                employer="Loominary Labs",
                title=r"Lead & Co.$100%",
                location="Ficton~^",
                dates="2020 -- Present",
                bullets=(r"\input{evil} #1 _x",),
            ),
        ),
        skills=(r"C\++",),
    )
    tex = render_resume(hostile, template_path=_TEMPLATE)
    assert r"\input{evil}" not in tex
    assert "evil" in tex
    assert r"\&" in tex
    assert r"\%" in tex
    assert r"\#" in tex
    assert r"\_" in tex
    assert r"\textbackslash{}" in tex


def test_school_name_like_macro_does_not_inject_skills_section():
    doc = ResumeDocument(
        education=(
            EducationEntry(
                school="@@MEDICI_SKILLS@@",
                degree="B.S. Example Studies",
                dates="2018 -- 2020",
            ),
        ),
        experience=(),
        skills=("Python", "Docker"),
    )
    tex = render_resume(doc, template_path=_TEMPLATE)
    # One skills section, after the education that only looks like the macro.
    assert tex.count(r"\section{Technical Skills}") == 1
    education_part, _, _ = tex.partition(r"\section{Technical Skills}")
    assert escape_latex("@@MEDICI_SKILLS@@") in education_part


def test_skill_text_like_macro_does_not_break_render():
    doc = ResumeDocument(
        education=(),
        experience=(),
        skills=("@@MEDICI_EDUCATION@@", "Python"),
    )
    tex = render_resume(doc, template_path=_TEMPLATE)
    assert escape_latex("@@MEDICI_EDUCATION@@") in tex
    assert "@@MEDICI_EDUCATION@@" not in tex  # filled once, never by the skill's text
    assert r"\section{Education}" not in tex  # no education, so no section


def test_experience_subheading_title_bold_before_employer():
    tex = render_resume(_SAMPLE, template_path=_TEMPLATE)
    employer = escape_latex("Loominary Labs")
    title = escape_latex("Platform Engineer")
    dates = escape_latex("Jun 2019 -- Present")
    location = escape_latex("Ficton, EX")
    chunk = f"{{{title}}}{{{dates}}}\n {{{employer}}}{{{location}}}"
    assert chunk in tex


def test_render_omits_empty_projects_section():
    doc = ResumeDocument(
        education=_SAMPLE.education,
        experience=_SAMPLE.experience,
        skills=_SAMPLE.skills,
        projects=(),
    )
    tex = render_resume(doc, template_path=_TEMPLATE)
    assert r"\section{Projects}" not in tex


# --- E5-6: the heading, empty sections, and < > | ------------------------------------------


def _contact():
    from medici.resume.schema import ContactFact

    return ContactFact(
        name="Wren Talbot-Ashe",
        email="wren@example.test",
        phone="+1 555 0100",
        links=("https://www.example.test/wren/", "https://code.example.test/wren"),
    )


def test_the_heading_is_the_users_name_and_contact_details_from_their_facts():
    tex = render_resume(_SAMPLE, template_path=_TEMPLATE, contact=_contact())
    body = tex.partition(r"\begin{document}")[2]
    heading = body.partition(r"\section")[0]
    assert r"\scshape Wren Talbot-Ashe" in heading
    assert (
        r"+1 555 0100 $|$ \href{mailto:wren@example.test}{\underline{wren@example.test}}"
        r" $|$ \href{https://www.example.test/wren/}{\underline{example.test/wren}}"
        r" $|$ \href{https://code.example.test/wren}{\underline{code.example.test/wren}}"
        in heading
    )


def test_no_contact_means_no_heading():
    tex = render_resume(_SAMPLE, template_path=_TEMPLATE)
    assert r"\begin{center}" not in tex
    assert "@@MEDICI_HEADING@@" not in tex


def test_contact_text_is_escaped_and_never_a_command():
    from medici.resume.schema import ContactFact

    tex = render_resume(
        _SAMPLE,
        template_path=_TEMPLATE,
        contact=ContactFact(name=r"Wren \input{x} #1"),
    )
    assert r"\input{x}" not in tex
    assert r"Wren \textbackslash{}input\{x\} \#1" in tex


def test_empty_sections_are_left_out():
    doc = ResumeDocument(education=(), experience=(), skills=())
    tex = render_resume(doc, template_path=_TEMPLATE, contact=_contact())
    for title in ("Education", "Experience", "Projects", "Technical Skills"):
        assert rf"\section{{{title}}}" not in tex
    assert r"\resumeSubHeadingListStart" + "\n" + r" \resumeSubHeadingListEnd" not in tex


def test_less_than_greater_than_and_bar_print_as_themselves():
    assert escape_latex("a < b > c | d") == r"a \textless{} b \textgreater{} c \textbar{} d"
    template = _TEMPLATE.read_text(encoding="utf-8")
    assert r"\usepackage[T1]{fontenc}" in template
