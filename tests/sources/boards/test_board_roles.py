import pytest

from medici.sources.boards.roles import is_tech_internship


@pytest.mark.parametrize(
    ("title", "team"),
    [
        ("Software Engineer Intern", ""),
        ("Data Science Co-op (Winter 2027)", ""),
        ("Firmware Coop", ""),
        ("Product Manager Intern", ""),
        ("Technical Program Manager Intern", ""),
        ("Machine Learning Internship", ""),
        ("Student Researcher, Robotics", ""),
        ("Stagiaire en développement logiciel", ""),
        ("Stage - Développeur web", ""),
        ("Summer 2027 Internship", "Engineering"),
    ],
)
def test_keeps(title, team):
    assert is_tech_internship(title, team=team)


@pytest.mark.parametrize(
    ("title", "team"),
    [
        ("Software Engineer", ""),
        ("Software Engineer, New Grad", ""),
        ("New Graduate - Machine Learning", ""),
        ("Junior Web Developer", ""),
        ("Entry-Level QA Analyst", ""),
        ("Early Career Software Engineer", ""),
        ("Graduate Data Scientist", ""),
        ("Senior Software Engineer", ""),
        ("Senior Software Engineer, Intern Tools", ""),
        ("Internal Tools Engineer", ""),
        ("International Data Lead", ""),
        ("Early Stage Software Engineer", ""),
        ("Internship Program Manager", "Engineering"),
        ("University Recruiter, Software Interns", ""),
        ("Campus Recruiting Specialist, Engineering Co-op", ""),
        ("Marketing Intern", "Marketing"),
        ("Legal Co-op", "Legal"),
    ],
)
def test_drops(title, team):
    assert not is_tech_internship(title, team=team)


def test_the_boards_own_job_type_counts():
    assert is_tech_internship("Machine Learning Researcher", job_type="Intern")
    assert is_tech_internship("Data Analyst", job_type="Co-op Student")
    assert not is_tech_internship("Machine Learning Researcher", job_type="FullTime")
    assert not is_tech_internship("Data Analyst", job_type="Internal transfer")
