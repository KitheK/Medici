"""Hand out the logos kept here at once, and fetch missing ones one by one in the background.

The page asks for a logo for each role it shows, so a question must never wait for Logo.dev. It
answers "none" and puts the company in a short queue; the page asks again a little later.
"""

from __future__ import annotations

import math
import queue
import threading
import time
from collections.abc import Callable, Iterable

from medici.logos.folder import Folder, clean_name, file_name
from medici.logos.source import DAY, HOUR, MINUTE, Gone, LogoDev, NoLogo, NotReady, Stopped

WORKER_NAME = "medici-logos"  # the thread
MAX_WAITING = 100
TIDY_EVERY = HOUR


class Logos:
    """``company_of`` gives a live listing's company, or None once the listing is gone.

    ``companies`` gives the company of every live listing, and ``key`` the key to use now, or "".
    """

    def __init__(
        self,
        folder: Folder,
        *,
        company_of: Callable[[int], str | None],
        companies: Callable[[], Iterable[str]],
        key: Callable[[], str],
        source: LogoDev | None = None,
        clock: Callable[[], float] = time.monotonic,
        start: bool = True,
    ) -> None:
        self._folder = folder
        self._company_of = company_of
        self._companies = companies
        self._key = key
        self._source = source or LogoDev()
        self._clock = clock
        self._may_start = start
        self._lock = threading.Lock()
        self._queue: queue.Queue[tuple[int, str]] = queue.Queue(MAX_WAITING)
        self._names: set[str] = set()  # what is in the queue, or being looked up
        self._leave_until: dict[str, float] = {}
        self._preparing: set[str] = set()
        self._stopped_until = -math.inf
        self._last_key = ""
        self._next_tidy = -math.inf
        self._cleared = 0  # how many times everything was deleted

    @property
    def waiting(self) -> int:
        return len(self._names)

    def get(self, listing_id: int, company: str) -> tuple[str, bytes] | None:
        """The logo and its type if it is here. If not, it may be later. Never waits."""
        name, key = file_name(company), self._key()
        if key or self._folder.exists():  # without a key there may still be old files to delete
            self._start()
        if not name or not key:
            return None
        image = self._folder.read(name)
        if image is None and self._may_ask(name, key):
            with self._lock:
                if name not in self._names:
                    try:
                        self._queue.put_nowait((listing_id, name))
                        self._names.add(name)
                    except queue.Full:
                        pass  # the page asks again
        return image

    def clear(self) -> int:
        """Delete every logo here, and never save one that is being fetched now.

        Returns how many could not be deleted.
        """
        with self._lock:
            self._cleared += 1
            while not self._queue.empty():
                try:
                    self._names.discard(self._queue.get_nowait()[1])
                except queue.Empty:  # the worker took it first
                    break
            return self._folder.clear()

    def _start(self) -> None:
        with self._lock:
            if self._may_start:
                self._may_start = False
                threading.Thread(target=self._run, name=WORKER_NAME, daemon=True).start()

    def _run(self) -> None:
        while True:
            self.step()

    def step(self, wait: float = TIDY_EVERY) -> None:
        """Do one thing: the worker's loop, also used by tests."""
        self._tidy()
        try:
            listing_id, name = self._queue.get(timeout=wait)
        except queue.Empty:
            return
        try:
            self._look_up(listing_id, name)
        except Exception:
            # Say nothing: the message could hold a company's name. The letters stay.
            self._leave(name, HOUR)
        finally:
            with self._lock:
                self._names.discard(name)

    def _may_ask(self, name: str, key: str) -> bool:
        with self._lock:
            if key != self._last_key:  # what the old key was told says nothing about this one
                self._last_key = key
                self._leave_until.clear()
                self._preparing.clear()
                self._stopped_until = -math.inf
            now = self._clock()
            return now >= max(self._stopped_until, self._leave_until.get(name, -math.inf))

    def _leave(self, name: str, seconds: float) -> None:
        with self._lock:
            self._leave_until[name] = self._clock() + seconds

    def _look_up(self, listing_id: int, name: str) -> None:
        cleared, key = self._cleared, self._key()
        company = self._company_of(listing_id)
        if not key or company is None or file_name(company) != name or not self._may_ask(name, key):
            return
        if self._folder.read(name) is not None:  # saved while the page was asking: paid for once
            return
        try:
            image = self._source.find(
                clean_name(company),
                key,
                still_listed=lambda: self._company_of(listing_id) is not None,
            )
        except Gone:
            return
        except NotReady:
            # Ask once more. After that Logo.dev has settled it, or this is not worth more tries.
            self._leave(name, DAY if name in self._preparing else MINUTE)
            self._preparing.add(name)
        except NoLogo as none:
            self._leave(name, none.seconds)
        except Stopped as stopped:
            with self._lock:
                self._stopped_until = self._clock() + stopped.seconds
            # If it was this company's fault, the others must not wait behind it again.
            self._leave(name, 10 * MINUTE)
        else:
            with self._lock:
                if cleared == self._cleared:
                    self._folder.write(name, image)

    def _tidy(self) -> None:
        """Delete the logos of companies that no live listing names, once an hour."""
        now = self._clock()
        if now < self._next_tidy:
            return
        self._next_tidy = now + TIDY_EVERY
        try:
            if self._folder.exists():
                live = {file_name(company) for company in self._companies()}
                self._folder.keep_only({name for name in live if name})
        except Exception:
            pass  # the listings could not be read, or a file is in use: try again in an hour
        with self._lock:
            self._leave_until = {n: at for n, at in self._leave_until.items() if at > now}
