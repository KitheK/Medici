"""Opt-out table: HMAC of identifier only, never the raw value.

Callers must canonicalise identifiers (emails, URLs) before hashing or suppression
checks. This module only applies ``strip()`` and case-folding (``lower()``) on the
string it receives; it does not parse or normalise email domains or URL schemes.
"""

from __future__ import annotations

import hashlib
import hmac
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime

from medici.settings import keys
from medici.store.secret_source import SecretError, read_secret

SUPPRESSION_KEY_ENV = "MEDICI_SUPPRESSION_KEY"
MIN_SUPPRESSION_KEY_BYTES = 32


def suppression_key_from_env() -> bytes:
    """The key from MEDICI_SUPPRESSION_KEY, or from the file MEDICI_SUPPRESSION_KEY_FILE names,
    or else the one stored on this computer.

    Raises RuntimeError when it is missing or shorter than 32 bytes; there is no default.
    """
    if not keys.in_terminal(keys.OPT_OUTS):
        try:
            stored = keys.stored(keys.OPT_OUTS)
        except keys.KeyStoreError as error:
            raise SecretError(f"{error}, so {SUPPRESSION_KEY_ENV} must be set") from None
        if stored:
            return stored.encode("utf-8")
    return read_secret(SUPPRESSION_KEY_ENV, min_bytes=MIN_SUPPRESSION_KEY_BYTES)


def identifier_hmac(identifier: str, key: bytes) -> str:
    normalized = identifier.strip().lower()
    return hmac.new(key, normalized.encode("utf-8"), hashlib.sha256).hexdigest()


def add_suppression(
    conn: sqlite3.Connection,
    identifier: str,
    *,
    key: bytes | None = None,
    now: datetime | None = None,
) -> None:
    hkey = key if key is not None else suppression_key_from_env()
    insert_digests(conn, {identifier_hmac(identifier, hkey)}, now=now)
    conn.commit()


def insert_digests(
    conn: sqlite3.Connection, digests: Iterable[str], *, now: datetime | None = None
) -> None:
    """Add HMACs without committing, so a caller can delete contacts in the same transaction."""
    created = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
    conn.executemany(
        "INSERT OR IGNORE INTO suppressions (identifier_hmac, created_at) VALUES (?, ?)",
        [(digest, created) for digest in sorted(digests)],
    )


def has_suppressions(conn: sqlite3.Connection) -> bool:
    """Whether anyone at all has been left out."""
    return conn.execute("SELECT 1 FROM suppressions LIMIT 1").fetchone() is not None


def any_suppressed(conn: sqlite3.Connection, digests: Iterable[str]) -> bool:
    return any(
        conn.execute("SELECT 1 FROM suppressions WHERE identifier_hmac = ?", (digest,)).fetchone()
        for digest in digests
    )


def is_suppressed(
    conn: sqlite3.Connection,
    identifier: str,
    *,
    key: bytes | None = None,
) -> bool:
    hkey = key if key is not None else suppression_key_from_env()
    return any_suppressed(conn, {identifier_hmac(identifier, hkey)})
