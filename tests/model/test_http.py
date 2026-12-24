"""Shared HTTP helper for model clients."""

from __future__ import annotations

import io
import json
import threading
import traceback
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import pytest

from medici.model.client import TransportError
from medici.model.config import client_from_env
from medici.model.http import default_post_json, get_status


def test_default_post_json_raises_transport_error_without_response_body():
    with mock.patch(
        "urllib.request.OpenerDirector.open",
        side_effect=urllib.error.HTTPError(
            "https://x",
            429,
            "Too Many",
            {},
            io.BytesIO(b"secret prompt echoed back"),
        ),
    ):
        with pytest.raises(TransportError) as exc_info:
            default_post_json("https://x", {}, {"prompt": "secret"}, provider="anthropic")
    assert "429" in str(exc_info.value)
    assert "secret" not in str(exc_info.value)


def _post(url: str, headers: dict | None = None) -> dict:
    return default_post_json(url, headers or {}, {"prompt": "secret"}, provider="local model")


@pytest.fixture
def server():
    """A loopback server that gives the queued (status, headers, body) and records requests."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            self._answer()

        def do_GET(self):
            self._answer()

        def _answer(self):
            httpd.seen.append((self.command, self.path, self.headers.get("authorization")))
            status, headers, body = httpd.reply
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    httpd.seen = []
    httpd.url = f"http://127.0.0.1:{httpd.server_port}/v1"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


@pytest.mark.integration
def test_returns_the_response_object(server):
    server.reply = (200, {}, json.dumps({"ok": True}).encode())
    assert _post(server.url) == {"ok": True}


@pytest.mark.integration
@pytest.mark.parametrize("body", [b"secret, not json", b'["secret"]', b"\xff"])
def test_unusable_response_body_is_a_transport_error(server, body):
    server.reply = (200, {}, body)
    with pytest.raises(TransportError) as exc_info:
        _post(server.url)
    assert "secret" not in str(exc_info.value)
    assert exc_info.value.__context__ is None or exc_info.value.__suppress_context__


@pytest.mark.integration
@pytest.mark.privacy
def test_redirect_is_refused_so_the_key_stays_with_the_approved_host(server):
    server.reply = (302, {"Location": "/elsewhere"}, b"")
    with pytest.raises(TransportError, match="302"):
        _post(server.url, {"authorization": "Bearer k"})
    assert [path for _, path, _ in server.seen] == ["/v1"]


@pytest.mark.integration
@pytest.mark.privacy
def test_loopback_requests_ignore_a_configured_proxy(server, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    server.reply = (200, {}, b"{}")
    assert _post(server.url) == {}


def _ask_local_model(base_url: str) -> dict:
    """One request through the ``local`` provider, as the app makes it."""
    settings = {
        "MEDICI_MODEL_PROVIDER": "local",
        "MEDICI_MODEL": "test-model",
        "MEDICI_LOCAL_MODEL_API_KEY": "k",
        "MEDICI_LOCAL_BASE_URL": base_url,
    }
    return client_from_env(settings).complete_json("secret", {"type": "object"})


@pytest.mark.integration
@pytest.mark.privacy
def test_local_provider_refuses_a_redirect(server):
    server.reply = (302, {"Location": "/elsewhere"}, b"")
    with pytest.raises(TransportError, match="302"):
        _ask_local_model(server.url)
    assert [path for _, path, _ in server.seen] == ["/v1/chat/completions"]


@pytest.mark.integration
@pytest.mark.privacy
def test_local_provider_ignores_a_configured_proxy(server, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    server.reply = (200, {}, json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode())
    assert _ask_local_model(server.url) == {}


@pytest.mark.privacy
def test_key_that_is_not_a_valid_header_is_not_shown():
    key = "private" + "-key"  # split so the traceback's source lines do not contain it
    with pytest.raises(TransportError) as exc_info:
        _post("http://127.0.0.1:1/v1", {"authorization": f"Bearer {key}\nx"})
    assert key not in "".join(traceback.format_exception(exc_info.value))


def test_timeout_while_reading_is_a_transport_error():
    with mock.patch("urllib.request.OpenerDirector.open", side_effect=TimeoutError("late")):
        with pytest.raises(TransportError):
            _post("http://127.0.0.1:1/v1")


@pytest.mark.integration
def test_get_status_reads_only_the_status_and_follows_no_redirect(server):
    for status in (200, 302, 401):
        server.reply = (status, {"Location": f"{server.url}/elsewhere"}, b"")
        assert get_status(server.url, {"Authorization": "Bearer invented"}) == status
    assert [path for _method, path, _key in server.seen] == ["/v1"] * 3


def test_get_status_hides_the_key_when_the_request_fails():
    headers = {"Authorization": "invented\nkey"}
    with pytest.raises(TransportError) as caught:
        get_status("https://x", headers)
    assert "invented" not in "".join(traceback.format_exception(caught.value))
