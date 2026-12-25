"""Uploading a resume: the one address that takes a file. Everyone here is invented."""

from __future__ import annotations

import builtins
import socket
import threading

import pytest

from medici.api import upload
from tests.profile import resume_files as made

pytestmark = pytest.mark.integration

PATH = "/api/profile/read-file"
MARKER = "Zanzibariform"


def send(client, data: bytes, **headers: str):
    kind = {"Content-Type": "application/octet-stream", "Origin": client.origin}
    return client.raw("POST", PATH, data, {**kind, **headers})


def test_the_answer_has_the_agreed_shape(client):
    reply = send(client, b"Wren Talbot\nPython")
    assert reply.status == 200
    assert reply.json == {"text": "Wren Talbot\nPython", "kind": "text", "shortened": False}


def test_a_file_that_cannot_be_read_gets_a_message(client):
    reply = send(client, b"\x89PNG\x00")
    assert (reply.status, reply.json["error"]["code"]) == (422, "unreadable")
    assert "Word (.docx)" in reply.json["error"]["message"]


def test_a_file_may_be_bigger_than_other_requests_and_no_more_than_5_mb(client):
    reply = send(client, b"looms " * 800_000)
    assert reply.status == 200 and reply.json["shortened"] is True
    head = (
        f"POST {PATH} HTTP/1.1\r\nHost: 127.0.0.1:{client.port}\r\nOrigin: {client.origin}\r\n"
        "Content-Type: application/octet-stream\r\nContent-Length: 5242881\r\n\r\n"
    )
    with socket.create_connection(("127.0.0.1", client.port), timeout=10) as sock:
        sock.sendall(head.encode())
        answer = b""
        while piece := sock.recv(4096):
            answer += piece
    assert b" 422 " in answer.split(b"\r\n")[0] and b"up to 5 MB" in answer


def test_only_this_address_takes_a_file(client):
    assert send(client, b"{}", **{"Content-Type": "application/json"}).status == 415
    headers = {"Content-Type": "application/octet-stream", "Origin": client.origin}
    assert client.raw("POST", "/api/profile/suggest", b"{}", headers).status == 415
    headers["Content-Type"] = "application/json"
    assert client.raw("POST", "/api/profile/suggest", b" " * 300_000, headers).status == 413
    assert client.get(PATH).status == 405


@pytest.mark.privacy
def test_another_website_cannot_use_it(client):
    assert send(client, b"a", Origin="https://evil.example.test").status == 403
    assert send(client, b"a", Host="evil.example.test").status == 403
    assert send(client, b"a", **{"Sec-Fetch-Site": "cross-site"}).status == 403
    headers = {"Content-Type": "application/octet-stream"}
    assert client.raw("POST", PATH, b"a", headers).status == 403


def test_one_file_at_a_time(client, monkeypatch):
    started, go_on = threading.Event(), threading.Event()
    read = upload.read_file

    def slow(data):
        started.set()
        go_on.wait(10)
        return read(data)

    monkeypatch.setattr(upload, "read_file", slow)
    first = threading.Thread(target=send, args=(client, b"Wren"))
    first.start()
    assert started.wait(10)
    assert send(client, b"Wren").status == 409
    go_on.set()
    first.join()
    assert send(client, b"Wren").status == 200


@pytest.mark.privacy
def test_the_file_is_never_written_stored_or_logged(client, monkeypatch, capfd):
    opened = []
    real = builtins.open
    monkeypatch.setattr(builtins, "open", lambda *a, **k: opened.append((a, k)) or real(*a, **k))

    def kept():
        everything = client.get("/api/data/export").json
        return {key: value for key, value in everything.items() if key != "exported_at"}

    before = kept()
    marked = MARKER.encode()
    for data in (
        marked,
        b"\\section{" + marked + b"}",
        made.word(made.para(MARKER)),
        made.pdf(made.page(MARKER)),
    ):
        assert send(client, data).json["text"] == MARKER
    for data in (b"\x00" + marked, b"%PDF-1.4 " + marked, b"PK\x03\x04" + marked):
        reply = send(client, data)
        assert reply.status == 422 and MARKER not in reply.body.decode()
    monkeypatch.setattr(upload, "read_file", lambda data: 1 / 0 if data else None)
    broken = send(client, marked)
    assert broken.status == 500 and MARKER not in broken.body.decode()
    monkeypatch.undo()
    writes = [a for a, k in opened if any(c in str((*a[1:2], k.get("mode"))) for c in "wax+")]
    assert writes == []
    assert kept() == before and MARKER not in str(before)
    out, err = capfd.readouterr()
    assert MARKER not in out + err
