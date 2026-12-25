"""The whole app in a real browser: the real server and database, and a made-up Anthropic answer.

It needs node and Playwright with its Chromium: `make install-browser`. Without them it is skipped,
unless MEDICI_REQUIRE_BROWSER is set, as it is in CI: then it fails.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from medici.api.app import make_server
from medici.api.stages import load_stages
from medici.listings.models import RawListing
from medici.listings.store import add_listings, save_draft

pytestmark = pytest.mark.e2e

SCRIPT = Path(__file__).parent / "browser" / "app.cjs"
KEY = "invented-anthropic-key-0042"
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
        "MEDICI_LOGO_KEY",
        "MEDICI_SUPPRESSION_KEY",
        "MEDICI_SUPPRESSION_KEY_FILE",
        "MEDICI_MODEL_PROVIDER",
    ):
        monkeypatch.delenv(name, raising=False)
    asked: list[tuple[str, str]] = []

    def anthropic(url, headers, _body, *, provider):
        asked.append((url, headers["x-api-key"]))
        return ANSWER

    monkeypatch.setattr("medici.discovery.search.default_post_json", anthropic)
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
    server = make_server(stages, port=0)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", asked
    server.shutdown()
    server.server_close()


def test_the_app_works_in_a_browser(app):
    origin, asked = app
    done = subprocess.run(
        ["node", SCRIPT.name, origin, KEY, PERSON],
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
    assert asked and {key for _url, key in asked} == {KEY}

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
    assert (frame["wrong"], frame["back"]) == ("#/", "#/saved")
    assert frame["tracked"] == "Applications (1)"
    assert frame["themes"] == ["dark", "dark"]
    assert not frame["small"], f"too small to tap on a phone: {frame['small']}"
    assert not frame["thin"], f"links too thin to tap on a phone: {frame['thin']}"
    assert frame["chip"] == {
        "375": [False, True],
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
