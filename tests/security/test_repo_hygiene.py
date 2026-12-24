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


def _fixed_names(tree: ast.AST) -> set[str]:
    """Names whose every assignment in the file is fixed text: a string literal, or an f-string
    that only puts in other such names. Putting one of these into SQL adds no outside value."""
    values: dict[str, list[ast.expr]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                values.setdefault(target.id, []).append(value)
            else:  # unpacking or attributes: whatever it binds is not known to be fixed
                for inner in ast.walk(target):
                    if isinstance(inner, ast.Name):
                        values.setdefault(inner.id, []).append(ast.Name("?"))
    unknown = ast.Name("?")
    for node in ast.walk(tree):  # every other binding makes a name unknown
        if isinstance(
            node, ast.For | ast.AsyncFor | ast.comprehension | ast.withitem | ast.AugAssign
        ):
            target = getattr(node, "target", None) or getattr(node, "optional_vars", None)
            for inner in ast.walk(target) if target is not None else ():
                if isinstance(inner, ast.Name):
                    values.setdefault(inner.id, []).append(unknown)
        elif isinstance(node, ast.NamedExpr):
            values.setdefault(node.target.id, []).append(unknown)
        elif isinstance(node, ast.arg):
            values.setdefault(node.arg, []).append(unknown)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            values.setdefault(node.name, []).append(unknown)
        elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar) and node.name:
            values.setdefault(node.name, []).append(unknown)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            values.setdefault(node.rest, []).append(unknown)
        elif isinstance(node, ast.alias):
            values.setdefault((node.asname or node.name).partition(".")[0], []).append(unknown)

    fixed: set[str] = set()
    changed = True
    while changed:
        changed = False
        for name, assigned in values.items():
            if name not in fixed and all(_is_fixed(v, fixed) for v in assigned):
                fixed.add(name)
                changed = True
    return fixed


def _is_fixed(value: ast.expr, fixed: set[str]) -> bool:
    if isinstance(value, ast.Constant):
        return isinstance(value.value, str)
    if isinstance(value, ast.JoinedStr):
        return all(
            isinstance(part, ast.Constant)
            or (
                isinstance(part, ast.FormattedValue)
                and part.format_spec is None
                and isinstance(part.value, ast.Name)
                and part.value.id in fixed
            )
            for part in value.values
        )
    return False


def _built_from_text(arg: ast.expr, fixed: frozenset[str] = frozenset()) -> bool:
    """An f-string that puts in anything but fixed text, a `+` or `%` join, or a `.format()`,
    `.join()` or `.replace()` call: SQL put together from values."""
    if isinstance(arg, ast.JoinedStr):
        return not _is_fixed(arg, set(fixed))
    if isinstance(arg, ast.BinOp):
        return True
    return (
        isinstance(arg, ast.Call)
        and isinstance(arg.func, ast.Attribute)
        and (arg.func.attr in {"format", "join", "replace"})
    )


def test_sql_is_never_built_from_text():
    """Values reach the database only as bound parameters (`?` or `%s`). Table names held in
    fixed text may be put in with an f-string."""
    offenders = []
    for path in sorted((ROOT / "src" / "medici").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        fixed = frozenset(_fixed_names(tree))
        offenders += [
            f"{path.relative_to(ROOT).as_posix()}:{call.lineno}"
            for call in _sql_calls(tree)
            if _built_from_text(call.args[0], fixed)
        ]
    assert offenders == []


def test_the_check_catches_built_sql():
    source = (
        'TABLE = "checks"\n'
        'ALIAS = f"{TABLE}"\n'
        "def run(conn, name, x):\n"
        '    mine = "SELECT id FROM contacts WHERE id = ?"\n'
        '    conn.execute(f"SELECT * FROM t WHERE name = {name}")\n'
        '    conn.execute("SELECT * FROM t WHERE id = " + str(x))\n'
        '    conn.execute("SELECT {}".format(x))\n'
        '    conn.execute("SELECT * FROM t WHERE id = ?", (x,))\n'
        '    conn.execute(f"DELETE FROM {ALIAS} WHERE id IN ({mine})", (x,))\n'
        '    conn.execute(f"SELECT * FROM {TABLE!r}")\n'
        "    for TABLE in (name,):\n"
        "        pass\n"
    )
    tree = ast.parse(source)
    fixed = frozenset(_fixed_names(tree))
    assert "mine" in fixed and "name" not in fixed
    assert "TABLE" not in fixed  # the loop rebinds it, so it is no longer fixed
    assert [_built_from_text(call.args[0], fixed) for call in _sql_calls(tree)] == [
        True,
        True,
        True,
        False,
        True,  # ALIAS depends on TABLE, which the loop made unknown
        True,
    ]


def test_fixed_text_may_name_a_table():
    tree = ast.parse(
        'TABLE = "checks"\n'
        "def run(conn, x):\n"
        '    mine = "SELECT id FROM contacts WHERE id = ?"\n'
        '    conn.execute(f"DELETE FROM {TABLE} WHERE id IN ({mine})", (x,))\n'
    )
    fixed = frozenset(_fixed_names(tree))
    assert [_built_from_text(call.args[0], fixed) for call in _sql_calls(tree)] == [False]


def test_every_other_way_of_rebinding_a_name_unfixes_it():
    tree = ast.parse(
        'A = B = C = D = E = F = G = "fixed"\n'
        "import os as A\n"
        "def B(): pass\n"
        "class C: pass\n"
        "try:\n    pass\nexcept ValueError as D:\n    pass\n"
        "if (E := input()):\n    pass\n"
        "match input():\n    case F:\n        pass\n"
        "with open('x') as G:\n    pass\n"
        'KEPT = "fixed"\n'
    )
    assert _fixed_names(tree) & set("ABCDEFG") == set()
    assert "KEPT" in _fixed_names(tree)
