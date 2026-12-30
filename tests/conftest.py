"""No test may contact another computer. One that tries is refused, and the run fails.

Code under test often swallows a failed connection, and a thread can outlive the test that started
it. So each attempt is also recorded, with the test behind it, and reported when the running test
ends. Subprocesses are not covered.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

_running_test = "test set-up"
_contacts: list[str] = []


def _refuse(host: Any) -> None:
    test = getattr(threading.current_thread(), "started_by_test", _running_test)
    _contacts.append(f"{host}, by {test}")
    raise OSError("tests may only contact this computer")


def _address(host: Any) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _report() -> None:
    if _contacts:
        found = "\n".join(_contacts)
        _contacts.clear()
        pytest.fail(f"Contacted another computer:\n{found}", pytrace=False)


@pytest.fixture(scope="session", autouse=True)
def _only_this_computer() -> Iterator[None]:
    look_up, start_thread = socket.getaddrinfo, threading.Thread.start

    def guarded(name: str) -> Any:
        real = getattr(socket.socket, name)

        def call(self: socket.socket, *args: Any) -> Any:
            target = args[-1]  # sendto takes optional flags before the address
            if isinstance(target, tuple) and target[0] != "localhost":
                address = _address(target[0])
                if address is None or not address.is_loopback:
                    _refuse(target[0])
            return real(self, *args)

        return call

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        # Reading an address that is already a number asks nobody.
        if host not in (None, "", "localhost") and _address(host) is None:
            _refuse(host)
        return look_up(host, *args, **kwargs)

    def start(self: threading.Thread) -> None:
        parent = threading.current_thread()
        self.started_by_test = getattr(parent, "started_by_test", _running_test)
        start_thread(self)

    with pytest.MonkeyPatch.context() as patch:
        for name in ("connect", "connect_ex", "sendto"):
            patch.setattr(socket.socket, name, guarded(name))
        patch.setattr(socket, "getaddrinfo", getaddrinfo)
        patch.setattr(threading.Thread, "start", start)
        yield
    _report()


@pytest.fixture(scope="session", autouse=True)
def _nobodys_own_keys(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Tests must not find, use or change the keys of whoever runs them.

    The function is replaced as well as the setting, for tests that empty the environment.
    """
    from medici.settings import keystore

    nowhere = tmp_path_factory.mktemp("no-keys")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(keystore.DIRECTORY_ENV, str(nowhere))
        patch.setattr(
            keystore,
            "default_directory",
            lambda: Path(os.environ.get(keystore.DIRECTORY_ENV) or nowhere),
        )
        yield
    assert not list(nowhere.iterdir()), "a test saved a key: give it a MEDICI_KEYS_DIR of its own"


@pytest.fixture(autouse=True)
def outside_contacts(request: pytest.FixtureRequest) -> Iterator[list[str]]:
    """What the guard refused so far in this test. Anything left here fails the test."""
    global _running_test
    _running_test = request.node.nodeid
    yield _contacts
    _report()


@pytest.fixture(autouse=True)
def _own_request_limit(monkeypatch):
    """The program counts its requests to a site together. Each test is a program of its own."""
    from medici.fetch.ratelimit import PROGRAM

    monkeypatch.setattr(PROGRAM, "_last", {})
