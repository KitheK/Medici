"""Reading the postings: a JSON list, and never a script."""

from __future__ import annotations

import json

import pytest

from medici.compare.postings import NoPostings, read_postings

FORMAT = '[{"company": "...", "title": "..."}]'


def test_a_json_list_is_read_in_order(tmp_path):
    path = tmp_path / "postings.json"
    rows = [
        {"company": "Oakmoss Labs", "title": "Data intern"},
        {"company": "Fernhill Works", "title": "Web co-op", "domain": "fernhill.example.test"},
    ]
    path.write_text("\ufeff" + json.dumps(rows), encoding="utf-8")  # as Windows may save it
    found = [(one.company, one.title, one.domain) for one in read_postings(path)]
    assert found == [
        ("Oakmoss Labs", "Data intern", None),
        ("Fernhill Works", "Web co-op", "fernhill.example.test"),
    ]


@pytest.mark.privacy
@pytest.mark.parametrize("name", ["run_test.py", "RUN_TEST.PY"])
def test_a_script_is_never_run_and_the_error_shows_the_format(tmp_path, name):
    ran = tmp_path / "ran.txt"
    path = tmp_path / name
    path.write_text(f"open({str(ran)!r}, 'w').write('Tamsin Rook')")
    with pytest.raises(NoPostings) as caught:
        read_postings(path)
    assert FORMAT in str(caught.value) and "Tamsin" not in str(caught.value)
    assert not ran.exists() and sorted(p.name for p in tmp_path.iterdir()) == [name]


@pytest.mark.parametrize("text", ["", "{}", "[]", "[1]", '[{"company": "x"}]', "\xff\xfe"])
def test_a_file_that_is_not_that_is_refused(tmp_path, text):
    path = tmp_path / "postings.json"
    path.write_text(text, encoding="latin-1")
    with pytest.raises(NoPostings) as caught:
        read_postings(path)
    assert FORMAT in str(caught.value)


def test_a_missing_file_is_named(tmp_path):
    with pytest.raises(NoPostings, match="no file"):
        read_postings(tmp_path / "nowhere.json")
