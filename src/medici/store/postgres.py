"""Open a Postgres connection, encrypted unless the server is on this computer.

The address is a secret (it usually carries a password), so it comes from ``MEDICI_DATABASE_URL``
or the file ``MEDICI_DATABASE_URL_FILE`` names. A server anywhere else must be reached with
``sslmode=verify-full``: the connection is encrypted and the server's certificate is checked
against its host name. Encryption at rest is the managed database's own (docs/security-review.md).

The driver, psycopg 3, is the optional extra ``medici[postgres]``; the local app never needs it.
"""

from __future__ import annotations

import importlib
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from medici.store.secret_source import read_secret

DATABASE_URL_ENV = "MEDICI_DATABASE_URL"
SECURE_SSLMODE = "verify-full"
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class InsecureDatabaseError(ValueError):
    """The address would reach a remote server without a verified, encrypted connection."""


class DatabaseUnavailableError(RuntimeError):
    """The connection failed. The message never holds the address or what the driver said."""


def check_url(url: str) -> None:
    """Raise unless ``url`` is a Postgres URL that is local or asks for ``verify-full``.

    Error messages never include the URL, which may hold a password.
    """
    parts = urlsplit(url)
    if parts.scheme not in {"postgres", "postgresql"}:
        raise InsecureDatabaseError("the database address must start with postgresql://")
    query = parse_qs(parts.query, keep_blank_values=True)
    if "service" in query:  # a pg_service.conf entry could point anywhere
        raise InsecureDatabaseError("give the database's host in its address, not a service")
    hosts = _hosts(parts.netloc, query)
    if all(_is_local(host) for host in hosts):
        return
    sslmode = query.get("sslmode", [""])[-1]
    if sslmode != SECURE_SSLMODE:
        raise InsecureDatabaseError(
            f"a database on another computer needs sslmode={SECURE_SSLMODE} in its address"
        )


def connect(url: str | None = None, *, driver: Any = None) -> Any:
    """A DB-API connection to Postgres. ``url`` defaults to the ``MEDICI_DATABASE_URL`` secret."""
    address = url if url is not None else read_secret(DATABASE_URL_ENV).decode("utf-8")
    check_url(address)
    module = driver if driver is not None else _driver()
    try:
        return module.connect(address)
    except Exception as error:  # the driver's message can repeat the address and its password
        kind = type(error).__name__
    # Raised out here, so the driver's error is not attached to this one either.
    raise DatabaseUnavailableError(f"could not connect to the database ({kind})")


def _driver() -> Any:
    try:
        return importlib.import_module("psycopg")
    except ImportError:
        raise RuntimeError(
            "Postgres needs the optional driver: pip install 'medici[postgres]'"
        ) from None


def _hosts(netloc: str, query: dict[str, list[str]]) -> list[str]:
    """Every host the address may reach. A `host` parameter overrides the one before the path,
    and a `hostaddr` parameter is where libpq actually connects, so both count."""
    listed = ",".join(query["host"]) if "host" in query else netloc.rpartition("@")[2]
    if "hostaddr" in query:
        listed += "," + ",".join(query["hostaddr"])
    hosts = []
    for entry in listed.split(","):
        entry = unquote(entry.strip())
        if entry.startswith("["):  # [::1]:5432
            hosts.append(entry[1:].partition("]")[0])
        elif entry.startswith("/"):  # a Unix socket directory
            hosts.append(entry)
        else:
            hosts.append(entry.partition(":")[0])
    return hosts


def _is_local(host: str) -> bool:
    """On this computer: a loopback name or address, or a Unix socket. An empty host is not
    accepted as local, because libpq would then take the host from `PGHOST`."""
    return host in _LOCAL_HOSTS or host.startswith("/")
