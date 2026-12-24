"""One small file for each key, readable only by the person whose key it is.

Windows encrypts each key for the account (DPAPI). Elsewhere the file's permissions let only its
owner read it. No error, log line or repr here holds any part of a key.
"""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

DIRECTORY_ENV = "MEDICI_KEYS_DIR"
_HALF_SAVED = ".new-"

Convert = Callable[[bytes], bytes]


class KeyStoreError(RuntimeError):
    """A key could not be read or saved. The message says neither the key nor the cause."""


def default_directory() -> Path:
    """The account's own settings folder: never the working folder, which may be a repository."""
    chosen = os.environ.get(DIRECTORY_ENV)
    if chosen:
        return Path(chosen)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / "Medici" / "keys"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Medici" / "keys"
    base = os.environ.get("XDG_CONFIG_HOME", "")
    return (Path(base) if os.path.isabs(base) else Path.home() / ".config") / "medici" / "keys"


def _as_is(raw: bytes) -> bytes:
    return raw


def _platform_protection() -> tuple[Convert, Convert]:
    if sys.platform == "win32":
        from medici.settings import dpapi

        return dpapi.protect, dpapi.unprotect
    return _as_is, _as_is


class KeyStore:
    def __init__(
        self,
        directory: Path,
        *,
        protect: Convert | None = None,
        unprotect: Convert | None = None,
    ) -> None:
        self._directory = directory
        usual_protect, usual_unprotect = _platform_protection()
        self._protect = protect or usual_protect
        self._unprotect = unprotect or usual_unprotect

    def _path(self, name: str) -> Path:
        return self._directory / f"{name}.key"

    def read(self, name: str) -> str | None:
        """The key, or None when there is none. Raises when there is one that cannot be read."""
        try:
            return self._unprotect(self._path(name).read_bytes()).decode("utf-8")
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise KeyStoreError(f"the stored {name} key cannot be read") from None

    def write(self, name: str, value: str) -> None:
        """Save the key, replacing any there."""
        self._place(name, value, os.replace)

    def create(self, name: str, value: str) -> bool:
        """Save the key only if there is none, even if two ask at once. False when there was one."""
        # A rename on Windows, and a link elsewhere, fails when the name is taken.
        try:
            self._place(name, value, os.rename if sys.platform == "win32" else os.link)
        except FileExistsError:
            return False
        return True

    def has(self, name: str) -> bool:
        """Whether there is a file for this key, even one that cannot be read."""
        return self._path(name).is_file()

    def delete(self, name: str) -> None:
        """Delete the key, and what a crash left half saved: that may be a copy of it."""
        try:
            self._path(name).unlink(missing_ok=True)
            for path in self._directory.glob(f"{_HALF_SAVED}*"):
                path.unlink(missing_ok=True)
        except OSError:
            raise KeyStoreError(f"the {name} key could not be removed") from None

    def _place(self, name: str, value: str, put: Callable[[str, Path], None]) -> None:
        temporary = ""
        try:
            protected = self._protect(value.encode("utf-8"))
            self._directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            # mkstemp makes a file only its owner can read, whatever the umask is.
            handle, temporary = tempfile.mkstemp(prefix=_HALF_SAVED, dir=self._directory)
            with os.fdopen(handle, "wb") as file:
                file.write(protected)
                file.flush()
                os.fsync(file.fileno())
            put(temporary, self._path(name))
        except FileExistsError:
            if temporary:
                raise  # the name is taken, which `create` expects
            raise KeyStoreError(f"the {name} key could not be saved") from None
        except (OSError, ValueError):
            raise KeyStoreError(f"the {name} key could not be saved") from None
        finally:
            if temporary:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass  # it was moved into place
