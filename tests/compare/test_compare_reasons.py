"""Why writing was refused, as fixed words that hold nothing of the text."""

from __future__ import annotations

import ast
import inspect

import pytest

from medici.compare import reasons
from medici.compare.reasons import OTHER, kinds
from medici.drafts import validate as draft_checks
from medici.resume.prompt import bullets as bullet_checks
from medici.resume.schema import validate as resume_checks


@pytest.mark.parametrize(
    ("problem", "kind"),
    [
        ("stock phrase that must not be made: 'reach out'", "stock phrase"),
        ("claim that must not be made: 'my application'", "false claim"),
        ("unknown name, tool or date: 'Zorblang'", "unknown name, tool or date"),
        ("unknown name or tool: 'zorblang'", "unknown name, tool or date"),
        ("unknown name: 'at Zorb'", "unknown name, tool or date"),
        ("'Kafka' is in the posting but not in the user's experience", "posting's words claimed"),
        ("the message has 150 words; it needs 60 to 140", "wrong length"),
        ("unknown tool: 'Zorblang' in skills", "unknown tool"),
        ("unknown tool in bullet: 'ZorbDB'", "unknown tool"),
        ("unknown metric in bullet: '99%'", "unknown number"),
        ("unknown number: '7' in experience at 'Zorb' bullet", "unknown number"),
        ("unknown title: 'CEO' for employer 'Zorb' (expected 'Intern')", "unknown title"),
        ("unknown course: 'Zorbing'", "unknown award, course, certificate or language"),
        ("Tamsin Rook wrote something new", OTHER),
    ],
)
def test_each_problem_has_a_kind(problem, kind):
    assert kinds([problem, problem]) == {kind}


@pytest.mark.privacy
def test_a_kind_is_always_one_of_the_fixed_words():
    for text in ("Tamsin Rook", "unknown Tamsin Rook: 'x'", "", "unknown tool\nTamsin: 'x'"):
        assert kinds([text]) <= reasons.LABELS
    assert "Tamsin" not in "".join(reasons.LABELS)


def _wordings(module) -> list[str]:
    """The fixed start of every text in a module that could be a problem."""
    found = []
    for node in ast.walk(ast.parse(inspect.getsource(module))):
        if isinstance(node, ast.JoinedStr) and isinstance(node.values[0], ast.Constant):
            found.append(str(node.values[0].value))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append(node.value)
    starts = ("unknown ", "the message ", "the subject ", "the draft ", "word not in")
    return [text for text in found if text.startswith(starts) and text != "unknown "]


def test_no_wording_of_the_checks_is_without_a_kind():
    """A new check, or new words for one, needs a kind here."""
    wordings = [
        text
        for module in (draft_checks, resume_checks, bullet_checks)
        for text in _wordings(module)
    ]
    assert len(wordings) > 25
    assert [text for text in wordings if OTHER in kinds([text])] == []
