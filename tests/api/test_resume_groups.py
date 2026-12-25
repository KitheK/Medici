"""E5-7: the preview and a role's resume print skills in the groups saved in the profile."""

from __future__ import annotations

from dataclasses import replace

import pytest

from medici.api.demo import demo_stages
from medici.api.stages import _resume


@pytest.mark.parametrize("page", ["preview", "role"])
def test_the_pdf_uses_the_groups_in_the_profile(start, monkeypatch, page):
    made: list[str] = []

    def compile_pdf(tex: str) -> bytes:
        made.append(tex)
        return b"%PDF-1.4 invented"

    monkeypatch.setattr("medici.resume.edit.edit.compile_pdf", compile_pdf)
    client = start(replace(demo_stages(delay=0), resume=_resume()))
    path = "/api/profile/preview.pdf"
    if page == "role":
        draft = client.post("/api/listings/1/drafts/resume", {"replace": True})
        assert draft.status == 201
        # The saved draft keeps its one flat list.
        assert draft.json["draft"]["content"]["skills"] == ["Python", "SQL", "Flask", "Git"]
        path = "/api/listings/1/resume.pdf"
    assert client.get(path).status == 200
    assert r"\textbf{Languages}{: Python, SQL}" in made[0]
    assert r"\textbf{Frameworks}{: Flask}" in made[0]
    assert r"\textbf{Developer Tools}{: Git}" in made[0]
