"""Logging that cannot leak personal data.

Medici logs counts, ids and timings only. This is the second line: every record that passes a
``RedactingFilter`` has its addresses and known names masked, in the message, its arguments and
any exception text, before a handler writes it.

    log = get_logger(__name__)          # a logger whose own records are masked
    install(names=[...])                # mask every record this process makes

A name is masked only if the filter was told about it; an address always is.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable, Iterable
from typing import Any

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MASK_EMAIL = "[email]"
MASK_NAME = "[name]"
UNREADABLE = "[unreadable log message]"
# Name parts shorter than this are left alone: "Li" or "Al" would mask ordinary words.
MIN_PART = 3


def _name_pattern(names: Iterable[str]) -> re.Pattern[str] | None:
    parts: set[str] = set()
    for name in names:
        words = name.split()
        if words:
            parts.add(" ".join(words))
            parts.update(word for word in words if len(word) >= MIN_PART)
    if not parts:
        return None
    # Longest first, so a full name is masked once rather than word by word.
    alternatives = "|".join(re.escape(p) for p in sorted(parts, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)", re.IGNORECASE)


def redact(text: str, names: Iterable[str] = ()) -> str:
    """``text`` with every address and every known name, or part of one, masked."""
    text = EMAIL.sub(MASK_EMAIL, text)
    pattern = _name_pattern(names)
    return pattern.sub(MASK_NAME, text) if pattern else text


class RedactingFilter(logging.Filter):
    """Masks each record it sees. Never drops one: a masked line is still worth having."""

    def __init__(self, names: Iterable[str] = ()) -> None:
        super().__init__()
        self._names: frozenset[str] = frozenset(names)
        self._read_names: Callable[[], Iterable[str]] | None = None
        self._lock = threading.Lock()
        self._reading = threading.local()

    def remember(self, *names: str) -> None:
        """Mask these names too, from now on (for people found while the app runs)."""
        with self._lock:  # replaced, never changed: another thread may be reading the old set
            self._names |= {n for n in names if n}

    def names_from(self, read: Callable[[], Iterable[str]]) -> None:
        """Ask ``read`` for more names at each record. If it fails, the names so far still count."""
        self._read_names = read

    def _learn(self) -> None:
        if self._read_names is None or getattr(self._reading, "now", False):
            return
        self._reading.now = True  # so that a reader that logs does not call itself
        try:
            self.remember(*self._read_names())
        except Exception:  # logging must not stop the work, and the error could hold a name
            pass
        finally:
            self._reading.now = False

    def filter(self, record: logging.LogRecord) -> bool:
        self._learn()
        try:
            message = record.getMessage()
        except Exception:  # Python would print the arguments, unmasked, in its own report
            message = UNREADABLE
        record.msg = redact(message, self._names)
        record.args = None
        if record.exc_info:
            text = logging.Formatter().formatException(record.exc_info)
            record.exc_text = redact(text, self._names)
            record.exc_info = None
        if record.stack_info:
            record.stack_info = redact(record.stack_info, self._names)
        return True


def get_logger(name: str, *, names: Iterable[str] = ()) -> logging.Logger:
    """A logger whose own records are masked. Adds its filter once, however often it is asked."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, RedactingFilter) for f in logger.filters):
        logger.addFilter(RedactingFilter(names))
    else:
        next(f for f in logger.filters if isinstance(f, RedactingFilter)).remember(*names)
    return logger


def install(
    *, names: Iterable[str] = (), handler: logging.Handler | None = None
) -> RedactingFilter:
    """Mask every record ``handler`` writes, or every record made when none is given.

    With no handler, records are masked as they are made. A filter on the root handlers would miss
    most of them: a new process has no handlers, Python then writes warnings through one of its
    own, and a library can add another at any time.
    """
    filt = RedactingFilter(names)
    if handler is not None:
        handler.addFilter(filt)
        return filt
    make = logging.getLogRecordFactory()

    def masked(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = make(*args, **kwargs)
        filt.filter(record)
        return record

    logging.setLogRecordFactory(masked)
    return filt
