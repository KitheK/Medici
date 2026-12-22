"""Remember when each board was last read, so a long list is spread over several refreshes."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime

from medici.sources.boards.companies import BoardCompany

_DDL = """
CREATE TABLE IF NOT EXISTS board_reads (
    board TEXT NOT NULL,
    slug TEXT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY (board, slug)
)
"""


class BoardSchedule:
    """Boards never read come first, then the ones that have waited longest."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        conn.execute(_DDL)

    def next_batch(self, companies: Iterable[BoardCompany], size: int) -> list[BoardCompany]:
        rows = self._conn.execute("SELECT board, slug, read_at FROM board_reads")
        read = {(board, slug): read_at for board, slug, read_at in rows}
        return sorted(companies, key=lambda c: read.get(_key(c), ""))[:size]

    def mark_read(self, companies: Iterable[BoardCompany], now: datetime) -> None:
        moment = now.astimezone(UTC).isoformat(timespec="seconds")
        with self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO board_reads VALUES (?, ?, ?)",
                [(*_key(company), moment) for company in companies],
            )


def _key(company: BoardCompany) -> tuple[str, str]:
    return company.board, company.slug.lower()
