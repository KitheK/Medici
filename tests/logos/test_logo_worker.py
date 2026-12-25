"""One background worker fetches logos; whoever asks for one never waits."""

from __future__ import annotations

import threading
import time

import pytest

from medici.logos.folder import Folder, file_name
from medici.logos.source import Gone, NoLogo, NotReady, Stopped
from medici.logos.worker import MAX_WAITING, TIDY_EVERY, Logos

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40


class Source:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []
        self.answer: bytes | Exception = PNG

    def find(self, company, key, *, still_listed):
        if not still_listed():
            raise Gone
        self.asked.append((company, key))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class World:
    def __init__(self, tmp_path) -> None:
        self.folder = Folder(tmp_path / "logos")
        self.source = Source()
        self.live = {1: "Brightloom", 2: "Oakmoss", 3: "brightloom"}
        self.key = "sk_invented_000001"
        self.now = 1000.0
        self.logos = self.build(start=False)

    def build(self, **options) -> Logos:
        return Logos(
            self.folder,
            company_of=self.live.get,
            companies=lambda: list(self.live.values()),
            key=lambda: self.key,
            source=self.source,
            clock=lambda: self.now,
            **options,
        )

    def ask(self, listing_id=1):
        return self.logos.get(listing_id, self.live[listing_id])

    def work(self) -> None:
        while self.logos.waiting:
            self.logos.step()


@pytest.fixture
def world(tmp_path) -> World:
    return World(tmp_path)


def test_the_first_question_finds_nothing_and_a_later_one_finds_the_logo(world):
    assert world.ask() is None
    assert world.source.asked == []
    world.work()
    assert world.ask() == ("image/png", PNG)
    assert world.source.asked == [("Brightloom", world.key)]


def test_asking_never_waits_for_logo_dev(world):
    held, asked = threading.Event(), threading.Event()

    def slow(company, key, *, still_listed):
        asked.set()
        held.wait(20)
        return PNG

    world.source.find = slow
    logos = world.build()
    try:
        assert logos.get(1, "Brightloom") is None
        assert asked.wait(10)
        started = time.monotonic()
        assert logos.get(1, "Brightloom") is None
        assert logos.get(2, "Oakmoss") is None
        assert time.monotonic() - started < 5
    finally:
        held.set()
    deadline = time.monotonic() + 10
    while logos.get(1, "Brightloom") is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert logos.get(1, "Brightloom") == ("image/png", PNG)


def test_one_company_is_looked_up_once_however_many_roles_it_has(world):
    for listing_id in (1, 3, 1):
        world.ask(listing_id)
    world.work()
    assert len(world.source.asked) == 1
    assert world.ask(3) == ("image/png", PNG)


def test_a_failure_is_remembered_for_a_while(world):
    world.source.answer = NoLogo(3600)
    world.ask()
    world.work()
    world.ask()
    world.work()
    assert len(world.source.asked) == 1
    world.now += 3601
    world.ask()
    world.work()
    assert len(world.source.asked) == 2


def test_a_logo_being_prepared_is_asked_for_once_more_then_left(world):
    world.source.answer = NotReady()
    for seconds in (61, 61, 61):
        world.ask()
        world.work()
        world.now += seconds
    assert len(world.source.asked) == 2


def test_a_refused_key_is_not_tried_again_until_it_changes(world):
    world.source.answer = Stopped(float("inf"))
    world.ask(1)
    world.ask(2)
    world.work()
    world.now += 10_000_000
    world.ask(2)
    world.work()
    assert len(world.source.asked) == 1
    world.key, world.source.answer = "sk_invented_000002", PNG
    world.ask(1)
    world.work()
    assert world.source.asked[-1] == ("Brightloom", "sk_invented_000002")
    assert world.ask(1) is not None


def test_a_pause_ends_and_the_company_that_caused_it_waits_longer(world):
    world.source.answer = Stopped(60)
    world.ask(1)
    world.work()
    world.source.answer = PNG
    world.ask(2)
    world.work()
    assert len(world.source.asked) == 1
    world.now += 61
    world.ask(1)
    world.ask(2)
    world.work()
    assert [company for company, _key in world.source.asked] == ["Brightloom", "Oakmoss"]


def test_a_logo_saved_while_the_page_was_asking_is_not_paid_for_again(world):
    kept, read = [], world.folder.read

    def slow_read(name):
        image = read(name)
        if not kept:  # the page looks just before the worker saves it, and queues it just after
            kept.append(name)
            world.folder.write(name, PNG)
        return image

    world.folder.read = slow_read
    assert world.ask() is None
    world.work()
    assert world.source.asked == []


def test_without_a_key_nothing_is_asked_or_shown(world):
    world.ask()
    world.key = ""
    world.work()  # it was removed after the question
    assert world.source.asked == []
    world.folder.write(file_name("Brightloom"), PNG)
    assert world.ask() is None
    assert not world.logos.waiting


def test_a_role_that_is_gone_is_never_asked_about(world):
    world.ask(2)
    del world.live[2]
    world.work()
    assert world.source.asked == []
    assert not world.folder.exists()


def test_the_queue_is_bounded(world):
    for number in range(MAX_WAITING + 20):
        world.live[100 + number] = f"Company {number}"
        world.ask(100 + number)
    assert world.logos.waiting == MAX_WAITING


def test_a_logo_goes_with_the_last_listing_of_its_company(world):
    world.folder.write(file_name("Brightloom"), PNG)
    world.folder.write(file_name("Oakmoss"), PNG)
    del world.live[2], world.live[1]  # listing 3 is the same company as listing 1
    world.logos.step(wait=0)
    assert world.folder.read(file_name("Brightloom"))
    assert world.folder.read(file_name("Oakmoss")) is None
    del world.live[3]
    world.logos.step(wait=0)
    assert world.folder.read(file_name("Brightloom"))  # not looked at again yet
    world.now += TIDY_EVERY + 1
    world.logos.step(wait=0)
    assert world.folder.read(file_name("Brightloom")) is None


def test_files_are_tidied_even_after_the_key_is_removed(world):
    world.folder.write(file_name("Long Gone"), PNG)
    world.key = ""
    world.logos = world.build()
    world.ask()
    deadline = time.monotonic() + 10
    while world.folder.read(file_name("Long Gone")) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert world.folder.read(file_name("Long Gone")) is None


def test_nothing_is_deleted_when_the_listings_cannot_be_read(world):
    world.folder.write(file_name("Brightloom"), PNG)

    def broken():
        raise OSError("the database is busy")

    world.logos._companies = broken
    world.logos.step(wait=0)
    assert world.folder.read(file_name("Brightloom"))


def test_an_unexpected_failure_says_nothing_and_does_not_stop_the_worker(world, capfd, caplog):
    world.source.answer = RuntimeError(f"Brightloom {world.key}")
    world.ask(1)
    world.work()
    world.source.answer = PNG
    world.now += 100
    world.ask(2)
    world.work()
    assert world.ask(2) is not None
    out = "".join(capfd.readouterr()) + caplog.text
    assert "Brightloom" not in out and world.key not in out


def test_deleting_every_logo_also_stops_those_on_their_way(world):
    world.ask(1)
    world.work()
    world.ask(2)  # waiting
    assert world.logos.clear() == 0
    assert world.logos.waiting == 0
    assert list(world.folder._directory.iterdir()) == []

    find = world.source.find

    def deleted_meanwhile(*args, **options):
        image = find(*args, **options)
        world.logos.clear()
        return image

    world.source.find = deleted_meanwhile
    world.ask(1)
    world.work()
    assert list(world.folder._directory.iterdir()) == []

    world.source.find = find
    world.ask(1)
    world.work()
    assert world.ask(1) == ("image/png", PNG)
