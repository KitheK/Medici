"""A PDF is read by another process, with limits. Everyone here is invented."""

from __future__ import annotations

import io
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest
import resume_files as made

from medici.profile import read_pdf
from medici.profile.read_file import Unreadable, read_file

MARKER = "Zanzibariform"


def refusal(data: bytes) -> str:
    with pytest.raises(Unreadable) as caught:
        read_file(data)
    assert MARKER not in str(caught.value)
    return str(caught.value)


@pytest.mark.integration
def test_lines_and_bullets_come_out_in_order():
    page = made.page(
        "Wren Talbot", "Larkspur Mill (Truro)", "• Tested the café’s first-floor looms"
    )
    found = read_file(made.pdf(page, made.page("Skills"), packed=True))
    assert (found.kind, found.shortened) == ("pdf", False)
    assert found.text.split("\n") == [
        "Wren Talbot",
        "Larkspur Mill (Truro)",
        "• Tested the café’s first-floor looms",
        "Skills",
    ]


@pytest.mark.integration
def test_ten_pages_are_read_and_the_rest_is_said_to_be_left_out():
    found = read_file(made.pdf(*(made.page(f"Page {n}") for n in range(1, 13))))
    assert found.shortened and found.text.endswith("Page 10")


@pytest.mark.integration
@pytest.mark.parametrize(
    ("data", "said"),
    [
        (made.pdf(b"0 0 10 10 re f"), "probably a scan"),
        (made.pdf(made.page(MARKER))[:200], "damaged"),
        (b"%PDF-1.7\n" + MARKER.encode() * 20, "damaged"),
    ],
)
def test_a_pdf_that_cannot_be_read_says_why(data, said):
    assert said in refusal(data)


def locked(password: str) -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(made.pdf(made.page("Wren Talbot")))))
    writer.encrypt(password, owner_password="owner", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.integration
def test_a_password_is_asked_for_only_when_opening_needs_one():
    assert "locked with a password" in refusal(locked("secret"))
    assert read_file(locked("")).text == "Wren Talbot"


@pytest.mark.integration
def test_a_page_that_unpacks_to_a_huge_one_stops():
    start = time.monotonic()
    assert "far more memory" in refusal(made.pdf(b" " * 100_000_000, packed=True))
    assert time.monotonic() - start < read_pdf.SECONDS + 5


@pytest.mark.integration
def test_the_process_is_stopped_at_the_time_limit(monkeypatch):
    monkeypatch.setattr(read_pdf, "SECONDS", 1.0)
    slow = b"BT /F1 9 Tf " + b"(a) Tj " * 3_000_000 + b"ET"
    start = time.monotonic()
    assert "took too long" in refusal(made.pdf(slow, packed=True))
    assert time.monotonic() - start < 5


@pytest.mark.privacy
def test_the_process_gets_no_keys_no_file_and_its_complaints_go_nowhere(monkeypatch, capfd):
    seen = {}

    def fake(command, **options):
        seen.update(options, command=command)
        return subprocess.CompletedProcess(command, 1, stdout=b"")

    monkeypatch.setenv("ANTHROPIC_API_KEY", MARKER)
    monkeypatch.setattr(read_pdf.subprocess, "run", fake)
    data = made.pdf(made.page(MARKER))
    assert "damaged" in refusal(data)
    assert seen["input"] == data and seen["stderr"] == subprocess.DEVNULL
    assert set(seen["env"]) <= {"SYSTEMROOT"}
    assert MARKER not in " ".join(seen["command"])
    assert "-I" in seen["command"] and seen["timeout"] <= 15
    assert capfd.readouterr() == ("", "")


@pytest.mark.privacy
@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no limit on writing files")
def test_the_process_cannot_write_to_a_file(tmp_path):
    target = tmp_path / "left-behind"
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import pdf_process\n"
        "pdf_process.limit(512 * 1024 * 1024, 16)\n"
        "with open(sys.argv[2], 'w') as file: file.write('a')"
    )
    folder = Path(read_pdf.__file__).parent
    done = subprocess.run(
        [sys.executable, "-B", "-c", code, str(folder), str(target)],
        stderr=subprocess.PIPE,
        timeout=60,
    )
    assert done.returncode != 0 and b"File too large" in done.stderr
    assert target.read_bytes() == b""


@pytest.mark.parametrize("have", [None, "6.9.2", "7.4.1", "8.0.0"])
def test_without_the_library_the_command_to_install_it_is_named(monkeypatch, have):
    if have is None:
        monkeypatch.setattr(read_pdf.importlib.util, "find_spec", lambda _name: None)
    else:
        monkeypatch.setattr(read_pdf.importlib.metadata, "version", lambda _name: have)
    assert f'python -m pip install "{read_pdf.NEEDS}"' in refusal(made.pdf(made.page(MARKER)))


def test_the_message_names_the_version_the_project_asks_for():
    project = Path(__file__).parents[2] / "pyproject.toml"
    needed = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["dependencies"]
    assert needed == [read_pdf.NEEDS]


@pytest.mark.integration
def test_the_app_starts_without_the_library():
    code = (
        "import sys; sys.modules['pypdf'] = None\n"
        "import medici.api.app, medici.profile.read_file, medici.profile.read_pdf\n"
        "assert not any(name.startswith('pypdf.') for name in sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)
