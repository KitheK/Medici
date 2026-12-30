"""Hand out the logos kept here at once, and fetch missing ones in the background.

The page asks for a logo for each role it shows, so a question must never wait for a company's
site. It answers "looking" and puts the company in a short queue; the page asks again a little
later. What was found, or that nothing was, is noted beside the logos, so it is asked only once.
"""

from __future__ import annotations

import json
import math
import queue
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from medici.logos.board import board_page
from medici.logos.domains import Site, site_of, sites_for, well_known
from medici.logos.folder import Folder, built_in, clean_name, logo_name, note_name
from medici.logos.images import image_type, sharpness
from medici.logos.source import LARGE, Gone, Later, NoLogo, Sites

WORKER_NAME = "medici-logos"  # the thread
MAX_WAITING = 100
WORKERS = 6  # sites read at the same time, each by one of them
HOUR = 3600.0
NONE_FOR = 7 * 24 * HOUR


@dataclass(frozen=True, slots=True)
class Role:
    """What a live listing says about its company."""

    company: str
    link: str
    domain: str | None  # the web address found in a pasted posting, if any
    text: str | None = None  # its description


class Logos:
    """``role_of`` gives a live listing's company, or None once the listing is gone."""

    def __init__(
        self,
        folder: Folder,
        *,
        role_of: Callable[[int], Role | None],
        source: Sites | None = None,
        clock: Callable[[], float] = time.time,
        start: bool = True,
    ) -> None:
        self._folder = folder
        self._role_of = role_of
        self._source = source or Sites()
        self._clock = clock
        self._may_start = start
        self._lock = threading.Lock()
        self._queue: queue.Queue[tuple[int, str]] = queue.Queue(MAX_WAITING)
        self._names: set[str] = set()  # what is in the queue, or being looked up
        self._leave_until: dict[str, float] = {}
        self._cleared = 0  # how many times everything was deleted

    @property
    def waiting(self) -> int:
        return len(self._names)

    def get(self, listing_id: int, role: Role) -> tuple[str | None, bool]:
        """The domain whose logo is kept here, and whether one is being looked for. Never waits."""
        name = note_name(role.company)
        if not name:
            return None, False
        known = well_known(clean_name(role.company))
        if known and built_in(known) and not board_page(role.link):
            return known, False
        note = self._note(name)
        domain = note.get("domain")
        kept = self.kept(domain) if domain else None
        if kept and ("size" in note or not _small(kept[1])):
            return domain, False
        # Without a logo, or with a small one of an earlier version, which did not note its size.
        shown = domain if kept else None
        sites = _sites(role)
        if not self._may_ask(name, note, sites):
            return shown, name in self._names
        self._start()
        with self._lock:
            # The worker may have finished since the note was read: then there is nothing to queue.
            if name not in self._names and self._note(name) == note:
                try:
                    self._queue.put_nowait((listing_id, name))
                    self._names.add(name)
                except queue.Full:
                    pass  # the page asks again
            return shown, True

    def kept(self, domain: object) -> tuple[str, bytes] | None:
        """The logo of this domain and its type, if it is here. Asks nobody."""
        own = site_of(domain)
        ready = built_in(own) if own else None
        if ready:
            return image_type(ready) or "", ready
        return self._folder.read(logo_name(own)) if own else None

    def clear(self) -> int:
        """Delete every logo here, and never save one that is being fetched now.

        Returns how many files could not be deleted.
        """
        with self._lock:
            self._cleared += 1
            self._leave_until.clear()
            while not self._queue.empty():
                try:
                    self._names.discard(self._queue.get_nowait()[1])
                except queue.Empty:  # the worker took it first
                    break
            return self._folder.clear()

    def tidy(self) -> None:
        """Delete logos that no note names: those of the old service, or left by a crash."""
        with self._lock:
            notes = [self._note(name) for name in self._folder.names(".site")]
            self._folder.drop_logos_but({logo_name(n["domain"]) for n in notes if n.get("domain")})

    def _start(self) -> None:
        with self._lock:
            if self._may_start:
                self._may_start = False
                threading.Thread(target=self._run, name=WORKER_NAME, daemon=True).start()

    def _run(self) -> None:
        try:
            self.tidy()
        except OSError:
            pass  # a file is in use: it is tried again when Medici next starts
        for _ in range(WORKERS - 1):
            threading.Thread(target=self._work, name=WORKER_NAME, daemon=True).start()
        self._work()

    def _work(self) -> None:
        while True:
            self.step()

    def step(self) -> None:
        """Do one thing: the worker's loop, also used by tests."""
        listing_id, name = self._queue.get()
        try:
            self._look_up(listing_id, name)
        except Exception:
            # Say nothing: the message could hold a company's name. The letters stay.
            self._leave(name)
        finally:
            with self._lock:
                self._names.discard(name)

    def _look_up(self, listing_id: int, name: str) -> None:
        cleared, role = self._cleared, self._role_of(listing_id)
        if role is None or note_name(role.company) != name:
            return
        sites = _sites(role)
        note: dict[str, Any] = {"at": self._clock(), "tried": [site.domain for site in sites]}
        image = None
        before = self._note(name)
        old = self.kept(before.get("domain"))
        try:
            note["domain"], image = self._source.find(
                clean_name(role.company),
                sites,
                still_listed=lambda: self._role_of(listing_id) is not None,
            )
        except Gone:
            return
        except Later:
            self._leave(name)
            return
        except NoLogo:
            # Another role of the company may have led to other sites, which have answered too.
            if (
                isinstance(before.get("at"), int | float)
                and self._clock() - before["at"] <= NONE_FOR
            ):
                note["at"] = before["at"]
                note["tried"] += [d for d in _texts(before.get("tried")) if d not in note["tried"]]
        # On the same site, or a guessed one, only a larger logo replaces the old. The site that the
        # employer's own board names is believed in any case: the old one may be another company's.
        other = image is not None and note["domain"] != before.get("domain")
        if old and not (other and board_page(role.link)) and not _larger(image, old[1]):
            note["domain"], image = before["domain"], None  # the one that is here stays
            note["size"] = sharpness(old[1])
        elif image is not None:
            note["size"] = sharpness(image)
        with self._lock:
            if cleared != self._cleared:
                return
            if image is not None:
                self._folder.write(logo_name(note["domain"]), image)
            self._folder.write(name, json.dumps(note).encode())

    def _note(self, name: str) -> dict[str, Any]:
        """What is known about a company, or {} when nothing is, or the file is damaged."""
        try:
            note = json.loads(self._folder.read_note(name) or b"{}")
        except (ValueError, RecursionError):
            return {}
        if not isinstance(note, dict):
            return {}
        domain = note.get("domain")
        return note if domain is None or site_of(domain) == domain else {}

    def _may_ask(self, name: str, note: dict[str, Any], sites: Sequence[Site]) -> bool:
        if not sites or self._clock() < self._leave_until.get(name, -math.inf):
            return False
        at, tried = note.get("at"), note.get("tried")
        if note.get("domain") or not isinstance(at, int | float) or not isinstance(tried, list):
            return True  # nothing is known, or the logo's file is gone
        # A role may link to the company's own site where the last one did not.
        return self._clock() - at > NONE_FOR or any(site.domain not in tried for site in sites)

    def _leave(self, name: str) -> None:
        with self._lock:
            self._leave_until[name] = self._clock() + HOUR


def _small(image: bytes) -> bool:
    pixels = sharpness(image)
    return pixels is not None and pixels < LARGE


def _larger(new: bytes | None, old: bytes) -> bool:
    """A drawing is larger than any picture."""
    if new is None or not _small(old):
        return False
    return (sharpness(new) or LARGE) > (sharpness(old) or 0)


def _texts(value: Any) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _sites(role: Role) -> list[Site]:
    return sites_for(clean_name(role.company), role.link, role.domain, role.text)
