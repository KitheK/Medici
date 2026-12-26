"""Open the user's own database, the one the web app uses at the same time."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

from medici.listings.store import init_listings
from medici.store.db import connect, init_schema

OpenDatabase = Callable[[], AbstractContextManager[sqlite3.Connection]]


def database_at(path: Path) -> OpenDatabase:
    """A new connection for each use. The tables are made the first time."""
    ready = threading.Event()
    lock = threading.Lock()

    @contextmanager
    def open_database() -> Iterator[sqlite3.Connection]:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = connect(path)
        try:
            with lock:
                if not ready.is_set():
                    init_schema(conn)
                    init_listings(conn)
                    ready.set()
            yield conn
        finally:
            conn.close()

    return open_database
