"""The guard in ``conftest.py``: no test may contact another computer (``192.0.2.1`` is reserved
for documentation, so nothing answers there)."""

import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

SUITE = """
import socket
import threading

go = threading.Event()
workers = []


def reach_out():
    go.wait(20)
    try:
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    except OSError:
        pass  # as the app does: a failed source must not stop the rest


def test_that_leaves_a_thread_running():
    workers.append(threading.Thread(target=reach_out))
    workers[0].start()


def test_that_runs_next():
    go.set()
    workers[0].join()


def test_after_that():
    pass
"""


@pytest.mark.integration
def test_a_contact_hidden_in_a_leftover_thread_fails_and_names_the_test_that_started_it(tmp_path):
    shutil.copy(Path(__file__).with_name("conftest.py"), tmp_path)
    (tmp_path / "test_suite.py").write_text(SUITE, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir=.", "."],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert "3 passed, 1 error" in done.stdout, done.stdout + done.stderr
    assert "ERROR test_suite.py::test_that_runs_next" in done.stdout
    assert "192.0.2.1, by test_suite.py::test_that_leaves_a_thread_running" in done.stdout


@pytest.mark.parametrize("method", ["connect", "connect_ex"])
def test_a_connection_is_refused(outside_contacts, method):
    with socket.socket() as sock, pytest.raises(OSError, match="this computer"):
        sock.settimeout(1)
        getattr(sock, method)(("192.0.2.1", 443))
    assert len(outside_contacts) == 1
    outside_contacts.clear()


def test_a_datagram_is_refused(outside_contacts):
    with socket.socket(type=socket.SOCK_DGRAM) as sock:
        with pytest.raises(OSError, match="this computer"):
            sock.sendto(b"x", 0, ("192.0.2.1", 53))
    assert len(outside_contacts) == 1
    outside_contacts.clear()


def test_a_name_lookup_is_refused(outside_contacts):
    with pytest.raises(OSError, match="this computer"):
        socket.getaddrinfo("jobs.example.test", 443)
    assert len(outside_contacts) == 1
    outside_contacts.clear()


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_this_computer_can_be_reached(host):
    with socket.create_server(("127.0.0.1", 0)) as server:
        socket.create_connection((host, server.getsockname()[1]), timeout=10).close()
