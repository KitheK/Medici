"""The text of a PDF, read by pypdf in a process of its own (E5-9).

A PDF is a program's worth of structure from a stranger. So it is parsed in a separate Python that
is killed at a time limit, may use only so much memory, gets none of Medici's environment (keys) and
answers with text alone. The file goes in through a pipe and is never on the disk. What the process
complains about is thrown away, because it could quote the file.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from medici.profile.read_file import Unreadable

SECONDS = 15.0
MEMORY = 512 * 1024 * 1024
MAX_PAGES = 10
NEEDS = "pypdf>=7.4.2,<8"  # as in pyproject.toml; older ones can be made to use up memory or time

_CHILD = Path(__file__).with_name("pdf_process.py")
_MESSAGES = {
    "locked": "This PDF is locked with a password. Save a copy without the password, then choose"
    " that one.",
    "too_much": "This PDF needs far more memory than a resume should, so Medici stopped reading"
    " it. Paste the text of your resume instead.",
}
_DAMAGED = (
    "This PDF is damaged, so Medici cannot read it. Save it again, or paste the text instead."
)
_TOO_LONG = (
    "This PDF took too long to read, so Medici stopped. Paste the text of your resume instead."
)
_MISSING = (
    "Reading a PDF needs pypdf, which is not installed yet. Stop Medici, run this command, then"
    f' start Medici again: python -m pip install "{NEEDS}"'
)


def read_pdf(data: bytes, enough: int) -> tuple[str, bool]:
    """The text in the order of the file, and whether some pages were left out."""
    library = _library()
    command = [sys.executable, "-I", "-S", "-B", str(_CHILD), str(library)]
    command += [str(MEMORY), str(MAX_PAGES), str(enough), str(int(SECONDS) + 1)]
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        done = subprocess.run(
            command,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_environment(),
            cwd=_CHILD.parent,
            timeout=SECONDS,
            check=False,
            **options,
        )
    except subprocess.TimeoutExpired:
        raise Unreadable(_TOO_LONG) from None
    except OSError:
        raise Unreadable("Medici could not start its PDF reader. Paste the text instead.") from None
    try:
        answer = json.loads(done.stdout)
        state, text, more = answer["state"], answer["text"], answer["more"]
    except (ValueError, KeyError, TypeError):  # it was stopped, or fell over
        raise Unreadable(_DAMAGED) from None
    if state != "ok":
        raise Unreadable(_MESSAGES.get(state, _DAMAGED))
    return text, more


def _environment() -> dict[str, str]:
    """No keys and no settings. Windows cannot start Python without its own folder."""
    if sys.platform == "win32":
        return {"SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows")}
    return {}


def _library() -> Path:
    """The folder that holds pypdf. The separate process looks nowhere else."""
    spec = importlib.util.find_spec("pypdf")
    if spec is None or not spec.origin or not _new_enough():
        raise Unreadable(_MISSING)
    return Path(spec.origin).resolve().parents[1]


def _new_enough() -> bool:
    try:
        have = importlib.metadata.version("pypdf")
    except importlib.metadata.PackageNotFoundError:
        return False
    low, high = (tuple(map(int, part.split("."))) for part in re.findall(r"[\d.]+", NEEDS))
    return low <= tuple(map(int, re.findall(r"\d+", have)[:3])) < high
