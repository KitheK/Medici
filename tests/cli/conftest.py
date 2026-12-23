"""The review command writes its resume PDF under ``data/resumes`` in the current folder unless
told otherwise, so every CLI test runs from a fresh temporary folder and leaves nothing behind."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _in_a_temporary_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
