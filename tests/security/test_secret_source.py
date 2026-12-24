"""Secrets come from the environment or a file the host's secret store mounts; no default."""

from __future__ import annotations

import pytest

from medici.store import secret_source as secrets
from medici.store import suppression

KEY = "test-only-suppression-key-32-bytes-min!!"


def test_reads_the_value_from_the_environment():
    assert (
        secrets.read_secret("MEDICI_TEST_SECRET", env={"MEDICI_TEST_SECRET": KEY}) == KEY.encode()
    )


def test_reads_the_value_from_a_mounted_file(tmp_path):
    path = tmp_path / "secret"
    path.write_text(KEY + "\n", encoding="utf-8")  # secret stores often add a final newline
    env = {"MEDICI_TEST_SECRET_FILE": str(path)}
    assert secrets.read_secret("MEDICI_TEST_SECRET", env=env) == KEY.encode()


def test_a_missing_secret_has_no_default():
    with pytest.raises(secrets.SecretError, match="MEDICI_TEST_SECRET"):
        secrets.read_secret("MEDICI_TEST_SECRET", env={})


def test_a_blank_secret_counts_as_missing(tmp_path):
    path = tmp_path / "secret"
    path.write_text("\n", encoding="utf-8")
    with pytest.raises(secrets.SecretError, match="MEDICI_TEST_SECRET"):
        secrets.read_secret("MEDICI_TEST_SECRET", env={"MEDICI_TEST_SECRET_FILE": str(path)})


def test_both_sources_at_once_is_refused(tmp_path):
    path = tmp_path / "secret"
    path.write_text(KEY, encoding="utf-8")
    env = {"MEDICI_TEST_SECRET": KEY, "MEDICI_TEST_SECRET_FILE": str(path)}
    with pytest.raises(secrets.SecretError, match="not both"):
        secrets.read_secret("MEDICI_TEST_SECRET", env=env)


def test_an_unreadable_file_names_the_variable_but_not_the_value(tmp_path):
    env = {"MEDICI_TEST_SECRET_FILE": str(tmp_path / "missing")}
    with pytest.raises(secrets.SecretError, match="MEDICI_TEST_SECRET_FILE") as caught:
        secrets.read_secret("MEDICI_TEST_SECRET", env=env)
    assert caught.value.__cause__ is None  # the OS error, with its path, stays out of the message


def test_a_short_secret_is_refused_without_echoing_it():
    with pytest.raises(secrets.SecretError, match="at least 32 bytes") as caught:
        secrets.read_secret("MEDICI_TEST_SECRET", env={"MEDICI_TEST_SECRET": "short"}, min_bytes=32)
    assert "short" not in str(caught.value).replace("too short", "")


def test_the_suppression_key_can_come_from_a_mounted_file(tmp_path, monkeypatch):
    path = tmp_path / "suppression-key"
    path.write_text(KEY, encoding="utf-8")
    monkeypatch.delenv(suppression.SUPPRESSION_KEY_ENV, raising=False)
    monkeypatch.setenv(suppression.SUPPRESSION_KEY_ENV + "_FILE", str(path))
    assert suppression.suppression_key_from_env() == KEY.encode()


def test_the_suppression_key_still_has_no_default(monkeypatch):
    monkeypatch.delenv(suppression.SUPPRESSION_KEY_ENV, raising=False)
    monkeypatch.delenv(suppression.SUPPRESSION_KEY_ENV + "_FILE", raising=False)
    with pytest.raises(RuntimeError, match=suppression.SUPPRESSION_KEY_ENV):
        suppression.suppression_key_from_env()


def test_a_short_suppression_key_from_a_file_is_refused(tmp_path, monkeypatch):
    path = tmp_path / "suppression-key"
    path.write_text("short-key", encoding="utf-8")
    monkeypatch.delenv(suppression.SUPPRESSION_KEY_ENV, raising=False)
    monkeypatch.setenv(suppression.SUPPRESSION_KEY_ENV + "_FILE", str(path))
    with pytest.raises(RuntimeError, match="at least"):
        suppression.suppression_key_from_env()
