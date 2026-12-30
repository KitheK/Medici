"""Logo files on this computer, outside the repository and the database.

``.logo`` is the image of one web address, and ``.site`` a note of what is known about one company.
Both names come from an untrusted posting, so a file is named after a hash.
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

from medici.logos.images import image_type

DIRECTORY_ENV = "MEDICI_LOGOS_DIR"
MAX_NAME = 100
# Logos of companies whose site does not answer programs, each taken from the company's own pages.
# bmo.com: https://bmo.wd3.myworkdayjobs.com/Campus/assets/logo, 2026-12-30.
BUILT_IN = {"bmo.com": "bmo.com.jpg"}
_HALF_WRITTEN = ".new-logo-"
# Only files with these names are ever deleted, in case the folder holds anything else.
_OURS = re.compile(rf"[0-9a-f]{{64}}\.(?:logo|site)|{re.escape(_HALF_WRITTEN)}.*")


def default_directory() -> Path:
    """The account's own folder: never the working folder, which may be a repository."""
    chosen = os.environ.get(DIRECTORY_ENV)
    if chosen:
        return Path(chosen)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / "Medici" / "logos"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Medici" / "logos"
    base = os.environ.get("XDG_CACHE_HOME", "")
    return (Path(base) if os.path.isabs(base) else Path.home() / ".cache") / "medici" / "logos"


def clean_name(company: object) -> str:
    """The name on one line, or "" when it is too long, or has no letter or digit, to be one."""
    if not isinstance(company, str):
        return ""
    name = " ".join("".join(c if c.isprintable() else " " for c in company).split())
    return name if len(name) <= MAX_NAME and any(c.isalnum() for c in name) else ""


def _hashed(text: str, ending: str) -> str:
    return hashlib.sha256(text.casefold().encode("utf-8", "replace")).hexdigest() + ending


def note_name(company: object) -> str | None:
    name = clean_name(company)
    return _hashed(name, ".site") if name else None


def logo_name(domain: str) -> str:
    return _hashed(domain, ".logo")


def built_in(domain: str) -> bytes | None:
    """The logo that comes with Medici, or None."""
    name = BUILT_IN.get(domain)
    try:
        return (Path(__file__).parent / "built_in" / name).read_bytes() if name else None
    except OSError:  # installed without it: then it is looked for like any other
        return None


class Folder:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def exists(self) -> bool:
        return self._directory.is_dir()

    def read(self, name: str) -> tuple[str, bytes] | None:
        """The logo and its type, or None. The file may have changed, so it is checked again."""
        try:
            data = (self._directory / name).read_bytes()
        except OSError:
            return None
        kind = image_type(data)
        return None if kind is None else (kind, data)

    def read_note(self, name: str) -> bytes | None:
        try:
            return (self._directory / name).read_bytes()
        except OSError:
            return None

    def names(self, ending: str) -> list[str]:
        found = self._directory.iterdir() if self.exists() else ()
        return [path.name for path in found if _OURS.fullmatch(path.name) and path.suffix == ending]

    def write(self, name: str, data: bytes) -> None:
        self._directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(prefix=_HALF_WRITTEN, dir=self._directory)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(data)
            os.replace(temporary, self._directory / name)
        except OSError:
            Path(temporary).unlink(missing_ok=True)
            raise

    def drop_logos_but(self, wanted: set[str]) -> None:
        for name in self.names(".logo"):
            if name not in wanted:
                (self._directory / name).unlink(missing_ok=True)

    def clear(self) -> int:
        """Delete every file of Medici's here. Returns how many could not be deleted."""
        left = 0
        for path in self._directory.iterdir() if self.exists() else ():
            if _OURS.fullmatch(path.name):
                try:
                    path.unlink(missing_ok=True)
                except OSError:  # one file in use must not keep the others
                    left += 1
        return left
