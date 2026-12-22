"""A running server on a free port, backed by the demo's invented data."""

from __future__ import annotations

import http.client
import json
import threading
from dataclasses import dataclass
from typing import Any

import pytest

from medici.api.app import make_server
from medici.api.demo import demo_stages


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes

    @property
    def json(self) -> Any:
        return json.loads(self.body)


class Client:
    def __init__(self, port: int) -> None:
        self.port = port
        self.origin = f"http://127.0.0.1:{port}"

    def raw(self, method: str, path: str, body: bytes | None = None, headers=None) -> Reply:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            res = conn.getresponse()
            names = {k.lower(): v for k, v in res.getheaders()}
            return Reply(res.status, names, res.read())
        finally:
            conn.close()

    def get(self, path: str, **headers: str) -> Reply:
        return self.raw("GET", path, headers=headers)

    def send(self, method: str, path: str, data: Any = None, **headers: str) -> Reply:
        body = json.dumps({} if data is None else data).encode()
        return self.raw(
            method,
            path,
            body,
            {"Content-Type": "application/json", "Origin": self.origin, **headers},
        )

    def post(self, path: str, data: Any = None, **headers: str) -> Reply:
        return self.send("POST", path, data, **headers)

    def put(self, path: str, data: Any = None, **headers: str) -> Reply:
        return self.send("PUT", path, data, **headers)


@pytest.fixture
def start():
    """Start a server for the given stages; every server is stopped afterwards."""
    servers = []

    def _start(stages=None, **kwargs) -> Client:
        server = make_server(stages or demo_stages(delay=0), port=0, **kwargs)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        servers.append(server)
        return Client(server.server_address[1])

    yield _start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture
def client(start) -> Client:
    return start()


@pytest.fixture
def fresh(client) -> int:
    """A listing nobody has researched yet."""
    rows = client.get("/api/listings").json["listings"]
    return next(row["id"] for row in rows if row["contact_count"] == 0)


@pytest.fixture
def researched(client, fresh) -> dict:
    return client.post(f"/api/listings/{fresh}/research").json
