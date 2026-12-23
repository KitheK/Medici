"""Read a secret from the environment, or from a file that a host's secret store mounts.

``NAME`` holds the value itself; ``NAME_FILE`` names a file holding it (the convention of Docker,
Kubernetes and systemd credentials). Setting both is refused, so it is always clear which one is
in use. There is never a default, and error messages name the variable but never the value or
the file's contents.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path


class SecretError(RuntimeError):
    """A secret is missing, unreadable or too weak."""


def read_secret(name: str, *, env: Mapping[str, str] | None = None, min_bytes: int = 1) -> bytes:
    """The secret's bytes, without the trailing newline a mounted file usually ends with."""
    settings = os.environ if env is None else env
    file_var = name + "_FILE"
    direct, file_path = settings.get(name), settings.get(file_var)
    if direct and file_path:
        raise SecretError(f"set {name} or {file_var}, not both")
    if file_path:
        try:
            raw = Path(file_path).read_bytes()
        except OSError:
            raise SecretError(f"{file_var} names a file that cannot be read") from None
        value = raw.rstrip(b"\r\n")
    else:
        value = (direct or "").encode("utf-8")
    if not value.strip():
        raise SecretError(f"{name} (or {file_var}) must be set; there is no default")
    if len(value) < min_bytes:
        raise SecretError(f"{name} is too short: it must be at least {min_bytes} bytes")
    return value
