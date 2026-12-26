"""The whole server as an app starts it: a separate process, spoken to over its input and output."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from medici.listings import store
from medici.listings.models import RawListing
from medici.mcp.server import MODERN
from medici.resume.schema.facts import UserFacts
from medici.store.db import connect, init_schema

pytestmark = pytest.mark.integration  # they start the server as a program of its own

META = "io.modelcontextprotocol/"
KEY = "invented-anthropic-key-0001"
OPT_OUT_KEY = "invented opt-out key, 32 bytes or more"
USER, USER_EMAIL = "Wren Testerly", "wren.testerly@example.test"
OTHER, OTHER_EMAIL = "Tamsin Rook", "tamsin.rook@example.test"


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "medici.db"
    conn = connect(path)
    init_schema(conn)
    store.init_listings(conn)
    job = RawListing(
        source="pasted",
        company="Oakmoss Labs",
        title="Data intern",
        url="https://oakmoss.example.test/jobs/1",
        locations=("Fernhill",),
        posted_at=None,
        company_domain="oakmoss.example.test",
        description="Work on data.",
    )
    store.add_listings(conn, [job], now=datetime.now(UTC))
    contact = {"name": USER, "email": USER_EMAIL}
    facts = {"contact": contact, "employers": [], "schools": [], "tools": ["Python"]}
    store.save_facts(conn, UserFacts.from_dict(facts))
    conn.close()
    return path


class App:
    """Starts the server, writes lines to it, and keeps every byte that comes back."""

    def __init__(self, database, folder, *more):
        clean = {k: v for k, v in os.environ.items() if not k.startswith("MEDICI_")}
        env = clean | {
            "ANTHROPIC_API_KEY": KEY,
            "MEDICI_SUPPRESSION_KEY": OPT_OUT_KEY,
            "MEDICI_KEYS_DIR": str(folder / "keys"),
            "PYTHONIOENCODING": "ascii",  # as a Windows terminal may set something other than UTF-8
        }
        self.process = subprocess.Popen(
            [sys.executable, "-m", "medici.mcp", "--db", str(database), *more],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self.lines: list[dict] = []
        self.count = 0

    def write(self, message):
        self.process.stdin.write(json.dumps(message, ensure_ascii=False).encode() + b"\n")
        self.process.stdin.flush()

    def read(self):
        self.lines.append(json.loads(self.process.stdout.readline()))
        return self.lines[-1]

    def request(self, method, **params):
        self.count += 1
        self.write({"jsonrpc": "2.0", "id": self.count, "method": method, "params": params})
        return self.read()

    def close(self):
        out, err = self.process.communicate(timeout=30)
        assert self.process.returncode == 0
        for line in out.splitlines():
            self.lines.append(json.loads(line))  # nothing but messages
        return err.decode()


@pytest.fixture
def app(database, tmp_path):
    started = App(database, tmp_path)
    yield started
    if started.process.poll() is None:
        started.process.kill()
        started.process.communicate()


def begin(app, **abilities):
    return app.request(
        "initialize", protocolVersion="2025-06-18", capabilities=abilities, clientInfo={}
    )


def test_an_app_that_starts_with_initialize(app):
    assert begin(app)["result"]["serverInfo"]["name"] == "medici"
    app.write({"jsonrpc": "2.0", "method": "notifications/initialized"})
    names = {tool["name"] for tool in app.request("tools/list")["result"]["tools"]}
    assert names == {
        "list_roles",
        "open_role",
        "add_job",
        "find_people",
        "check_people",
        "draft_email",
        "make_resume",
        "record_opt_out",
    }
    roles = app.request("tools/call", name="list_roles", arguments={})["result"]
    assert roles["structuredContent"]["roles"][0]["untrusted"]["company"] == "Oakmoss Labs"
    app.close()


def test_an_app_that_says_its_version_each_time(app):
    meta = {f"{META}protocolVersion": MODERN, f"{META}clientCapabilities": {}}
    found = app.request("server/discover", _meta=meta)["result"]
    assert MODERN in found["supportedVersions"]
    reply = app.request("tools/call", name="list_roles", arguments={}, _meta=meta)["result"]
    assert reply["resultType"] == "complete" and not reply["isError"]
    app.close()


@pytest.mark.privacy
def test_an_opt_out_is_recorded_only_after_the_users_yes(app):
    begin(app, elicitation={})
    person = {"name": OTHER, "company": "Oakmoss Labs", "email": OTHER_EMAIL}
    asked = app.request("tools/call", name="record_opt_out", arguments=person)
    assert asked["method"] == "elicitation/create"
    app.write({"jsonrpc": "2.0", "id": asked["id"], "result": {"action": "decline"}})
    assert "nothing was changed" in app.read()["result"]["content"][0]["text"]
    asked = app.request("tools/call", name="record_opt_out", arguments=person)
    yes = {"action": "accept", "content": {"confirm": True}}
    app.write({"jsonrpc": "2.0", "id": asked["id"], "result": yes})
    done = app.read()
    assert (done["id"], done["result"]["isError"]) == (app.count, False)
    app.close()


@pytest.mark.privacy
def test_no_key_name_or_address_is_ever_written_out(app):
    begin(app)
    for name, arguments in (
        ("list_roles", {}),
        ("open_role", {"role_id": 1}),
        ("make_resume", {"role_id": 99}),
        ("record_opt_out", {"name": OTHER, "company": "Oakmoss Labs", "email": OTHER_EMAIL}),
        ("record_opt_out", {"name": OTHER, "surprise": OTHER_EMAIL}),
        (OTHER, {}),
    ):
        app.request("tools/call", name=name, arguments=arguments)
    app.process.stdin.write(f"not json, {OTHER}\n".encode())
    errors = app.close()
    everything = json.dumps(app.lines, ensure_ascii=False) + errors
    for secret in (KEY, OPT_OUT_KEY, USER, USER_EMAIL, OTHER, OTHER_EMAIL):
        assert secret not in everything
    assert "Traceback" not in errors


def test_bad_and_very_long_lines_do_not_stop_it(app):
    app.process.stdin.write(b"\n\xff\xfe not json\n" + b"x" * (2 * 1024 * 1024 + 50) + b"\n")
    app.process.stdin.flush()
    assert app.read()["error"]["code"] == -32700
    assert app.read()["error"]["code"] == -32600
    assert "result" in begin(app)
    app.close()


@pytest.mark.skipif(not os.path.isdir("/proc/self/fd"), reason="needs /proc")
def test_it_opens_no_port(app):
    begin(app)
    app.request("tools/call", name="list_roles", arguments={})
    folder = f"/proc/{app.process.pid}/fd"
    links = [os.readlink(f"{folder}/{name}") for name in os.listdir(folder)]
    assert not [link for link in links if link.startswith("socket:")]
    app.close()


@pytest.mark.parametrize("budget", ["-1", "NaN", "lots"])
def test_a_wrong_budget_is_refused(budget, capsys):
    from medici.mcp.__main__ import main

    with pytest.raises(SystemExit):
        main(["--budget", budget])


def test_a_missing_database_is_said_on_standard_error(tmp_path):
    started = App(tmp_path / "nowhere.db", tmp_path)
    out, err = started.process.communicate(timeout=30)
    assert (out, started.process.returncode) == (b"", 1)
    assert b"no Medici database" in err
    assert not (tmp_path / "nowhere.db").exists()


def test_the_setup_to_paste_starts_this_server(database, capsys, monkeypatch):
    from medici.mcp.__main__ import main

    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    monkeypatch.chdir(database.parent)
    assert main(["--db", database.name, "--show-setup"]) == 0
    shown = capsys.readouterr().out
    entry = json.loads(shown)["mcpServers"]["medici"]
    assert KEY not in shown
    assert entry["args"][-2:] == ["--db", str(database.resolve())]  # apps start it anywhere
    done = subprocess.run([entry["command"], *entry["args"]], input=b"", timeout=30, check=True)
    assert done.returncode == 0
