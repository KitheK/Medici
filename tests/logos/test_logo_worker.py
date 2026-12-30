"""One background worker fetches logos; whoever asks for one never waits (E15-11)."""

from __future__ import annotations

import json
import threading
import time

import pytest

from medici.logos.domains import KNOWN
from medici.logos.folder import BUILT_IN, Folder, built_in
from medici.logos.images import image_size, image_type
from medici.logos.source import Gone, Later, NoLogo
from medici.logos.worker import HOUR, MAX_WAITING, NONE_FOR, Logos, Role
from tests.logos.test_logo_source import SVG, png

PNG = png(180)


class Source:
    def __init__(self) -> None:
        self.asked: list[tuple[str, list[str]]] = []
        self.answer: bytes | Exception = PNG

    def find(self, company, sites, *, still_listed):
        if not still_listed():
            raise Gone
        self.asked.append((company, [site.domain for site in sites]))
        if isinstance(self.answer, Exception):
            raise self.answer
        return sites[0].domain, self.answer


class World:
    def __init__(self, tmp_path) -> None:
        self.folder = Folder(tmp_path / "logos")
        self.source = Source()
        lever = "https://x.wd3.myworkdayjobs.com/1"
        self.live = {
            1: Role("Brightloom", "https://brightloom.example/jobs/1", None),
            2: Role("Oakmoss", lever, None),
            3: Role("brightloom", "https://brightloom.example/jobs/3", None),
        }
        self.now = 1_800_000_000.0
        self.logos = self.build(start=False)

    def build(self, **options) -> Logos:
        return Logos(
            self.folder,
            role_of=self.live.get,
            source=self.source,
            clock=lambda: self.now,
            **options,
        )

    def ask(self, listing_id=1):
        return self.logos.get(listing_id, self.live[listing_id])

    def work(self) -> None:
        while self.logos.waiting:
            self.logos.step()

    def files(self) -> list[str]:
        folder = self.folder._directory
        return sorted(path.suffix for path in folder.iterdir()) if folder.exists() else []


@pytest.fixture
def world(tmp_path) -> World:
    return World(tmp_path)


def test_the_first_question_says_it_is_looking_and_a_later_one_gives_the_domain(world):
    assert world.ask() == (None, True)
    assert world.source.asked == []
    world.work()
    assert world.ask() == ("brightloom.example", False)
    assert world.logos.kept("brightloom.example") == ("image/png", PNG)


def test_a_logo_is_fetched_once_and_kept_for_good(world):
    world.ask()
    world.work()
    world.now += 400 * 24 * HOUR
    world.logos = world.build(start=False)  # Medici was started again
    del world.live[3]
    assert world.ask() == ("brightloom.example", False)
    assert len(world.source.asked) == 1


def test_a_logo_that_arrives_while_someone_asks_is_not_fetched_again(world, monkeypatch):
    world.ask()
    read = world.folder.read_note

    def then_the_worker_finishes(name):
        before = read(name)
        monkeypatch.setattr(world.folder, "read_note", read)
        world.work()
        return before

    monkeypatch.setattr(world.folder, "read_note", then_the_worker_finishes)
    assert world.ask() == (None, True)  # the page asks again, and then has it
    assert world.logos.waiting == 0
    assert world.ask() == ("brightloom.example", False)
    assert len(world.source.asked) == 1


def test_two_roles_of_one_company_are_one_question(world):
    for listing_id in (1, 3, 1):
        world.ask(listing_id)
    world.work()
    assert len(world.source.asked) == 1
    assert world.ask(3) == ("brightloom.example", False)


def test_finding_none_is_remembered_for_seven_days_also_after_a_restart(world):
    world.source.answer = NoLogo()
    world.ask()
    world.work()
    world.logos = world.build(start=False)
    assert world.ask() == (None, False)
    world.now += NONE_FOR - 1
    assert world.ask() == (None, False)
    world.now += 2
    assert world.ask() == (None, True)
    world.work()
    assert len(world.source.asked) == 2
    assert NONE_FOR == 7 * 24 * HOUR


def test_a_new_address_for_the_company_is_tried_at_once(world):
    world.source.answer = NoLogo()
    world.ask(2)  # only a hiring site
    world.work()
    world.live[4] = Role("Oakmoss", "https://careers.oakmoss.example/4", None)
    world.source.answer = PNG
    assert world.ask(4) == (None, True)
    world.work()
    assert world.ask(2) == ("oakmoss.example", False)


def test_two_roles_that_link_to_different_sites_do_not_undo_each_others_answer(world):
    world.source.answer = NoLogo()
    world.live[7] = Role("Oakmoss", "https://one.example/7", None)
    world.live[8] = Role("Oakmoss", "https://two.example/8", None)
    for listing_id in (7, 8, 7, 8):
        world.ask(listing_id)
        world.work()
    assert len(world.source.asked) == 2


def test_a_site_that_could_not_be_reached_is_tried_again_in_an_hour(world):
    world.source.answer = Later()
    world.ask()
    world.work()
    assert world.ask() == (None, False) and world.files() == []
    world.now += HOUR + 1
    world.source.answer = PNG
    assert world.ask() == (None, True)
    world.work()
    assert world.ask()[0] == "brightloom.example"


def kept_before(world, data: bytes) -> None:
    """A logo that an earlier version found: its note does not say how large it is."""
    world.source.answer = data
    world.ask()
    world.work()
    (note,) = world.folder._directory.glob("*.site")
    before = json.loads(note.read_text())
    del before["size"]
    note.write_text(json.dumps(before))
    world.source.asked.clear()


def test_a_small_logo_of_an_earlier_version_is_looked_up_again_once(world):
    kept_before(world, png(48))
    world.source.answer = png(180)
    assert world.ask() == ("brightloom.example", True)  # the old one is shown meanwhile
    world.work()
    assert world.ask() == ("brightloom.example", False)
    assert world.logos.kept("brightloom.example") == ("image/png", png(180))
    assert len(world.source.asked) == 1


@pytest.mark.parametrize("answer", [NoLogo(), png(32), png(48)])
def test_a_second_look_that_finds_nothing_larger_keeps_the_logo_and_is_the_last(world, answer):
    kept_before(world, png(48))
    world.source.answer = answer
    world.ask()
    world.work()
    world.logos = world.build(start=False)
    assert world.ask() == ("brightloom.example", False)
    assert world.logos.kept("brightloom.example")[1] == png(48)
    assert len(world.source.asked) == 1


LEVER = "https://jobs.lever.co/brightloom/1"


@pytest.mark.parametrize(
    ("link", "found", "domain"),
    [
        ("", png(32), "brightloom.example"),  # a guess may answer while the right site is down
        ("", png(180), "other.example"),
        (LEVER, png(32), "other.example"),  # the employer's own word, whatever the size
    ],
)
def test_a_second_look_that_leads_to_another_site(world, link, found, domain):
    kept_before(world, png(48))
    world.live[1] = Role("Brightloom", link, None)
    world.source.find = lambda *_args, **_options: ("other.example", found)
    world.ask()
    world.work()
    assert world.ask() == (domain, False)


@pytest.mark.parametrize("name", ["Bank of Montreal", "BMO", "BMO Financial Group"])
def test_a_built_in_logo_is_there_at_once_and_nobody_is_asked(world, name):
    world.live[7] = Role(name, "https://bmo.wd3.myworkdayjobs.com/Campus/job/1", None)
    assert world.ask(7) == ("bmo.com", False)
    assert world.logos.waiting == 0 and world.files() == []
    kind, image = world.logos.kept("bmo.com")
    assert kind == "image/jpeg" and image_size(image) == (95, 95)
    world.logos.clear()  # it is part of Medici, not of what is kept here
    assert world.ask(7) == ("bmo.com", False)


def test_another_employer_of_that_name_does_not_get_the_built_in_logo(world):
    world.live[7] = Role("BMO", "https://jobs.lever.co/bmo-roofing/1", None)
    assert world.ask(7) == (None, True)


def test_every_built_in_logo_belongs_to_a_well_known_company():
    assert BUILT_IN and set(BUILT_IN) <= set(KNOWN.values())
    for domain in BUILT_IN:
        assert image_type(built_in(domain))
    assert built_in("oakmoss.example") is None


def test_a_second_look_that_could_not_be_made_is_tried_later(world):
    kept_before(world, png(48))
    world.source.answer = Later()
    world.ask()
    world.work()
    assert world.ask() == ("brightloom.example", False)
    world.now += HOUR + 1
    assert world.ask() == ("brightloom.example", True)


@pytest.mark.parametrize("sharp", [png(128), SVG])
def test_a_sharp_logo_of_an_earlier_version_is_left_as_it_is(world, sharp):
    kept_before(world, sharp)
    assert world.ask() == ("brightloom.example", False)
    assert world.source.asked == []


def test_a_company_with_no_address_to_try_asks_nobody(world):
    world.live[5] = Role("木の会社", "https://x.wd3.myworkdayjobs.com/1", None)
    assert world.ask(5) == (None, False)
    assert world.logos.waiting == 0


def test_a_role_that_is_gone_is_never_asked_about(world):
    world.ask(2)
    del world.live[2]
    world.work()
    assert world.source.asked == [] and world.files() == []


def test_asking_never_waits_for_a_site(world):
    held, asked = threading.Event(), threading.Event()

    def slow(company, sites, *, still_listed):
        asked.set()
        held.wait(20)
        return sites[0].domain, PNG

    world.source.find = slow
    logos = world.build()
    role = world.live[1]
    try:
        assert logos.get(1, role) == (None, True)
        assert asked.wait(10)
        started = time.monotonic()
        assert logos.get(1, role) == (None, True)
        assert logos.get(2, world.live[2]) == (None, True)
        assert time.monotonic() - started < 5
    finally:
        held.set()
    deadline = time.monotonic() + 10
    while logos.get(1, role)[0] is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert logos.get(1, role)[0] == "brightloom.example"


def test_several_sites_are_read_at_the_same_time(world):
    together = threading.Barrier(3, timeout=10)

    def find(company, sites, *, still_listed):
        together.wait()
        return sites[0].domain, PNG

    world.source.find = find
    logos = world.build()
    names = ("Fernhill", "Saltmarsh", "Pinegrove")
    for number, name in enumerate(names, start=20):
        world.live[number] = Role(name, "", None)
        logos.get(number, world.live[number])
    deadline = time.monotonic() + 10
    while logos.waiting and time.monotonic() < deadline:
        time.sleep(0.01)
    assert [logos.get(n, world.live[n])[0] for n in (20, 21, 22)] == [
        f"{name.lower()}.com" for name in names
    ]


def test_an_address_in_the_description_is_tried(world):
    world.live[9] = Role("Oakmoss", "", None, "See https://oakmoss.example")
    world.ask(9)
    world.work()
    assert world.source.asked[0][1][0] == "oakmoss.example"


def test_the_queue_is_bounded(world):
    for number in range(100, 100 + MAX_WAITING + 20):
        world.live[number] = Role(f"Company{number}", "", None)
        world.ask(number)
    assert world.logos.waiting == MAX_WAITING


@pytest.mark.privacy
def test_an_unexpected_failure_says_nothing_and_does_not_stop_the_worker(world, capfd, caplog):
    world.source.answer = RuntimeError("Brightloom brightloom.example")
    world.ask(1)
    world.work()
    world.source.answer = PNG
    world.ask(2)
    world.work()
    assert world.ask(2)[0] == "oakmoss.com"
    assert "rightloom" not in "".join(capfd.readouterr()) + caplog.text


@pytest.mark.privacy
def test_deleting_every_logo_also_stops_those_on_their_way(world):
    world.ask(1)
    world.work()
    world.source.answer = NoLogo()
    world.ask(2)
    world.work()
    assert world.files() == [".logo", ".site", ".site"]
    world.source.answer = PNG
    world.live[6] = Role("Fernhill", "https://fernhill.example/1", None)
    world.ask(6)  # waiting
    assert world.logos.clear() == 0
    assert world.logos.waiting == 0 and world.files() == []

    find = world.source.find

    def deleted_meanwhile(*args, **options):
        found = find(*args, **options)
        world.logos.clear()
        return found

    world.source.find = deleted_meanwhile
    world.ask(1)
    world.work()
    assert world.files() == []


def test_logos_of_the_old_service_are_cleared_away_when_the_worker_starts(world, tmp_path):
    world.ask()
    world.work()
    (tmp_path / "logos" / ("a" * 64 + ".logo")).write_bytes(PNG)  # named after a company
    (tmp_path / "logos" / "holiday.png").write_bytes(PNG)
    world.logos.tidy()
    assert world.files() == [".logo", ".png", ".site"]
    assert world.ask()[0] == "brightloom.example"


@pytest.mark.parametrize("damaged", [b"", b"[]", b"{", b'{"domain": 5}', b'{"domain": "../x"}'])
def test_a_damaged_note_is_as_good_as_none(world, damaged):
    world.ask()
    world.work()
    (note,) = world.folder._directory.glob("*.site")
    note.write_bytes(damaged)
    assert world.ask() == (None, True)
