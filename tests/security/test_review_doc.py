"""Every check the security review claims is backed by a test that exists."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / "docs" / "security-review.md"
_REF = re.compile(r"`(tests/[\w/]+\.py)::(\w+)`")


def _test_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}


def test_the_review_names_tests():
    assert len(_REF.findall(REVIEW.read_text(encoding="utf-8"))) >= 10


def test_every_test_the_review_names_exists():
    missing = []
    for file, name in _REF.findall(REVIEW.read_text(encoding="utf-8")):
        path = ROOT / file
        if not path.is_file() or name not in _test_names(path):
            missing.append(f"{file}::{name}")
    assert missing == []


def test_every_security_test_is_in_the_review():
    text = REVIEW.read_text(encoding="utf-8")
    named = {name for _, name in _REF.findall(text)}
    unlisted = []
    for path in sorted((ROOT / "tests" / "security").glob("test_*.py")):
        if path.name == Path(__file__).name:
            continue
        unlisted += [n for n in _test_names(path) if n.startswith("test_") and n not in named]
    assert unlisted == []
