"""Request rate limiting: 1 request per second to a host, or to a whole site."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable

DEFAULT_INTERVAL = 1.0


class RateLimiter:
    """Threads may share one: each takes the next free moment, then waits for it."""

    def __init__(
        self,
        *,
        interval: float = DEFAULT_INTERVAL,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
        key: Callable[[str], str] = str,
    ) -> None:
        self._interval = interval
        self._clock = clock or time.monotonic
        self._sleep = sleep or time.sleep
        self._key = key  # hosts with the same key count as one
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, host: str) -> None:
        """Block until another request to this host is allowed."""
        name = self._key(host)
        with self._lock:
            now = self._clock()
            prev = self._last.get(name)
            turn = now if prev is None else max(now, prev + self._interval)
            self._last[name] = turn
        if turn > now:
            self._sleep(turn - now)
            with self._lock:
                if self._last.get(name) == turn:  # nobody took a later one meanwhile
                    self._last[name] = self._clock()  # it may have woken late


def site_key(host: str) -> str:
    """The last two parts of a name, which "www." and all customers of a hiring service share."""
    name = host.lower().partition(":")[0]
    return name if re.fullmatch(r"[\d.]+", name) else ".".join(name.split(".")[-2:])


# Pages of companies and postings are read by research, the refresh and the logos, which may run at
# the same moment. They count together.
PROGRAM = RateLimiter(key=site_key)


def limiter_for(
    clock: Callable[[], float] | None, sleep: Callable[[float], None] | None
) -> RateLimiter:
    """The limit that the whole program shares, or one of its own for a test with its own time."""
    if clock is None and sleep is None:
        return PROGRAM
    return RateLimiter(clock=clock, sleep=sleep, key=site_key)
