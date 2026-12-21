"""Compile a rendered resume to a one-page PDF with the local `pdflatex`.

Enforced for every run:

* shell escape is off, and so are MiKTeX's package downloads;
* the compiler sees a short, fixed list of environment variables, so no keys or TeX search paths;
* it works in a fresh temporary folder, deleted afterwards, and TeX refuses to write elsewhere;
* it and everything it started are killed at the time limit;
* source, working files and PDF each have a size cap;
* errors are fixed sentences: nothing TeX prints is read, logged or shown.

Not enforced. This is not an operating-system sandbox:

* The process could technically open a network connection. Nothing TeX is allowed to do here does.
* TeX can read some files outside the folder. MiKTeX blocks `\\input` of them but not `\\openin` or
  images. TeX Live's equivalent setting is passed but has not been tried.
* TeX may start its own font tools. With MiKTeX they save the fonts they draw (a first `$` needs
  one) in MiKTeX's own cache, and MiKTeX logs each run there. Neither holds document text.

So only compile text from `medici.resume.render`, which escapes every user value.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import time
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from medici.resume.compile.sandbox import run_limited

MAX_TEX_BYTES = 1_000_000
MAX_PDF_BYTES = 5_000_000
MAX_WORK_BYTES = 20_000_000

_FAILURES = {
    "failed": "the resume could not be compiled",
    "timeout": "compiling the resume passed the time limit",
    "too_much_output": "compiling the resume wrote too much output",
    "not_started": "pdflatex could not be started",
}


class CompileError(RuntimeError):
    """The PDF could not be made. The message never contains resume text."""


class PageLimitError(CompileError):
    """The resume compiled, but takes more than one page."""


@dataclass(frozen=True, slots=True)
class Engine:
    argv: tuple[str, ...]
    miktex: bool


def compile_pdf(tex: str, *, timeout_s: float = 30.0) -> bytes:
    """Return the one-page PDF for *tex*, or raise `CompileError`."""
    # Checked first: a UnicodeEncodeError would carry the whole resume with it.
    if any("\ud800" <= ch <= "\udfff" for ch in tex):
        raise CompileError("the resume contains text that cannot be encoded")
    source = tex.encode("utf-8")
    if len(source) > MAX_TEX_BYTES:
        raise CompileError("the resume source is too large")
    engine = find_engine()
    try:
        pdf = _run(engine, source, timeout_s)
    except OSError:
        pdf = None
    if pdf is None:  # raised here, not above, so the error does not carry the original one
        raise CompileError("the temporary resume files could not be used")
    pages = count_pages(pdf)
    if pages == 0:
        raise CompileError("the PDF has no pages")
    if pages > 1:
        raise PageLimitError("the resume takes more than one page")
    return pdf


def _run(engine: Engine, source: bytes, timeout_s: float) -> bytes:
    with _private_folder() as work:
        (work / "resume.tex").write_bytes(source)
        outcome = run_limited(
            build_command(engine),
            cwd=work,
            env=build_environment(engine, work),
            timeout_s=timeout_s,
            max_bytes=MAX_WORK_BYTES,
        )
        if outcome != "ok":
            raise CompileError(_FAILURES[outcome])
        return _read_pdf(work / "resume.pdf")


def find_engine() -> Engine:
    """Find `pdflatex` on PATH, ignoring the current folder and relative PATH entries."""
    suffix = ".exe" if sys.platform == "win32" else ""
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry)
        if not folder.is_absolute():
            continue
        found = shutil.which(str(folder / f"pdflatex{suffix}"))
        if found:
            # MiKTeX may be reached through a link, so look beside the real file as well.
            homes = {folder, Path(found).resolve().parent}
            miktex = any((home / f"initexmf{suffix}").exists() for home in homes)
            return Engine(argv=(found,), miktex=miktex)
    raise CompileError("pdflatex was not found; install MiKTeX or TeX Live")


def build_command(engine: Engine) -> list[str]:
    if engine.miktex:
        options = ["-disable-write18", "-disable-installer", "-dont-parse-first-line"]
    else:
        options = ["-no-shell-escape", "-no-parse-first-line"]
    return [
        *engine.argv,
        *options,
        "-interaction=batchmode",
        "-halt-on-error",
        "resume.tex",
    ]


def build_environment(engine: Engine, work: Path) -> dict[str, str]:
    """Everything the compiler may know about this machine. Nothing else is inherited."""
    env = {
        "TEMP": str(work),
        "TMP": str(work),
        "TMPDIR": str(work),
        # TeX Live: "paranoid" file access and no shell.
        "openin_any": "p",
        "openout_any": "p",
        "shell_escape": "f",
        # MiKTeX: the same rules, overriding the user's own settings.
        "MIKTEX_CORE_ALLOWUNSAFEINPUTFILES": "false",
        "MIKTEX_CORE_ALLOWUNSAFEOUTPUTFILES": "false",
    }
    if sys.platform == "win32":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
        # MiKTeX cannot draw a missing font without a home folder, so it gets a throwaway one.
        # (Not USERPROFILE: that also moves its font cache.)
        env["HOME"] = str(work)
    else:
        env["PATH"] = os.pathsep.join([str(Path(engine.argv[0]).parent), "/usr/bin", "/bin"])
        # MiKTeX keeps its packages under the home folder; TeX Live does not need it.
        env["HOME"] = os.environ.get("HOME", str(work)) if engine.miktex else str(work)
    return env


_STREAM = re.compile(rb"stream\r?\n(.*?)endstream", re.S)
_PAGE = re.compile(rb"/Type\s*/Page(?![A-Za-z])")


def count_pages(pdf: bytes) -> int:
    """Count page objects, including those pdfTeX packs into compressed object streams."""
    pages = 0
    end = 0
    for match in _STREAM.finditer(pdf):
        dictionary = pdf[end : match.start()]
        end = match.end()
        pages += len(_PAGE.findall(dictionary))
        if b"/ObjStm" in dictionary.rpartition(b"obj")[2]:
            pages += len(_PAGE.findall(_unpack(match.group(1))))
    return pages + len(_PAGE.findall(pdf[end:]))


def _unpack(data: bytes) -> bytes:
    unpacker = zlib.decompressobj()
    try:
        out = unpacker.decompress(data, MAX_PDF_BYTES)
        whole = unpacker.eof
    except zlib.error:
        whole = False
    if not whole:
        raise CompileError("the PDF could not be read back")
    return out


def _read_pdf(path: Path) -> bytes:
    if not path.is_file():
        raise CompileError("pdflatex produced no PDF")
    if path.stat().st_size > MAX_PDF_BYTES:
        raise CompileError("the PDF is too large")
    pdf = path.read_bytes()
    if not pdf.startswith(b"%PDF-") or b"%%EOF" not in pdf[-1024:]:
        raise CompileError("the result is not a complete PDF")
    return pdf


@contextmanager
def _private_folder() -> Iterator[Path]:
    """A folder only this user can open. Failing to delete it is an error: it holds a resume."""
    folder = Path(tempfile.mkdtemp(prefix="medici-resume-"))
    try:
        yield folder
    finally:
        # Windows can hold files for a moment after a killed process has gone.
        for _ in range(50):
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                break
            time.sleep(0.1)
        else:
            raise CompileError("the temporary resume files could not be deleted")
