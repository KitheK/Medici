"""No secrets or databases in the repository, and SQL is never built from text."""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Built from pieces so this file does not match itself.
_SECRET_PATTERNS = {
    "Anthropic key": re.compile("sk-" + r"ant-[A-Za-z0-9_\-]{20,}"),
    "GitHub token": re.compile("gh" + r"[pousr]_[A-Za-z0-9]{30,}"),
    "AWS access key": re.compile("AK" + r"IA[0-9A-Z]{16}"),
    "private key": re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY-----"),
    "database URL with a password": re.compile(r"postgres(?:ql)?://[^\s:/@]+:[^\s@/]+@"),
}
_BINARY = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".ico", ".woff", ".woff2", ".zip"}


def _tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [ROOT / name for name in out.split("\0") if name]


def test_no_tracked_file_holds_a_secret():
    found = []
    for path in _tracked_files():
        if path.suffix.lower() in _BINARY or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        found += [
            (path.relative_to(ROOT).as_posix(), kind)
            for kind, p in _SECRET_PATTERNS.items()
            if p.search(text)
        ]
    assert found == []


def test_no_database_or_env_file_is_tracked():
    banned = re.compile(r"(\.db|\.sqlite3?|\.env(\..+)?)$")
    tracked = [p.relative_to(ROOT).as_posix() for p in _tracked_files()]
    assert [name for name in tracked if banned.search(Path(name).name)] == []


def test_gitignore_keeps_secrets_and_data_out():
    lines = set((ROOT / ".gitignore").read_text(encoding="utf-8").split())
    assert {".env", ".env.*", "*.db", "*.sqlite3", "/data/"} <= lines


def _sql_calls(tree: ast.AST):
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"execute", "executemany", "executescript"}
            and node.args
        ):
            yield node


def _built_from_text(arg: ast.expr) -> bool:
    """An f-string, a `+` or `%` join, or a `.format()` call: SQL put together from values."""
    if isinstance(arg, ast.JoinedStr | ast.BinOp):
        return True
    return (
        isinstance(arg, ast.Call)
        and isinstance(arg.func, ast.Attribute)
        and (arg.func.attr in {"format", "join", "replace"})
    )


def test_sql_is_never_built_from_text():
    """Values reach the database only as bound parameters (`?` or `%s`)."""
    offenders = []
    for path in sorted((ROOT / "src" / "medici").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        offenders += [
            f"{path.relative_to(ROOT).as_posix()}:{call.lineno}"
            for call in _sql_calls(tree)
            if _built_from_text(call.args[0])
        ]
    assert offenders == []


def test_the_check_catches_built_sql():
    tree = ast.parse(
        'conn.execute(f"SELECT * FROM t WHERE name = {name}")\n'
        'conn.execute("SELECT * FROM t WHERE id = " + str(x))\n'
        'conn.execute("SELECT {}".format(x))\n'
        'conn.execute("SELECT * FROM t WHERE id = ?", (x,))\n'
    )
    assert [_built_from_text(call.args[0]) for call in _sql_calls(tree)] == [
        True,
        True,
        True,
        False,
    ]
