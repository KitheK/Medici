"""Missing stages, slow work and the daily refresh."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from medici.api.demo import demo_stages
from medici.api.refresher import Refresher
from medici.api.stages import DraftRejected, Stages, load_stages
from medici.api.warnings import placed

pytestmark = pytest.mark.integration


def wait_for(check, seconds: float = 10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


@pytest.mark.parametrize(
    ("stage", "method", "path"),
    [
        ("store", "GET", "/api/listings"),
        ("research", "POST", "/api/listings/{id}/research"),
        ("draft_email", "POST", "/api/listings/{id}/drafts/email"),
        ("draft_resume", "POST", "/api/listings/{id}/drafts/resume"),
        ("opt_out", "POST", "/api/people/{person}/opt-out"),
        ("refresh", "POST", "/api/refresh"),
        ("saved", "GET", "/api/saved"),
        ("saved", "POST", "/api/people/{person}/save"),
    ],
)
def test_a_missing_stage_says_so(start, stage, method, path):
    stages = demo_stages(delay=0)
    client = start(stages)
    listing_id = client.get("/api/listings").json["listings"][0]["id"]
    people = client.post(f"/api/listings/{listing_id}/research").json["people"]
    without = start(replace(stages, **{stage: None}))
    path = path.format(id=listing_id, person=people[0]["id"])
    body = {"person_id": people[0]["id"]} if path.endswith("email") else None
    reply = without.get(path) if method == "GET" else without.post(path, body)
    assert reply.status == 503
    assert reply.json["error"]["code"] == "not_available"
    assert "not available yet" in reply.json["error"]["message"]


def test_resume_can_be_saved_before_the_checker_exists(start):
    client = start(replace(demo_stages(delay=0), resume=None))
    listing_id = client.get("/api/listings").json["listings"][0]["id"]
    path = f"/api/listings/{listing_id}/drafts/resume"
    content = {"education": [], "experience": [], "skills": ["Python"], "projects": []}
    assert client.put(path, content).status == 200
    assert client.get(f"/api/listings/{listing_id}/resume.pdf").status == 503


def test_drafts_need_the_users_facts(start):
    client = start(demo_stages(delay=0, with_facts=False))
    listing_id = client.get("/api/listings").json["listings"][0]["id"]
    reply = client.post(f"/api/listings/{listing_id}/drafts/resume")
    assert reply.status == 409
    assert reply.json["error"]["code"] == "facts_needed"


def test_slow_research_does_not_freeze_other_requests(start):
    stages = demo_stages(delay=0)
    release, started = threading.Event(), threading.Event()

    def slow(conn, listing_id, *, now):
        started.set()
        release.wait(10)
        return stages.research(conn, listing_id, now=now)

    client = start(replace(stages, research=slow))
    rows = client.get("/api/listings").json["listings"]
    path = f"/api/listings/{next(r['id'] for r in rows if not r['contact_count'])}"
    replies = []
    worker = threading.Thread(target=lambda: replies.append(client.post(f"{path}/research")))
    worker.start()
    try:
        assert started.wait(5)
        assert client.get(path).json["researching"] is True
        second = client.post(f"{path}/research")
        assert second.status == 409
        assert second.json["error"]["code"] == "already_running"
    finally:
        release.set()
        worker.join(10)
    assert replies[0].status == 200
    assert client.get(path).json["researching"] is False


class FakeRefresh:
    def __init__(self, due: bool, error: Exception | None = None) -> None:
        self.due, self.error, self.runs = due, error, 0
        self.release = threading.Event()

    def run_if_due(self, conn, *, now):
        return self.run(conn, now=now) if self.due else None

    def last_run(self, conn):
        return None

    def run(self, conn, *, now):
        self.runs += 1
        self.release.wait(10)
        if self.error:
            raise self.error
        return {"added": 2, "removed": 1, "failed": ["boards"]}


def test_missed_refresh_is_made_up_at_start_without_blocking(start):
    refresh = FakeRefresh(due=True)
    client = start(replace(demo_stages(delay=0), refresh=refresh))
    try:
        assert client.get("/api/listings").json["refresh"]["running"] is True
        assert client.post("/api/refresh").json["refresh"]["running"] is True
    finally:
        refresh.release.set()
    wait_for(lambda: not client.get("/api/refresh").json["refresh"]["running"])
    state = client.get("/api/refresh").json["refresh"]
    assert (state["added"], state["removed"], state["failed"]) == (2, 1, ["boards"])
    assert refresh.runs == 1


def test_no_refresh_at_start_when_not_due(start):
    refresh = FakeRefresh(due=False)
    client = start(replace(demo_stages(delay=0), refresh=refresh))
    wait_for(lambda: not client.get("/api/refresh").json["refresh"]["running"])
    assert refresh.runs == 0


def test_a_catch_up_that_finds_nothing_due_keeps_the_last_report():
    refresh = FakeRefresh(due=True)
    refresh.release.set()
    refresher = Refresher(replace(demo_stages(delay=0), refresh=refresh), lambda: datetime.now(UTC))
    refresher.start_if_due()
    wait_for(lambda: not refresher.state()["running"])
    refresh.due = False
    refresher.start_if_due()
    wait_for(lambda: not refresher.state()["running"])
    assert refresher.state()["added"] == 2
    assert refresh.runs == 1


def test_a_failed_refresh_is_reported_and_can_be_retried(start):
    refresh = FakeRefresh(due=True, error=OSError("offline"))
    refresh.release.set()
    client = start(replace(demo_stages(delay=0), refresh=refresh))
    wait_for(lambda: not client.get("/api/refresh").json["refresh"]["running"])
    assert client.get("/api/refresh").json["refresh"]["failed"] == ["refresh"]
    client.post("/api/refresh")
    wait_for(lambda: refresh.runs == 2)


def test_real_stages_load_without_the_unfinished_parts(tmp_path):
    stages = load_stages(tmp_path / "medici.db")
    assert isinstance(stages, Stages)


@pytest.fixture
def real_refresh(tmp_path, monkeypatch):
    """The real refresh stage, with one offline source that counts its runs."""
    pytest.importorskip("medici.refresh.run")
    from medici.refresh import __main__ as refresh_main

    runs: list[int] = []

    def sources(_conn, _now):
        return {"boards": lambda: runs.append(1) or []}

    monkeypatch.setattr(refresh_main, "real_sources", sources)
    stages = load_stages(tmp_path / "medici.db")
    return stages, sources, runs, tmp_path / "medici.db"


def test_start_up_catch_up_runs_a_missed_refresh(real_refresh):
    stages, _sources, runs, _db = real_refresh
    with stages.connect() as conn:
        done = stages.refresh.run_if_due(conn, now=datetime.now(UTC))
    assert done == {"added": 0, "removed": 0, "failed": []}
    assert runs == [1]


def test_start_up_catch_up_skips_a_run_another_task_just_did(real_refresh):
    from medici.refresh.run import refresh

    stages, sources, runs, _db = real_refresh
    now = datetime.now(UTC)
    with stages.connect() as conn:
        refresh(conn, sources(conn, now), now=now)  # the start-up task got there first
        assert stages.refresh.run_if_due(conn, now=now) is None
    assert runs == [1]


def test_start_up_catch_up_waits_out_a_run_in_progress(real_refresh):
    stages, _sources, runs, db = real_refresh
    with closing(sqlite3.connect(f"{db}.refresh-lock.db")) as other:
        other.execute("BEGIN EXCLUSIVE")  # the start-up task holds the run lock
        with stages.connect() as conn:
            assert stages.refresh.run_if_due(conn, now=datetime.now(UTC)) is None
    assert runs == []


def test_command_prints_the_address():
    proc = subprocess.Popen(
        [sys.executable, "-m", "medici.api", "--demo", "--port", "0"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert "http://127.0.0.1:" in proc.stdout.readline()
    finally:
        proc.terminate()
        proc.communicate(timeout=10)


def test_a_rejected_draft_shows_why_and_logs_nothing(start, capfd):
    def reject(*_args, **_options):
        raise DraftRejected(("names a tool that is not in your facts: Fortran",))

    client = start(replace(demo_stages(delay=0), draft_email=reject))
    listing_id = client.get("/api/listings").json["listings"][0]["id"]
    person = client.post(f"/api/listings/{listing_id}/research").json["people"][0]
    reply = client.post(f"/api/listings/{listing_id}/drafts/email", {"person_id": person["id"]})
    assert reply.status == 422
    assert reply.json["error"]["problems"] == ["names a tool that is not in your facts: Fortran"]
    out, err = capfd.readouterr()
    assert "Fortran" not in out + err


@pytest.mark.parametrize(
    ("message", "where"),
    [
        ('Experience 2, bullet 3: "Kafka" is not in your facts.', ("experience", 1, 2)),
        ('Education 1, degree: "MSc" is not in your facts.', ("education", 0, None)),
        ("Project 4, name: this is empty.", ("projects", 3, None)),
        ('Skill 2: "Cobol" is not in your facts.', ("skills", 1, None)),
        ('Education 1, award 2: "X" is not in your saved facts.', ("education", 0, None)),
        ('Certificate 2: "X" is not in your saved facts.', ("certificates", 1, None)),
        ('Spoken language 1: "X" is not in your saved facts.', ("spoken_languages", 0, None)),
        ("The resume has no education.", (None, None, None)),
    ],
)
def test_warnings_are_placed_by_their_own_words(message, where):
    warning = placed(message)
    assert (warning["section"], warning["index"], warning["bullet"]) == where
    assert warning["message"] in message
