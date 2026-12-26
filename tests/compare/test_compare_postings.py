"""Reading the postings, from a JSON file or from the owner's own script."""

from __future__ import annotations

import json

import pytest

from medici.compare.postings import NoPostings, read_postings

SCRIPT = """
import json, sys, urllib.request
from getpass import getpass
from pathlib import Path
from medici.discovery import AnthropicSearchClient, find_formats, find_people
from medici.posting import Posting

here = Path(__file__).parent
rows = json.loads((here / "mine.json").read_text())
if input("Type yes to start: ") != "yes":
    sys.exit()
key = getpass("Key: ")
for row in rows:
    job = Posting(row["at"], None, row["job"], None, None)
    client = AnthropicSearchClient(api_key=key)
    print(len(find_people(job, client)))
    find_formats(job.company, "oakmoss.example.test", client)
(here / "result.txt").write_text("changed")
with open(here / "result.txt", "a") as out:
    out.write("changed")
"""
ROWS = [
    {"at": "Oakmoss Labs", "job": "Data intern"},
    {"at": "Fernhill Works", "job": "Web co-op"},
    {"at": "Oakmoss Labs", "job": "Data intern"},
]


@pytest.fixture
def script(tmp_path):
    (tmp_path / "mine.json").write_text(json.dumps(ROWS))
    (tmp_path / "result.txt").write_text("the last real result")
    path = tmp_path / "run_test.py"
    path.write_text(SCRIPT)
    return path


def names(postings):
    return [(one.company, one.title) for one in postings]


def test_the_postings_of_a_script_are_read_without_running_it_for_real(script, capfd):
    found = read_postings(script)
    assert names(found) == [("Oakmoss Labs", "Data intern"), ("Fernhill Works", "Web co-op")]
    assert (script.parent / "result.txt").read_text() == "the last real result"
    assert capfd.readouterr() == ("", "")


def test_a_script_that_reads_its_key_from_the_terminal_gets_a_made_up_one(script, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "invented-anthropic-key-0001")
    text = SCRIPT.replace('getpass("Key: ")', '__import__("os").environ["ANTHROPIC_API_KEY"]')
    script.write_text(text + "\nassert 'invented' not in key\n")
    assert len(read_postings(script)) == 2
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert len(read_postings(script)) == 2


def test_a_script_that_fails_says_only_what_kind_of_error(script):
    script.write_text("raise RuntimeError('Tamsin Rook')")
    with pytest.raises(NoPostings, match="RuntimeError") as caught:
        read_postings(script)
    assert "Tamsin" not in str(caught.value)


@pytest.mark.parametrize(
    "call",
    [
        "import urllib.request; urllib.request.urlopen('https://example.test')",
        "import socket; socket.create_connection(('127.0.0.1', 9), timeout=1)",
    ],
)
def test_nothing_the_script_does_reaches_a_network(script, call):
    script.write_text(call + "\nraise RuntimeError")
    with pytest.raises(NoPostings, match="stopped with OSError "):
        read_postings(script)


def test_a_json_list_works_too(tmp_path):
    path = tmp_path / "postings.json"
    path.write_text(json.dumps([{"company": "Oakmoss Labs", "title": "Data intern"}]))
    assert names(read_postings(path)) == [("Oakmoss Labs", "Data intern")]


@pytest.mark.parametrize("text", ["", "{}", "[]", "[1]", '[{"company": "x"}]'])
def test_a_file_that_is_not_that_is_refused(tmp_path, text):
    path = tmp_path / "postings.json"
    path.write_text(text)
    with pytest.raises(NoPostings):
        read_postings(path)


def test_a_missing_file_is_named(tmp_path):
    with pytest.raises(NoPostings, match="no file"):
        read_postings(tmp_path / "nowhere.py")
