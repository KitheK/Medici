"""Standard-library HTTP server for the local app.

It serves personal data, so it listens on loopback only and answers only its own page: the `Host`
header stops DNS rebinding, `Origin` and `Sec-Fetch-Site` stop other websites, and a JSON content
type on writes stops plain cross-site forms.
"""

from __future__ import annotations

import json
import re
import socket
import socketserver
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from medici.api import upload
from medici.api.schemas import ApiError
from medici.api.service import Answer, Service, find_route
from medici.api.stages import Stages

HOST = "127.0.0.1"
DEFAULT_PORT = 8770
MAX_BODY = 256 * 1024
WEB_ROOT = Path(__file__).resolve().parents[3] / "web"

# Blob frames hold the resume preview, which the page fetches itself.
CSP = "; ".join(
    (
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self'",
        "font-src 'self'",
        "connect-src 'self'",
        "frame-src blob:",
        "form-action 'none'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    )
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cache-Control": "no-store",
}
# 30 days, in this browser only: a logo's address never gets another image.
IMAGE_CACHE = "private, max-age=2592000, immutable"
# A logo may be an SVG from another site: opened by itself, nothing in it may run or load.
IMAGE_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
PAGE_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".png": "image/png",
}
_SEGMENT = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
_WRITES = {"POST", "PUT"}


def page_file(root: Path, path: str) -> Path | None:
    """Return the file for a page address, or None. Only index.html, src/ and styles/ are served."""
    if path in {"/", "/index.html"}:
        segments = ["index.html"]
    else:
        segments = unquote(path).split("/")[1:]
        if segments[0] not in {"src", "styles", "assets"}:
            return None
    if not all(_SEGMENT.fullmatch(segment) for segment in segments):
        return None
    target = root.joinpath(*segments)
    if target.suffix not in PAGE_TYPES or not target.is_file():
        return None
    return target if target.resolve().is_relative_to(root.resolve()) else None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    server: AppServer

    # --- request checks --------------------------------------------------------------------

    def _check_sender(self) -> None:
        port = self.server.server_address[1]
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1 or hosts[0] not in {f"{HOST}:{port}", f"localhost:{port}"}:
            raise ApiError(403, "forbidden", "Open Medici at its own address.")
        origin = self.headers.get("Origin")
        if origin is None and self.command in _WRITES:
            raise ApiError(403, "forbidden", "Changes can only be made from the Medici page.")
        other_site = self.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}
        if origin not in {None, f"http://{hosts[0]}"} or (
            other_site and self.path.startswith("/api/")
        ):
            raise ApiError(403, "forbidden", "Another website may not use Medici.")

    def _read_body(self, most: int, kind: str, too_big: ApiError, wrong_kind: ApiError) -> bytes:
        length = self.headers.get("Content-Length", "")
        if self.headers.get("Transfer-Encoding") or not (length.isascii() and length.isdigit()):
            raise ApiError(411, "length_required", "The request must state its length.")
        if len(length) > 12 or int(length) > most:
            raise too_big
        if self.headers.get("Content-Type", "").partition(";")[0].strip().lower() != kind:
            raise wrong_kind
        raw = self.rfile.read(int(length))
        self._unread_body = False
        return raw

    def _read_file(self, most: int) -> bytes:
        wrong_kind = ApiError(415, "file_required", "The request must be a file.")
        return self._read_body(most, "application/octet-stream", upload.too_big(), wrong_kind)

    def _read_json(self) -> Any:
        too_big = ApiError(413, "too_large", "That is too much text to save at once.")
        wrong_kind = ApiError(415, "json_required", "The request must be JSON.")
        raw = self._read_body(MAX_BODY, "application/json", too_big, wrong_kind)
        try:
            return json.loads(raw.decode("utf-8"), parse_constant=_refuse_constant)
        except (ValueError, RecursionError):
            raise ApiError(400, "bad_json", "The request is not valid JSON.") from None

    # --- answers ---------------------------------------------------------------------------

    def _answer(self) -> None:
        self._unread_body = "Content-Length" in self.headers or "Transfer-Encoding" in self.headers
        try:
            self._check_sender()
            address = urlsplit(self.path)
            path = address.path
            if path.startswith("/api/"):
                route = find_route(self.command, path)
                if route.part is upload:
                    body = self._read_file(upload.FILES[route.name])
                else:
                    body = self._read_json() if self.command in _WRITES else address.query
                self._write(self.server.service.handle(route, body))
            elif self.command == "GET":
                self._write_page(path)
            else:
                raise ApiError(405, "method", "That is not possible here.")
        except ApiError as error:
            self._write(Answer(error.status, error.payload()))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as exc:
            _note(exc)
            message = "Something went wrong in Medici. Your saved work is not affected."
            self._write(Answer(500, ApiError(500, "failed", message).payload()))

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _answer

    def _write(self, answer: Answer) -> None:
        if answer.pdf is not None:
            self._write_bytes(answer.status, "application/pdf", answer.pdf)
            return
        if answer.image is not None:
            self._write_bytes(answer.status, *answer.image, cache=IMAGE_CACHE, policy=IMAGE_CSP)
            return
        body = json.dumps(answer.data, ensure_ascii=False).encode()
        self._write_bytes(answer.status, "application/json; charset=utf-8", body)

    def _write_page(self, path: str) -> None:
        target = page_file(self.server.web_root, path)
        if target is None:
            raise ApiError(404, "not_found", "There is nothing at this address.")
        self._write_bytes(200, PAGE_TYPES[target.suffix], target.read_bytes())

    def _write_bytes(
        self,
        status: int,
        kind: str,
        body: bytes,
        *,
        cache: str = "no-store",
        policy: str = CSP,
    ) -> None:
        if self._unread_body:
            self.close_connection = True  # what is left must not be read as the next request
        self.send_response_only(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for name, value in {
            **SECURITY_HEADERS,
            "Cache-Control": cache,
            "Content-Security-Policy": policy,
        }.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            if self._unread_body:
                self._discard_body()
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def _discard_body(self) -> None:
        """Take in what is left of a refused body; otherwise Windows may drop our answer."""
        self.wfile.flush()
        self.connection.shutdown(socket.SHUT_WR)
        self.connection.settimeout(1)
        for _ in range(64):
            if not self.connection.recv(16 * 1024):
                break

    def log_message(self, *_args: Any) -> None:
        """Log no requests: addresses and errors could hold personal data."""


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let another program listen on the same port.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, port: int, service: Service, web_root: Path) -> None:
        self.service = service
        self.web_root = web_root
        super().__init__((HOST, port), Handler)

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)  # skips HTTPServer's slow name lookup
        self.server_name, self.server_port = HOST, self.server_address[1]

    def handle_error(self, _request: Any, _client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if exc is not None and not isinstance(exc, (ConnectionError, TimeoutError)):
            _note(exc)


def make_server(
    stages: Stages, *, port: int = DEFAULT_PORT, web_root: Path = WEB_ROOT
) -> AppServer:
    """Build the server and, if a daily refresh was missed, start it in the background."""
    service = Service(stages)
    server = AppServer(port, service, web_root)
    service.refresher.start_if_due()
    return server


def _refuse_constant(_name: str) -> None:
    raise ValueError("not a JSON number")


def _note(exc: BaseException) -> None:
    # Only the type: the message could hold a name or an address.
    print(f"medici: request failed ({type(exc).__name__})", file=sys.stderr)
