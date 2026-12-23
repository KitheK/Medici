"""The review command writes its resume PDF to the current folder unless told otherwise, so
every CLI test runs from a fresh temporary folder and leaves nothing in the repository."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _in_a_temporary_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
