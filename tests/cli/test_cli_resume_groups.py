"""The terminal's resume groups the skills as the app's does."""

from __future__ import annotations

from types import SimpleNamespace

from medici.cli import resume as cli_resume
from medici.posting import Posting
from medici.resume.schema.facts import ToolGroups


def test_the_terminal_passes_the_users_own_skill_groups(monkeypatch, tmp_path):
    seen = {}
    groups = ToolGroups(languages=("Python",))
    facts = SimpleNamespace(contact=None, tool_groups=groups)
    monkeypatch.setattr(cli_resume, "generate_resume", lambda *_args: "document")
    monkeypatch.setattr(cli_resume, "render_resume", lambda _doc, **given: seen.update(given))
    monkeypatch.setattr(cli_resume, "compile_pdf", lambda _tex: b"%PDF-1.4 invented")
    make = cli_resume.resume_maker(facts, None, tmp_path)
    make(Posting("Oakmoss Labs", None, "Developer", None, None))
    assert seen["groups"] is groups
