"""Where logo files are kept."""

from __future__ import annotations

import stat
import sys
from pathlib import Path

import pytest

from medici.logos.folder import DIRECTORY_ENV, Folder, default_directory, logo_name, note_name
from tests.logos.test_logo_source import ico, png

PNG = png(64)


@pytest.fixture
def folder(tmp_path) -> Folder:
    return Folder(tmp_path / "logos")


def test_a_file_name_never_holds_the_company_or_its_address():
    for text in ("../../etc/passwd", "C:\\Windows", "Brightloom Analytics", "a\0b"):
        for name in (note_name(text), logo_name(text)):
            assert set(name.rsplit(".", 1)[0]) <= set("0123456789abcdef")
    assert note_name(" Brightloom  ANALYTICS ") == note_name("Brightloom Analytics")
    assert note_name("Brightloom") != note_name("Oakmoss")


@pytest.mark.parametrize("company", ["", "   ", "!!!", "\0", "x" * 101, None])
def test_what_cannot_be_a_company_has_no_file(company):
    assert note_name(company) is None


def test_a_logo_is_kept_and_read_with_its_type(folder, tmp_path):
    name = logo_name("brightloom.example")
    assert folder.read(name) is None
    folder.write(name, PNG)
    assert folder.read(name) == ("image/png", PNG)
    folder.write(name, ico())
    assert folder.read(name) == ("image/x-icon", ico())
    assert [path.name for path in (tmp_path / "logos").iterdir()] == [name]
    if sys.platform != "win32":
        assert stat.S_IMODE((tmp_path / "logos").stat().st_mode) == 0o700


def test_a_file_changed_to_something_else_is_not_served(folder, tmp_path):
    name = logo_name("brightloom.example")
    folder.write(name, PNG)
    (tmp_path / "logos" / name).write_bytes(b"<svg><script/></svg>")
    assert folder.read(name) is None


def test_clearing_deletes_medicis_files_and_leaves_others_alone(folder, tmp_path):
    folder.write(logo_name("brightloom.example"), PNG)
    folder.write(note_name("Brightloom"), b"{}")
    (tmp_path / "logos" / ".new-logo-half").write_bytes(b"left by a crash")
    (tmp_path / "logos" / "holiday.png").write_bytes(PNG)
    assert folder.clear() == 0
    assert [path.name for path in (tmp_path / "logos").iterdir()] == ["holiday.png"]


def test_the_folder_is_the_accounts_own(monkeypatch, tmp_path):
    monkeypatch.setenv(DIRECTORY_ENV, str(tmp_path / "here"))
    assert default_directory() == tmp_path / "here"
    monkeypatch.delenv(DIRECTORY_ENV)
    assert Path.cwd() not in [default_directory(), *default_directory().parents]
