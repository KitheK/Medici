"""compile_pdf without TeX: command, environment, limits and errors, using a stand-in program."""

from __future__ import annotations

import logging
import os
import sys
import tempfile
import time
import traceback
import zlib
from pathlib import Path

import pytest

from medici.resume.compile import compiler
from medici.resume.compile.compiler import CompileError, Engine, PageLimitError, compile_pdf

_SECRET = "Quillon Fabricant quillon@example.test"


def _pdf(pages: int, *, packed: bool = False) -> bytes:
    objects = b"<< /Type /Pages /Count %d >>" % pages + b"<< /Type /Page /Parent 1 0 R >>" * pages
    if packed:
        data = zlib.compress(objects)
        head = b"9 0 obj << /Type /ObjStm /Filter /FlateDecode /Length %d >>" % len(data)
        objects = head + b"\nstream\n" + data + b"\nendstream endobj"
    return b"%PDF-1.5\n" + objects + b"\n%%EOF\n"


@pytest.fixture
def fake_tex(tmp_path, monkeypatch):
    """Use a Python script as the compiler, and keep temporary folders where we can see them."""
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))

    def install(body: str) -> Path:
        script = tmp_path / "fake_tex.py"
        script.write_text("import os, subprocess, sys, time\n" + body, encoding="utf-8")
        engine = Engine(argv=(sys.executable, str(script)), miktex=False)
        monkeypatch.setattr(compiler, "find_engine", lambda: engine)
        return scratch

    return install


def _writes(pdf: bytes) -> str:
    return f"open('resume.pdf', 'wb').write({pdf!r})\n"


# --- command and environment -------------------------------------------------


def test_miktex_command_turns_off_shell_and_package_installer():
    command = compiler.build_command(Engine(argv=("pdflatex",), miktex=True))
    assert "-disable-write18" in command
    assert "-disable-installer" in command
    assert "-dont-parse-first-line" in command
    assert "-halt-on-error" in command
    assert command[-1] == "resume.tex"


def test_texlive_command_turns_off_shell():
    command = compiler.build_command(Engine(argv=("pdflatex",), miktex=False))
    assert "-no-shell-escape" in command
    assert "-no-parse-first-line" in command
    assert "-halt-on-error" in command


def test_environment_limits_files_and_drops_the_callers_variables(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setenv("TEXINPUTS", "/somewhere/else")
    env = compiler.build_environment(Engine(argv=("/opt/tex/pdflatex",), miktex=False), tmp_path)
    assert "ANTHROPIC_API_KEY" not in env
    assert "TEXINPUTS" not in env
    assert env["openin_any"] == env["openout_any"] == "p"
    assert env["shell_escape"] == "f"
    assert env["MIKTEX_CORE_ALLOWUNSAFEINPUTFILES"] == "false"
    assert env["MIKTEX_CORE_ALLOWUNSAFEOUTPUTFILES"] == "false"
    assert env["TEMP"] == env["TMP"] == env["TMPDIR"] == str(tmp_path)


def test_compiler_in_the_current_folder_is_never_used(monkeypatch, tmp_path):
    name = "pdflatex.exe" if os.name == "nt" else "pdflatex"
    (tmp_path / name).write_bytes(b"")
    (tmp_path / name).chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join([".", ""]))
    with pytest.raises(CompileError, match="pdflatex was not found"):
        compiler.find_engine()


def test_miktex_is_recognised_by_its_own_tools(monkeypatch, tmp_path):
    suffix = ".exe" if os.name == "nt" else ""
    for name in ("pdflatex", "initexmf"):
        (tmp_path / (name + suffix)).write_bytes(b"")
        (tmp_path / (name + suffix)).chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    assert compiler.find_engine().miktex
    (tmp_path / ("initexmf" + suffix)).unlink()
    assert not compiler.find_engine().miktex


# --- page counting -----------------------------------------------------------


@pytest.mark.parametrize("packed", [False, True])
@pytest.mark.parametrize("pages", [0, 1, 2, 3])
def test_count_pages(pages, packed):
    assert compiler.count_pages(_pdf(pages, packed=packed)) == pages


def test_count_pages_refuses_an_oversized_compressed_block():
    data = zlib.compress(b" " * (compiler.MAX_PDF_BYTES + 1))
    pdf = b"%PDF-1.5 << /Type /ObjStm >>\nstream\n" + data + b"\nendstream %%EOF"
    with pytest.raises(CompileError):
        compiler.count_pages(pdf)


# --- running -----------------------------------------------------------------


@pytest.mark.integration
def test_returns_the_pdf_and_removes_the_folder(fake_tex):
    scratch = fake_tex("assert open('resume.tex', encoding='utf-8').read() == 'é\\n'\n"
                       + _writes(_pdf(1)))
    assert compile_pdf("é\n") == _pdf(1)
    assert list(scratch.iterdir()) == []


@pytest.mark.integration
@pytest.mark.parametrize(
    ("body", "message"),
    [
        (_writes(_pdf(2)), "more than one page"),
        (_writes(_pdf(0)), "no pages"),
        (_writes(b"not a pdf"), "not a complete PDF"),
        (_writes(_pdf(1)) + "sys.exit(1)\n", "could not be compiled"),
        ("", "no PDF"),
    ],
)
def test_bad_results_are_errors(fake_tex, body, message):
    scratch = fake_tex(body)
    with pytest.raises(CompileError, match=message):
        compile_pdf("x")
    assert list(scratch.iterdir()) == []


@pytest.mark.integration
def test_callers_can_tell_a_long_resume_from_other_failures(fake_tex):
    fake_tex(_writes(_pdf(2)))
    with pytest.raises(PageLimitError):
        compile_pdf("x")
    fake_tex("sys.exit(1)\n")
    with pytest.raises(CompileError) as caught:
        compile_pdf("x")
    assert not isinstance(caught.value, PageLimitError)


@pytest.mark.integration
def test_oversized_pdf_is_an_error(fake_tex, monkeypatch):
    monkeypatch.setattr(compiler, "MAX_PDF_BYTES", 50)
    fake_tex(_writes(_pdf(1)))
    with pytest.raises(CompileError, match="too large"):
        compile_pdf("x")


def test_oversized_source_is_refused_before_anything_runs(monkeypatch):
    monkeypatch.setattr(compiler, "find_engine", lambda: pytest.fail("must not run"))
    with pytest.raises(CompileError, match="too large"):
        compile_pdf("é" * (compiler.MAX_TEX_BYTES // 2 + 1))


@pytest.mark.integration
def test_runaway_output_is_stopped_early(fake_tex, monkeypatch):
    monkeypatch.setattr(compiler, "MAX_WORK_BYTES", 200_000)
    fake_tex("f = open('resume.log', 'wb', buffering=0)\n"
             "while True:\n    f.write(b'x' * 1000); time.sleep(0.0005)\n")
    started = time.monotonic()
    with pytest.raises(CompileError, match="too much output"):
        compile_pdf("x", timeout_s=60)
    assert time.monotonic() - started < 30


_HEARTBEAT = (
    "import sys, time\\n"
    "while True:\\n"
    "    open(sys.argv[1], 'a').write('x'); time.sleep(0.05)\\n"
)


def _spawns_child(beat: Path) -> str:
    return (
        f"subprocess.Popen([sys.executable, '-c', \"{_HEARTBEAT}\", {str(beat)!r}])\n"
        f"while not os.path.exists({str(beat)!r}): time.sleep(0.02)\n"
    )


def _assert_stopped(beat: Path) -> None:
    size = beat.stat().st_size
    assert size > 0
    time.sleep(0.5)
    assert beat.stat().st_size == size


@pytest.mark.integration
def test_timeout_kills_the_compiler_and_its_children(fake_tex, tmp_path):
    beat = tmp_path / "beat"
    scratch = fake_tex(_spawns_child(beat) + "time.sleep(600)\n")
    started = time.monotonic()
    with pytest.raises(CompileError, match="time limit"):
        compile_pdf("x", timeout_s=5)
    assert time.monotonic() - started < 20
    _assert_stopped(beat)
    assert list(scratch.iterdir()) == []


@pytest.mark.integration
def test_children_left_behind_by_a_successful_run_are_killed(fake_tex, tmp_path):
    beat = tmp_path / "beat"
    fake_tex(_spawns_child(beat) + _writes(_pdf(1)))
    assert compile_pdf("x") == _pdf(1)
    _assert_stopped(beat)


def test_a_compiler_that_cannot_start_is_a_compile_error(monkeypatch, tmp_path):
    engine = Engine(argv=(str(tmp_path / "absent"),), miktex=False)
    monkeypatch.setattr(compiler, "find_engine", lambda: engine)
    with pytest.raises(CompileError, match="could not be started"):
        compile_pdf("x")


def test_a_full_or_missing_temporary_folder_is_a_compile_error(monkeypatch, tmp_path):
    engine = Engine(argv=(sys.executable,), miktex=False)
    monkeypatch.setattr(compiler, "find_engine", lambda: engine)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "absent"))
    with pytest.raises(CompileError, match="temporary resume files") as caught:
        compile_pdf("x")
    assert caught.value.__context__ is None


def test_the_real_home_folder_is_not_given_to_the_compiler(tmp_path):
    env = compiler.build_environment(Engine(argv=("/opt/tex/pdflatex",), miktex=False), tmp_path)
    assert env["HOME"] == str(tmp_path)
    assert "USERPROFILE" not in env


# --- privacy -----------------------------------------------------------------


def _assert_private(error: BaseException, caplog, capfd) -> None:
    shown = "".join(traceback.format_exception(error)) + repr(error) + caplog.text
    out, err = capfd.readouterr()
    assert "Quillon" not in shown + out + err
    # No hidden exception still holds the text either.
    assert error.__cause__ is None
    assert error.__context__ is None


@pytest.mark.privacy
@pytest.mark.integration
def test_compiler_output_never_reaches_errors_logs_or_the_terminal(fake_tex, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    fake_tex("text = open('resume.tex', encoding='utf-8').read()\n"
             "print(text, flush=True); print(text, file=sys.stderr, flush=True)\n"
             "open('resume.log', 'w').write(text); sys.exit(1)\n")
    with pytest.raises(CompileError) as caught:
        compile_pdf(_SECRET)
    _assert_private(caught.value, caplog, capfd)


@pytest.mark.privacy
def test_text_that_cannot_be_encoded_is_not_echoed(caplog, capfd):
    with pytest.raises(CompileError) as caught:
        compile_pdf(_SECRET + "\ud800")
    _assert_private(caught.value, caplog, capfd)
