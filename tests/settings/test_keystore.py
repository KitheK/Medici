"""Keys on this computer: who can read the files, and what can never be seen."""

from __future__ import annotations

import os
import stat
import sys
import traceback

import pytest

from medici.settings.keystore import KeyStore, KeyStoreError, default_directory

SECRET = "invented-key-value-0001"
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="Windows uses DPAPI instead")


@pytest.fixture
def store(tmp_path) -> KeyStore:
    return KeyStore(tmp_path / "keys")


def test_a_key_is_kept_replaced_and_removed(store):
    assert store.read("openai") is None
    store.write("openai", SECRET)
    assert store.read("openai") == SECRET
    store.write("openai", "another-value")
    assert store.read("openai") == "another-value"
    store.delete("openai")
    store.delete("openai")
    assert store.read("openai") is None


@pytest.mark.privacy
def test_removing_a_key_also_removes_a_copy_left_by_a_crash(store, tmp_path):
    store.write("openai", SECRET)
    store.create("opt_outs", "another-value")
    (tmp_path / "keys" / ".new-half").write_text(SECRET)
    store.delete("openai")
    assert [path.name for path in (tmp_path / "keys").iterdir()] == ["opt_outs.key"]
    assert (store.has("openai"), store.has("opt_outs")) == (False, True)


def test_create_never_replaces_and_leaves_no_other_file(store, tmp_path):
    assert store.create("opt_outs", SECRET) is True
    assert store.create("opt_outs", "another-value") is False
    assert store.read("opt_outs") == SECRET
    assert [path.name for path in (tmp_path / "keys").iterdir()] == ["opt_outs.key"]


@posix_only
@pytest.mark.privacy
def test_only_the_owner_can_read_a_key(store, tmp_path):
    before = os.umask(0)
    try:
        store.write("openai", SECRET)
        store.create("opt_outs", SECRET)
    finally:
        os.umask(before)
    for path in (tmp_path / "keys").iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "keys").stat().st_mode) == 0o700


@pytest.mark.privacy
def test_what_protects_the_key_is_applied_before_it_reaches_the_disk(tmp_path):
    store = KeyStore(tmp_path, protect=lambda raw: raw[::-1], unprotect=lambda raw: raw[::-1])
    store.write("openai", SECRET)
    assert SECRET.encode() not in (tmp_path / "openai.key").read_bytes()
    assert store.read("openai") == SECRET


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is part of Windows")
@pytest.mark.privacy
def test_windows_encrypts_a_key_for_the_account(store, tmp_path):
    store.write("openai", SECRET)
    assert SECRET.encode() not in (tmp_path / "keys" / "openai.key").read_bytes()
    assert store.read("openai") == SECRET


@pytest.mark.privacy
def test_a_failure_names_neither_the_key_nor_its_cause(tmp_path):
    def broken(raw: bytes) -> bytes:
        raise OSError(raw.decode())

    store = KeyStore(tmp_path, protect=broken, unprotect=broken)
    (tmp_path / "openai.key").write_text(SECRET)
    for call in (lambda: store.read("openai"), lambda: store.write("openai", SECRET)):
        with pytest.raises(KeyStoreError) as caught:
            call()
        assert SECRET not in "".join(traceback.format_exception(caught.value))
    assert SECRET not in repr(store)


def test_keys_are_kept_outside_the_working_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("MEDICI_KEYS_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    assert default_directory().is_absolute()
    assert tmp_path not in default_directory().parents
    monkeypatch.setenv("MEDICI_KEYS_DIR", str(tmp_path / "mine"))
    assert default_directory() == tmp_path / "mine"
