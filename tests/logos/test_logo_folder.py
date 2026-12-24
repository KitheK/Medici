"""Where logo files are kept, and when they go."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

from medici.logos.folder import DIRECTORY_ENV, Folder, default_directory, file_name

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40


@pytest.fixture
def folder(tmp_path) -> Folder:
    return Folder(tmp_path / "logos")


def test_a_file_name_never_holds_the_company():
    for company in ("../../etc/passwd", "C:\\Windows", "Brightloom Analytics", "a\0b"):
        name = file_name(company)
        assert name is not None and set(name.removesuffix(".logo")) <= set("0123456789abcdef")
    assert file_name(" Brightloom  ANALYTICS ") == file_name("Brightloom Analytics")
    assert file_name("Brightloom") != file_name("Oakmoss")


@pytest.mark.parametrize("company", ["", "   ", "!!!", "\0", "x" * 101, None])
def test_what_cannot_be_a_company_has_no_file(company):
    assert file_name(company) is None


def test_a_logo_is_kept_and_read_with_its_type(folder, tmp_path):
    name = file_name("Brightloom")
    assert folder.read(name) is None
    folder.write(name, PNG)
    assert folder.read(name) == ("image/png", PNG)
    assert [path.name for path in (tmp_path / "logos").iterdir()] == [name]
    if sys.platform != "win32":
        assert stat.S_IMODE((tmp_path / "logos").stat().st_mode) == 0o700


def test_a_file_changed_to_something_else_is_not_served(folder, tmp_path):
    name = file_name("Brightloom")
    folder.write(name, PNG)
    (tmp_path / "logos" / name).write_bytes(b"<svg><script/></svg>")
    assert folder.read(name) is None


def test_only_logos_of_live_companies_are_kept_and_other_files_are_left_alone(folder, tmp_path):
    folder.write(file_name("Brightloom"), PNG)
    folder.write(file_name("Oakmoss"), PNG)
    (tmp_path / "logos" / ".new-logo-half").write_bytes(b"left by a crash")
    (tmp_path / "logos" / "holiday.png").write_bytes(PNG)
    folder.keep_only({file_name("Oakmoss")})
    left = {path.name for path in (tmp_path / "logos").iterdir()}
    assert left == {file_name("Oakmoss"), "holiday.png"}


def test_tidying_a_folder_that_is_not_there_is_no_problem(folder):
    folder.keep_only(set())
    assert not folder.exists()


def test_everything_can_be_deleted_but_only_logos_are(folder, tmp_path):
    assert folder.clear() == 0  # no folder yet
    folder.write(file_name("Brightloom"), PNG)
    (tmp_path / "logos" / ".new-logo-half").write_bytes(b"left by a crash")
    (tmp_path / "logos" / "holiday.png").write_bytes(PNG)
    assert folder.clear() == 0
    assert [path.name for path in (tmp_path / "logos").iterdir()] == ["holiday.png"]


def test_a_logo_that_cannot_be_deleted_is_counted_and_the_rest_go(folder, tmp_path, monkeypatch):
    folder.write(file_name("Brightloom"), PNG)
    folder.write(file_name("Oakmoss"), PNG)
    stuck, unlink = file_name("Brightloom"), Path.unlink

    def refuse(self, **options):
        if self.name == stuck:
            raise PermissionError
        unlink(self, **options)

    monkeypatch.setattr(Path, "unlink", refuse)
    assert folder.clear() == 1
    assert [path.name for path in (tmp_path / "logos").iterdir()] == [stuck]


def test_the_folder_is_the_accounts_own(monkeypatch, tmp_path):
    monkeypatch.setenv(DIRECTORY_ENV, str(tmp_path / "chosen"))
    assert default_directory() == tmp_path / "chosen"
    monkeypatch.delenv(DIRECTORY_ENV)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    found = default_directory()
    assert found.is_relative_to(tmp_path) and found.name == "logos"
    monkeypatch.setenv("XDG_CACHE_HOME", "relative")
    assert default_directory().is_absolute()
    assert not default_directory().is_relative_to(os.getcwd())
