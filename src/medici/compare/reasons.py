"""Why writing was refused, in fixed words.

A problem from the checks quotes the model, and so perhaps a posting. Only the kind of problem
leaves this file, never the problem.
"""

from __future__ import annotations

from collections.abc import Iterable

OTHER = "another rule"
_FACT = "unknown award, course, certificate or language"
_NAME = "unknown name, tool or date"
_SHAPE = "greeting, sign-off, brackets or hidden characters"
# How each problem in medici.drafts.validate and medici.resume starts.
_STARTS = (
    ("stock phrase that ", "stock phrase"),
    ("claim that ", "false claim"),
    ("unknown name", _NAME),
    ("unknown date", "unknown date"),
    ("unknown number", "unknown number"),
    ("unknown metric", "unknown number"),
    ("unknown tool", "unknown tool"),
    ("unknown employer", "unknown employer"),
    ("unknown title", "unknown title"),
    ("unknown school", "unknown school"),
    ("unknown degree", "unknown degree"),
    ("unknown project", "unknown project"),
    ("unknown link", "unknown link"),
    ("unknown award", _FACT),
    ("unknown course", _FACT),
    ("unknown certificate", _FACT),
    ("unknown spoken language", _FACT),
    ("word not in the posting", "word that is not everyday or in the facts"),
    ("the message has ", "wrong length"),
    ("the message must ask exactly one question", "not exactly one question"),
    ("the message must not have ", _SHAPE),
    ("the draft must not have a link", "link, address or phone number"),
    ("the draft must not have ", _SHAPE),
    ("the draft must not name another person", "names another person"),
    ("the draft must name the company", "does not name the company or role"),
    ("the draft does not use ", "uses no fact, or too many"),
    ("the draft lists too many ", "uses no fact, or too many"),
    ("the subject must ", "subject line"),
    ("the answer was not one ", "malformed answer"),
)
_BORROWED = " is in the posting but not in the user's experience"  # after the word itself
_CLAIMED = "posting's words claimed"
NO_ANSWER, NETWORK = "no usable answer", "service or network"
LABELS = frozenset({OTHER, _CLAIMED, NO_ANSWER, NETWORK, *(label for _, label in _STARTS)})


def kinds(problems: Iterable[str]) -> set[str]:
    return {_kind(problem) for problem in problems}


def _kind(problem: str) -> str:
    for start, label in _STARTS:
        if problem.startswith(start):
            return label
    return _CLAIMED if problem.endswith(_BORROWED) else OTHER
