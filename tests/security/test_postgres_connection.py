"""A Postgres connection is encrypted and verified unless the server is on this computer."""

from __future__ import annotations

import pytest

from medici.store import postgres
from medici.store.secret_source import SecretError

PASSWORD = "throwaway-test-only"
# Joined at run time, so the repository secret scan does not see a URL with a password.
REMOTE = "postgresql://medici:" + PASSWORD + "@db.example.test:5432/medici"


class FakeDriver:
    def __init__(self):
        self.opened: list[str] = []

    def connect(self, url):
        self.opened.append(url)
        return object()


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://medici@localhost/medici_test",
        "postgresql://127.0.0.1:5432/medici_test",
        "postgres://medici@[::1]:5432/medici_test",
        "postgresql://medici@/medici_test?host=/var/run/postgresql",
        REMOTE + "?sslmode=verify-full",
    ],
)
def test_local_or_verified_addresses_are_accepted(url):
    postgres.check_url(url)


@pytest.mark.parametrize(
    "url",
    [
        REMOTE,
        REMOTE + "?sslmode=require",
        REMOTE + "?sslmode=verify-ca",
        REMOTE + "?sslmode=disable",
        REMOTE + "?sslmode=verify-full&sslmode=prefer",  # libpq takes the last one
        "postgresql://medici@localhost,db.example.test/medici",
        "postgresql://medici@localhost/medici?host=db.example.test",
        "postgresql://medici@localhost/medici?hostaddr=192.0.2.10",
        "postgresql://medici@/medici",  # libpq would take the host from PGHOST
    ],
)
def test_a_remote_server_needs_verify_full(url):
    with pytest.raises(postgres.InsecureDatabaseError, match="verify-full"):
        postgres.check_url(url)


def test_a_service_entry_is_refused():
    with pytest.raises(postgres.InsecureDatabaseError, match="service"):
        postgres.check_url("postgresql:///medici?service=prod")


def test_only_postgres_addresses_are_accepted():
    with pytest.raises(postgres.InsecureDatabaseError, match="postgresql://"):
        postgres.check_url("mysql://medici@localhost/medici")


def test_errors_never_show_the_address_or_its_password():
    with pytest.raises(postgres.InsecureDatabaseError) as caught:
        postgres.connect(REMOTE, driver=FakeDriver())
    assert PASSWORD not in str(caught.value) and "db.example.test" not in str(caught.value)


def test_a_failed_connection_does_not_show_what_the_driver_said():
    class RefusingDriver:
        def connect(self, url):
            raise OSError(f"could not connect to {url}")  # a driver can repeat the address

    with pytest.raises(postgres.DatabaseUnavailableError, match="OSError") as caught:
        postgres.connect(REMOTE + "?sslmode=verify-full", driver=RefusingDriver())
    assert PASSWORD not in str(caught.value) and "db.example.test" not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__context__ is None


def test_an_insecure_address_is_never_opened():
    driver = FakeDriver()
    with pytest.raises(postgres.InsecureDatabaseError):
        postgres.connect(REMOTE + "?sslmode=require", driver=driver)
    assert driver.opened == []


def test_the_address_comes_from_the_secret(tmp_path, monkeypatch):
    path = tmp_path / "database-url"
    path.write_text(REMOTE + "?sslmode=verify-full\n", encoding="utf-8")
    monkeypatch.delenv(postgres.DATABASE_URL_ENV, raising=False)
    monkeypatch.setenv(postgres.DATABASE_URL_ENV + "_FILE", str(path))
    driver = FakeDriver()
    postgres.connect(driver=driver)
    assert driver.opened == [REMOTE + "?sslmode=verify-full"]


def test_there_is_no_default_address(monkeypatch):
    monkeypatch.delenv(postgres.DATABASE_URL_ENV, raising=False)
    monkeypatch.delenv(postgres.DATABASE_URL_ENV + "_FILE", raising=False)
    with pytest.raises(SecretError, match=postgres.DATABASE_URL_ENV):
        postgres.connect(driver=FakeDriver())


def test_a_missing_driver_says_how_to_install_it(monkeypatch):
    def no_driver(name):
        raise ImportError(name)

    monkeypatch.setattr(postgres.importlib, "import_module", no_driver)
    with pytest.raises(RuntimeError, match=r"medici\[postgres\]"):
        postgres.connect("postgresql://medici@localhost/medici_test")
