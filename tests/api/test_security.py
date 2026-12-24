"""The server holds personal data, so only this computer's own page may talk to it."""

from __future__ import annotations

import socket
from dataclasses import replace

import pytest

from medici.api.app import HOST, make_server
from medici.api.demo import demo_stages

pytestmark = pytest.mark.integration


def test_listens_on_loopback_only():
    server = make_server(demo_stages(delay=0), port=0)
    try:
        assert HOST == "127.0.0.1"
        assert server.server_address[0] == "127.0.0.1"
    finally:
        server.server_close()


def test_a_second_server_cannot_share_the_port():
    server = make_server(demo_stages(delay=0), port=0)
    try:
        with pytest.raises(OSError):
            make_server(demo_stages(delay=0), port=server.server_address[1]).server_close()
    finally:
        server.server_close()


@pytest.mark.parametrize("path", ["/", "/api/listings", "/src/app/main.js"])
@pytest.mark.parametrize(
    "host", ["evil.example.test", "127.0.0.1", "127.0.0.1.example.test:{port}", "127.0.0.1:1", ""]
)
def test_other_host_names_are_refused(client, path, host):
    reply = client.get(path, Host=host.format(port=client.port))
    assert reply.status == 403
    assert b"listings" not in reply.body


def test_localhost_name_works(client):
    assert client.get("/api/listings", Host=f"localhost:{client.port}").status == 200


@pytest.mark.parametrize(
    "origin", ["https://evil.example.test", "null", "http://127.0.0.1:1", "http://localhost"]
)
def test_other_origins_are_refused(client, origin):
    assert client.get("/api/listings", Origin=origin).status == 403
    before = client.get("/api/profile").json
    assert client.put("/api/profile/about", {}, Origin=origin).status == 403
    assert client.get("/api/profile").json == before


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_requests_started_by_another_site_are_refused(client, site):
    assert client.get("/api/listings", **{"Sec-Fetch-Site": site}).status == 403


def test_writes_need_an_origin(client):
    reply = client.raw("POST", "/api/refresh", b"{}", {"Content-Type": "application/json"})
    assert reply.status == 403


@pytest.mark.parametrize(
    "kind", ["text/plain", "application/x-www-form-urlencoded", "", "application/jsonp"]
)
def test_writes_need_json(client, kind):
    reply = client.raw(
        "POST", "/api/refresh", b"{}", {"Content-Type": kind, "Origin": client.origin}
    )
    assert reply.status == 415


@pytest.mark.parametrize("body", [b"", b"{", b"\xff", b"[" * 100_000, b"[]", b'{"a": NaN}'])
def test_bad_json_is_a_clear_400_or_422(client, body):
    headers = {"Content-Type": "application/json", "Origin": client.origin}
    reply = client.raw("PUT", "/api/profile/about", body, headers)
    assert reply.status in {400, 422}
    assert "error" in reply.json


def test_large_bodies_are_refused(client):
    headers = {"Content-Type": "application/json", "Origin": client.origin}
    assert client.raw("PUT", "/api/profile/about", b" " * 400_000, headers).status == 413


def _status_of(port: int, request: bytes) -> int:
    with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
        sock.sendall(request)
        return int(sock.recv(4096).split()[1])


@pytest.mark.parametrize(
    "length",
    [b"", b"Content-Length: -1\r\n", b"Content-Length: 9e9\r\n", b"Transfer-Encoding: chunked\r\n"],
)
def test_body_length_must_be_stated(client, length):
    head = (
        f"POST /api/refresh HTTP/1.1\r\nHost: 127.0.0.1:{client.port}\r\n"
        f"Origin: {client.origin}\r\nContent-Type: application/json\r\n"
    ).encode()
    assert _status_of(client.port, head + length + b"\r\n") == 411


@pytest.mark.parametrize(
    "path",
    [
        "/../pyproject.toml",
        "/src/../../pyproject.toml",
        "/%2e%2e/pyproject.toml",
        "/src/%2e%2e%2f%2e%2e%2fpyproject.toml",
        "/src/..%5c..%5cpyproject.toml",
        "/src\\..\\..\\pyproject.toml",
        "//pyproject.toml",
        "/C:/Windows/win.ini",
        "/src/app/main.js::$DATA",
        "/src/app/main.js%00.css",
        "/package.json",
        "/AGENTS.md",
        "/src/app/AGENTS.md",
        "/tests/app.test.js",
        "/.git/config",
    ],
)
def test_only_page_files_are_served(client, path):
    head = f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{client.port}\r\n\r\n".encode()
    assert _status_of(client.port, head) == 404


def test_page_files_are_served(start, tmp_path):
    (tmp_path / "src").mkdir()
    assets = tmp_path / "assets" / "fonts"
    assets.mkdir(parents=True)
    (tmp_path / "index.html").write_text("<!doctype html>hi", encoding="utf-8")
    (tmp_path / "src" / "a.js").write_text("1", encoding="utf-8")
    (assets / "a.woff2").write_bytes(b"wOF2")
    client = start(web_root=tmp_path)
    assert client.get("/").headers["content-type"].startswith("text/html")
    assert client.get("/src/a.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/assets/fonts/a.woff2").headers["content-type"] == "font/woff2"


def test_security_headers_on_every_answer(client):
    for reply in (client.get("/api/listings"), client.get("/nope"), client.get("/", Host="x")):
        csp = reply.headers["content-security-policy"]
        assert "default-src 'none'" in csp
        assert "script-src 'self'" in csp
        assert "font-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "unsafe" not in csp
        assert "http" not in csp
        assert reply.headers["x-content-type-options"] == "nosniff"
        assert reply.headers["cache-control"] == "no-store"
        assert reply.headers["cross-origin-resource-policy"] == "same-origin"
        assert "access-control-allow-origin" not in reply.headers
        assert "server" not in reply.headers


@pytest.mark.parametrize(
    ("method", "path"),
    [("DELETE", "/api/listings"), ("GET", "/api/people/1/guess"), ("OPTIONS", "/api/listings")],
)
def test_other_methods_are_refused(client, method, path):
    assert client.raw(method, path, None, {"Origin": client.origin}).status == 405


def test_nothing_personal_is_logged(start, capfd):
    def explode(*_args, **_kwargs):
        raise RuntimeError("Marisol Fennimore marisol@example.test")

    client = start(replace(demo_stages(delay=0), research=explode))
    listing_id = client.get("/api/listings").json["listings"][0]["id"]
    reply = client.post(f"/api/listings/{listing_id}/research")
    assert reply.status == 500
    assert b"Marisol" not in reply.body
    client.get("/nope?name=Marisol")
    out, err = capfd.readouterr()
    assert "Marisol" not in out + err
    assert "example.test" not in out + err
    assert "RuntimeError" in err


def test_no_route_sends_anything():
    from medici.api.service import ROUTES

    words = " ".join(pattern for _method, pattern, _name in ROUTES)
    assert not any(word in words for word in ("send", "message", "connect", "mail/"))
