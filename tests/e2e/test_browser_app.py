"""The whole app in a real browser: the real server and database, and made-up answers from
Anthropic, which searches, and OpenAI, which writes.

It needs node and Playwright with its Chromium: `make install-browser`. Without them it is skipped,
unless MEDICI_REQUIRE_BROWSER is set, as it is in CI: then it fails.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zlib import compress, crc32

import pytest

from medici.api.app import make_server
from medici.api.stages import load_stages
from medici.listings.models import RawListing
from medici.listings.store import add_listings, save_draft, write_profile
from medici.logos.source import NoLogo
from medici.model import providers
from medici.resume.schema.facts import ContactFact, ProjectFact, SchoolFact, UserFacts

pytestmark = pytest.mark.e2e

SCRIPT = Path(__file__).parent / "browser" / "app.cjs"
KEY = "invented-anthropic-key-0042"
WRITING_KEY = "invented-openai-key-0043"
COMPANY = "Brightwater Sonics"
PERSON = "Tamsin Rook"
ANSWER = {
    "stop_reason": "end_turn",
    "usage": {"server_tool_use": {"web_search_requests": 1}},
    "content": [
        {"type": "server_tool_use", "id": "search-1", "name": "web_search"},
        {"type": "web_search_tool_result", "tool_use_id": "search-1", "content": []},
        {
            "type": "text",
            "text": f"PERSON | {PERSON} | Talent Acquisition Specialist | CURRENT",
            "citations": [
                {
                    "type": "web_search_result_location",
                    "url": "https://profiles.example.test/in/tamsin-rook",
                    "title": f"{PERSON} - {COMPANY} | Profiles",
                    "cited_text": f"{PERSON}. Talent Acquisition Specialist at {COMPANY}.",
                }
            ],
        },
    ],
}

FACTS = UserFacts(
    employers=(),
    schools=(SchoolFact("Fernhill College", degree="BSc in Computer Science", end="Apr 2028"),),
    tools=("Python", "Go"),
    projects=(ProjectFact("Tidepool", tools=("Go",), bullets=("Wrote a small queue in Go",)),),
    contact=ContactFact("Wren Talbot-Ashe", email="wren@example.test"),
)
EMAIL = {
    "subject": "Question about the Software co-op 0 role",
    "message": (
        "I'm a computer science student at Fernhill College, and I'm interested in the Software"
        " co-op 0 role at Brightwater Sonics.\n\n"
        "For a project called Tidepool I wrote a small queue in Go. Most of the work was finding"
        " out why jobs that looked the same did not finish in the same order, and I learned a"
        " lot from it.\n\n"
        "The posting says the team writes Python and ships every week, which is close to how I"
        " like to work. I would be glad to do more of it and to learn how a team keeps that pace"
        " going.\n\n"
        "Is the team still reading applications for this role?"
    ),
}

RESUME = {
    "education": [
        {
            "school": "Fernhill College",
            "degree": "BSc in Computer Science",
            "dates": "Sep 2024 -- Expected Apr 2028",
            "awards": ["Larkspur Scholarship"],
            "courses": ["Compilers"],
        }
    ],
    "experience": [],
    "projects": [],
    "skills": ["Python"],
}


def _missing(what: str) -> None:
    if os.environ.get("MEDICI_REQUIRE_BROWSER"):
        pytest.fail(f"{what}. Run `make install-browser`.")
    pytest.skip(f"{what}, so the app was not checked in a browser")


def small_png(side: int) -> bytes:
    """A blue square."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc32(kind + data))

    rows = (b"\0" + b"\x20\x40\xc0" * side) * side
    head = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", compress(rows))
        + chunk(b"IEND", b"")
    )


@pytest.fixture(scope="module", autouse=True)
def browser() -> None:
    if shutil.which("node") is None:
        _missing("node is not installed")
    check = (
        "const { existsSync } = require('node:fs');"
        "process.exit(existsSync(require('playwright').chromium.executablePath()) ? 0 : 1)"
    )
    found = subprocess.run(["node", "-e", check], capture_output=True, cwd=SCRIPT.parent)
    if found.returncode != 0:
        _missing("Playwright or its Chromium is not installed")


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The real app on an empty key folder. Every request to Anthropic gets the made-up answer."""
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "keys"))
    monkeypatch.setenv("MEDICI_LOGOS_DIR", str(tmp_path / "logos"))
    for name in (
        "ANTHROPIC_API_KEY",
        "MEDICI_LOGOS",
        "MEDICI_SUPPRESSION_KEY",
        "MEDICI_SUPPRESSION_KEY_FILE",
        "MEDICI_MODEL_PROVIDER",
        "MEDICI_SEARCH_PROVIDER",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    asked: list[tuple[str, str]] = []
    wrote: list[tuple[str, str]] = []

    def anthropic(url, headers, _body, *, provider):
        asked.append((url, headers["x-api-key"]))
        return ANSWER

    class OpenAI:
        def __init__(self, *, api_key, model):
            self.key, self.model = api_key, model

        def complete_json(self, _prompt, _schema):
            wrote.append((self.model, self.key))
            return EMAIL

    load = providers._load
    monkeypatch.setattr("medici.discovery.search.default_post_json", anthropic)
    monkeypatch.setattr(
        providers, "_load", lambda where: OpenAI if "openai_client" in where else load(where)
    )
    # One company's site has a logo, another a small one, and the others have none. No site is
    # really asked.
    image = (Path(__file__).parents[2] / "web/assets/logo-96.png").read_bytes()

    def find(_self, company, _sites, *, still_listed):
        assert still_listed()
        if company == COMPANY:
            return "brightwater.example", image
        if company == "Fernhill Works 1":
            return "fernhill.example", small_png(24)
        raise NoLogo

    monkeypatch.setattr("medici.logos.source.Sites.find", find)
    monkeypatch.setattr("medici.logos.source.Sites.website", lambda *_: None)
    # The resume's PDF is made up too, so the test is the same with and without LaTeX.
    monkeypatch.setattr("medici.resume.edit.edit.compile_pdf", lambda _tex: b"%PDF-1.4 invented")
    stages = replace(load_stages(tmp_path / "medici.db"), refresh=None)
    now = datetime.now(UTC)
    rows = [
        RawListing(
            source="boards",
            company=COMPANY if n == 0 else f"Fernhill Works {n}",
            title=f"Software co-op {n}",
            url=f"https://jobs.example.test/{n}",
            locations=("Toronto, ON",),
            posted_at=now - timedelta(hours=n + 1),
            company_domain=None,
            description="You will write Python with a small team that ships every week.\n\n" * 20,
        )
        for n in range(40)
    ]
    with stages.connect() as conn:
        add_listings(conn, rows, now=now)
        save_draft(conn, 1, "resume", RESUME)
        write_profile(conn, FACTS, {})
    server = make_server(stages, port=0)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", asked, wrote
    server.shutdown()
    server.server_close()


def test_the_app_works_in_a_browser(app):
    origin, asked, wrote = app
    done = subprocess.run(
        ["node", SCRIPT.name, origin, KEY, PERSON, WRITING_KEY],
        cwd=SCRIPT.parent,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr
    seen = json.loads(done.stdout.splitlines()[-1])

    # A key added in the page is used at once: same server, same page.
    assert "Under Keys in your profile, add your Anthropic key" in seen["withoutKeys"]
    assert (seen["found"], seen["sameVisit"], seen["keyLeftInPage"]) == (True, True, False)
    assert "1 contact" in seen["row"]  # the list was not loaded again
    assert seen["role"]["stage"] == ["radio", True]
    before, quote, after = seen["role"]["quote"]
    assert (before, after) == ('"\u201c"', '"\u201d"')  # one pair, around the stored words
    assert quote == ANSWER["content"][2]["citations"][0]["cited_text"]
    assert not seen["role"]["outside"], "the map runs past its card on a phone"
    assert (seen["role"]["nextPart"], seen["role"]["drafts"]) == (True, True), "under the tabs"
    assert not seen["role"]["low"], f"too low to tap on a phone: {seen['role']['low']}"
    assert asked and {key for _url, key in asked} == {KEY}

    # A logo comes from Medici alone. Elsewhere the letters stay, and no error is written.
    where, _and, _version = seen["logo"].pop("src").partition("&v=")
    assert where == "/api/logo?domain=brightwater.example"
    assert seen["logo"] == {"drawn": True, "others": 1}
    # A small one is drawn at its own size, in the middle, on every screen.
    assert seen["small"] == {
        "list": [24, 24, True],
        "role": [24, 24, True],
        "phone": [24, 24, True],
    }

    # A second service, chosen in the page for writing only. The search stays with the first.
    written = seen["written"]
    assert "OpenAI is chosen for writing and reading, but it has no key" in written["warned"]
    assert written["keyField"] == "password" and not written["keyLeftInPage"]
    assert written["subject"] == EMAIL["subject"]
    assert written["body"].startswith("Hi Tamsin,") and "Tidepool" in written["body"]
    assert written["body"].endswith("Wren Talbot-Ashe")
    assert wrote == [("gpt-6-luna", WRITING_KEY)]

    assert seen["outside"] == []
    assert not seen["problems"], "\n".join(seen["problems"])
    assert seen["screens"] == 17 * 4  # every screen, at 1440 and 375 px, light and dark
    assert seen["oldLink"] == {"title": "Profile · Medici", "tab": "Profile", "at": "#/profile"}
    hover = seen["hover"]
    assert hover["after"] == hover["accent"] != hover["before"]
    board = seen["board"]
    assert (board["asked"], board["focus"]) == ([], "Stage for Added co-op")
    assert board["columns"]["1440"] >= 2 and board["columns"]["1024"] >= 2
    assert board["columns"]["375"] == 1
    frame = seen["frame"]
    assert (frame["wrong"], frame["back"]) == ("#/listing/1", "#/saved")
    assert frame["tracked"] == "Tracker (1)"
    assert frame["themes"] == ["dark", "dark"]
    assert not frame["small"], f"too small to tap on a phone: {frame['small']}"
    assert not frame["thin"], f"links too thin to tap on a phone: {frame['thin']}"
    assert frame["chip"] == {
        "375": [True, True],
        "768": [True, True],
        "1024": [True, True],
        "1280": [True, True],
        "1440": [True, True],
    }
    assert seen["section"] == {"title": "Profile · Medici", "tab": "Profile"}

    for width in (1440, 1024, 375):
        for place in ("list", "page", "margin"):
            moved = seen["scrolled"][f"{width} {place}"]
            assert moved["page"] or moved["list"], f"the wheel did nothing over the {place}"
        assert seen["scrolled"][f"{width} page"]["page"]
        assert seen["scrolled"][f"{width} margin"]["page"]
        if width > 600:
            assert seen["scrolled"][f"{width} list"] == {"page": False, "list": True}
            assert seen["scrolled"][f"{width} list at its end"]["page"]

    assert seen["resume"] == "Larkspur Scholarship"
    phone = seen["phone"]
    assert phone["before"] > 200 and phone["onRole"] == 0
    assert phone["back"] == phone["link"] == phone["before"]
    for width, layout in seen["layout"].items():
        assert layout == {
            "places": 5,
            "tabs": "",
            "low": 0,
            "words": [],
            "named": True,
            "search": [True, False],
            "overlapping": False,
            "wide": [[], []],
            "empty": 0,
            "save": 44,
        }, width
    assert seen["failedSave"] == {
        "asked": ["Leave without saving your changes?"] * 2,
        "at": "#/listing/1",
        "text": "Typed and not saved",
    }
