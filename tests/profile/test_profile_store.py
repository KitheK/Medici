"""Saving one section at a time, and never over a save that came from somewhere else."""

from __future__ import annotations

import json
import threading

import pytest

from medici.listings.store import get_facts, init_listings, save_facts
from medici.profile.sections import DEFAULT_PREFERENCES, NAMES, SectionRefused, shown
from medici.profile.store import ChangedElsewhere, load, save_section
from medici.resume.schema.facts import ContactFact, ProjectFact, UserFacts
from medici.store.db import connect
from tests.profile.profile_samples import SECTIONS, section

OLD = {
    "employers": [{"name": "Oakmoss Labs", "title": "Intern", "start": "2025", "bullets": ["A"]}],
    "schools": [{"name": "Fernhill College", "degree": "BSc", "end": "2027"}],
    "tools": ["Python", "Go"],
    "projects": [{"name": "Tidepool", "tools": ["Go"]}],
    "contact": {"name": "Wren Talbot-Ashe", "email": "wren@example.test"},
}


def fill(conn):
    for name in NAMES:
        save_section(conn, name, section(name), version=load(conn).version)
    return load(conn)


def answer(conn):
    profile = load(conn)
    return shown(profile.facts, profile.preferences)


def test_an_empty_profile_has_every_key(conn):
    assert load(conn).version == 0
    found = answer(conn)
    assert found["about"] == {"name": "", "email": "", "phone": "", "city": "", "links": []}
    assert found["education"] == found["experience"] == found["projects"] == []
    assert set(found["skills"]) == set(SECTIONS["skills"])
    assert not any(found["skills"].values())
    assert found["preferences"] == DEFAULT_PREFERENCES
    assert (found["preferences"]["remote"], found["preferences"]["theme"]) == ("any", "system")


def test_facts_saved_before_load_unchanged(conn):
    """The row as an older Medici wrote it."""
    conn.execute("INSERT INTO user_facts VALUES (1, ?)", (json.dumps(OLD),))
    conn.commit()
    assert get_facts(conn).to_dict(with_contact=True) == OLD
    found = answer(conn)
    assert found["skills"]["other"] == ["Python", "Go"]
    assert found["experience"][0]["current"] is False  # though it has no end date
    assert found["experience"][0]["kind"] == ""
    # Saving another section does not rewrite them either.
    save_section(conn, "preferences", section("preferences"), version=0)
    assert get_facts(conn).to_dict(with_contact=True) == OLD


def test_every_section_comes_back_as_it_was_saved(conn):
    assert fill(conn).version == len(NAMES)
    assert answer(conn) == SECTIONS


@pytest.mark.parametrize("name", NAMES)
def test_saving_one_section_leaves_the_others_alone(conn, name):
    fill(conn)
    empty = shown(None, {})[name]
    save_section(conn, name, empty, version=load(conn).version)
    assert answer(conn) == {**SECTIONS, name: empty}


def test_an_old_version_is_refused_and_saves_nothing(conn):
    fill(conn)
    before = load(conn)
    for version in (0, before.version - 1, before.version + 1):
        with pytest.raises(ChangedElsewhere):
            save_section(conn, "projects", [], version=version)
    assert load(conn) == before


def test_a_refused_value_saves_nothing_and_keeps_the_version(conn):
    fill(conn)
    before = load(conn)
    with pytest.raises(SectionRefused):
        save_section(conn, "projects", [{}], version=before.version)
    assert load(conn) == before
    assert not conn.in_transaction


@pytest.mark.integration
def test_of_many_saves_from_one_version_only_one_succeeds(tmp_path):
    path = tmp_path / "medici.db"
    first = connect(path)
    init_listings(first)
    start, results = threading.Barrier(8), []

    def save(n: int) -> None:
        conn = connect(path)
        value = {**section("about"), "city": f"Town {n}"}
        start.wait(10)
        try:
            save_section(conn, "about", value, version=0)
            results.append(n)
        except ChangedElsewhere:
            results.append(None)
        finally:
            conn.close()

    threads = [threading.Thread(target=save, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    winners = [n for n in results if n is not None]
    assert (len(results), len(winners)) == (8, 1)
    assert load(first).version == 1
    assert answer(first)["about"]["city"] == f"Town {winners[0]}"
    first.close()


# --- the first facts form ----------------------------------------------------------------------


def from_first_form(conn, **changes):
    """What the first form sends: the saved facts without anything it does not know."""
    data = get_facts(conn).to_dict(with_contact=True)
    known = {
        "schools": {"name", "degree", "location", "start", "end"},
        "employers": {"name", "title", "location", "start", "end", "bullets"},
        "projects": {"name", "start", "end", "tools", "bullets"},
    }
    sent = {
        key: [{k: v for k, v in item.items() if k in fields} for item in data[key]]
        for key, fields in known.items()
    }
    sent["tools"] = data["tools"]
    sent["contact"] = {k: v for k, v in data.get("contact", {}).items() if k != "city"}
    return UserFacts.from_dict({**sent, **changes})


def test_the_first_form_raises_the_version_and_keeps_every_new_field(conn):
    version = fill(conn).version
    save_facts(conn, from_first_form(conn))
    assert load(conn).version == version + 1
    assert answer(conn) == SECTIONS
    with pytest.raises(ChangedElsewhere):
        save_section(conn, "projects", [], version=version)


def test_new_fields_follow_an_item_that_the_first_form_moved_or_edited(conn):
    fill(conn)
    second = {**section("education")[0], "name": "Thornfield Institute", "awards": ["Medal"]}
    two = [section("education")[0], second]
    save_section(conn, "education", two, version=load(conn).version)
    schools = from_first_form(conn).to_dict()["schools"]
    schools.reverse()
    schools[1]["degree"] = "BSc Mathematics"  # Fernhill
    schools[0]["name"] = "Thornfeld Institute"
    save_facts(conn, from_first_form(conn, schools=schools))
    found = answer(conn)["education"]
    assert [(s["name"], s["awards"]) for s in found] == [
        ("Thornfeld Institute", ["Medal"]),
        ("Fernhill College", ["Larkspur Scholarship 2025"]),
    ]


def test_an_award_never_moves_to_another_school(conn):
    fill(conn)
    other = {"name": "Thornfield Institute", "degree": "MSc", "end": "2030"}
    save_facts(conn, from_first_form(conn, schools=[other]))
    school = answer(conn)["education"][0]
    assert (school["awards"], school["courses"], school["expected"]) == ([], [], False)


def test_the_first_form_can_end_a_job_and_change_tools(conn):
    fill(conn)
    jobs = from_first_form(conn).to_dict()["employers"]
    jobs[0]["end"] = "Aug 2026"
    facts = from_first_form(conn, employers=jobs, tools=["Go", "Zig"], contact=None)
    save_facts(conn, facts)
    found = answer(conn)
    assert (found["experience"][0]["current"], found["experience"][0]["kind"]) == (
        False,
        "internship",
    )
    assert found["skills"]["languages"] == ["Go"]
    assert found["skills"]["other"] == ["Zig"]
    assert found["about"] == {
        "name": "",
        "email": "",
        "phone": "",
        "city": "Marrowgate",
        "links": [],
    }


def test_two_jobs_at_one_place_keep_their_own_kind(conn):
    first, second = section("experience")[0], section("experience")[0]
    second |= {"title": "Developer", "current": False, "end": "Aug 2025", "kind": "co-op"}
    save_section(conn, "experience", [first, second], version=0)
    jobs = from_first_form(conn).to_dict()["employers"][1:]
    jobs[0]["bullets"] = ["Something new"]
    save_facts(conn, from_first_form(conn, employers=jobs))
    found = answer(conn)["experience"][0]
    assert (found["kind"], found["current"]) == ("co-op", False)

def test_an_older_http_link_still_loads_and_does_not_block_other_changes(conn):
    old = "http://example.test/wren"
    contact = ContactFact("Wren Talbot-Ashe", "wren@example.test", links=(old,))
    save_facts(conn, UserFacts(employers=(), schools=(), tools=(), contact=contact))
    about = shown(load(conn).facts, load(conn).preferences)["about"]
    assert about["links"] == [old]
    saved = save_section(conn, "about", about | {"city": "Halifax, NS"}, version=load(conn).version)
    assert (saved.facts.contact.city, saved.facts.contact.links) == ("Halifax, NS", (old,))


def test_an_older_http_project_link_does_not_block_other_changes(conn):
    old = "http://example.test/tide"
    save_facts(conn, UserFacts((), (), (), projects=(ProjectFact("Tide Table", link=old),)))
    projects = shown(load(conn).facts, load(conn).preferences)["projects"]
    projects[0]["start"] = "Jan 2026"
    saved = save_section(conn, "projects", projects, version=load(conn).version)
    assert (saved.facts.projects[0].start, saved.facts.projects[0].link) == ("Jan 2026", old)
