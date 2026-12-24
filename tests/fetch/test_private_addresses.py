"""A public name that leads to a private address is refused (issue E14-5).

Names are resolved by a table, never by real DNS. A small site on this computer stands in for the
company: ``connect`` sends connections for ``PUBLIC`` there, after the fetcher has checked them.
"""

from __future__ import annotations

import http.server
import shutil
import socket
import ssl
import subprocess
import threading
from urllib.error import URLError
from urllib.request import Request

import pytest

from fixtures.serve import start_in_thread
from medici.fetch import Fetcher, NotAllowed, Page, company_fetcher
from medici.fetch.connect import AddressRefused, is_public

PUBLIC = "93.184.216.34"
PUBLIC_V6 = "2606:2800:220:1:248:1893:25c8:1946"
NAME = "acme.example"

PRIVATE = [
    "127.0.0.1",
    "127.8.8.8",
    "0.0.0.0",
    "10.1.2.3",
    "172.16.0.1",
    "192.168.1.1",
    "169.254.169.254",
    "100.64.0.1",  # shared by a provider's customers
    "192.0.2.1",
    "198.18.0.1",
    "224.0.0.1",
    "239.255.255.250",
    "240.0.0.1",
    "255.255.255.255",
    "::",
    "::1",
    "fe80::1",
    "fe80::1%2",
    "fec0::1",
    "fc00::1",
    "fd12:3456::1",
    "ff02::1",
    "ff0e::1",
    "2001:db8::1",
    "::ffff:127.0.0.1",
    "::ffff:10.0.0.1",
    "::ffff:169.254.169.254",
    "::7f00:1",
    "64:ff9b::7f00:1",  # NAT64 for 127.0.0.1
    "64:ff9b::a9fe:a9fe",
    "2002:7f00:1::1",  # 6to4 for 127.0.0.1
    "not an address",
    "127.1",
]


@pytest.mark.parametrize("address", PRIVATE)
def test_an_address_that_is_not_public_is_recognised(address):
    assert is_public(address) is False


@pytest.mark.parametrize("address", [PUBLIC, PUBLIC_V6, f"::ffff:{PUBLIC}", "64:ff9b::5db8:d822"])
def test_a_public_address_is_recognised(address):
    assert is_public(address) is True


class Site:
    """Answers by path; a value starting with ``->`` is a redirect. Records what was asked."""

    def __init__(self) -> None:
        self.pages: dict[str, str] = {"/": "<p>Our team</p>"}
        self.asked: list[tuple[str, str]] = []
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                host = self.headers["Host"].split(":")[0]
                site.asked.append((host, self.path))
                body = site.pages.get(self.path)
                self.send_response(404 if body is None else 302 if body[:2] == "->" else 200)
                if body and body[:2] == "->":
                    self.send_header("Location", body[2:])
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write((body or "").encode())

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def site():
    running = Site()
    yield running
    running.server.shutdown()
    running.server.server_close()


class Names:
    """A name table. A list of answers is used up in turn, as when a name is re-pointed."""

    def __init__(self, table):
        self.table = table
        self.asked: list[str] = []

    def __call__(self, host, port):  # noqa: ARG002
        self.asked.append(host)
        answer = self.table[host]
        return answer.pop(0) if answer and isinstance(answer[0], list) else answer


class Dialled:
    """Records each address connected to, and leads all of them to the stand-in site."""

    def __init__(self, port):
        self.port = port
        self.addresses: list[tuple[str, int]] = []

    def __call__(self, address, port, timeout):
        self.addresses.append((address, port))
        return socket.create_connection(("127.0.0.1", self.port), timeout)


def fetcher_for(table, dialled, *hosts, **options):
    clock = [0.0]

    def sleep(seconds):
        clock[0] += seconds

    return Fetcher(
        company_hosts=frozenset(hosts or {NAME}),
        resolve=table if callable(table) else Names(table),
        connect=dialled,
        clock=lambda: clock[0],
        sleep=sleep,
        **options,
    )


@pytest.mark.integration
def test_a_public_name_is_read_at_the_address_that_was_checked(site):
    names, dialled = Names({NAME: [PUBLIC]}), Dialled(site.port)
    result = fetcher_for(names, dialled).get(f"http://{NAME}/")
    assert isinstance(result, Page)
    assert "Our team" in result.markdown
    assert site.asked == [(NAME, "/robots.txt"), (NAME, "/")]
    assert dialled.addresses == [(PUBLIC, 80), (PUBLIC, 80)]
    assert names.asked == [NAME, NAME]  # looked up once for each connection, never again


@pytest.mark.integration
@pytest.mark.parametrize("scheme", ["http", "https"])
@pytest.mark.parametrize(
    "answer", [["127.0.0.1"], ["::1"], ["::ffff:10.0.0.1"], [PUBLIC, "127.0.0.1"], []]
)
def test_the_first_request_is_refused(site, scheme, answer):
    dialled = Dialled(site.port)
    with pytest.raises(NotAllowed):
        fetcher_for({NAME: answer}, dialled).get(f"{scheme}://{NAME}/")
    assert dialled.addresses == []
    assert site.asked == []


@pytest.mark.integration
def test_a_real_connection_to_this_computer_is_refused(site):
    """The same with the real ``connect``: the site is running and hears nothing."""
    fetcher = company_fetcher(NAME, resolve=Names({NAME: ["127.0.0.1"]}))
    with pytest.raises(AddressRefused):
        fetcher.get(f"http://{NAME}:{site.port}/")
    assert site.asked == []


@pytest.mark.integration
def test_a_name_re_pointed_after_robots_txt_is_refused(site):
    names, dialled = Names({NAME: [[PUBLIC], ["127.0.0.1"]]}), Dialled(site.port)
    with pytest.raises(NotAllowed):
        fetcher_for(names, dialled).get(f"http://{NAME}/")
    assert site.asked == [(NAME, "/robots.txt")]
    assert dialled.addresses == [(PUBLIC, 80)]


@pytest.mark.integration
def test_a_redirect_to_a_name_with_a_private_address_is_refused(site):
    site.pages["/"] = f"->http://www.{NAME}/"
    names, dialled = Names({NAME: [PUBLIC], f"www.{NAME}": ["192.168.1.1"]}), Dialled(site.port)
    with pytest.raises(NotAllowed):
        fetcher_for(names, dialled, NAME, f"www.{NAME}").get(f"http://{NAME}/")
    assert [host for host, _path in site.asked] == [NAME, NAME]


@pytest.mark.integration
def test_a_robots_txt_redirect_to_a_private_address_is_refused(site):
    site.pages["/robots.txt"] = f"->http://www.{NAME}/robots.txt"
    names, dialled = Names({NAME: [PUBLIC], f"www.{NAME}": ["169.254.169.254"]}), Dialled(site.port)
    with pytest.raises(NotAllowed):
        fetcher_for(names, dialled, NAME, f"www.{NAME}").get(f"http://{NAME}/")
    assert site.asked == [(NAME, "/robots.txt")]


@pytest.mark.integration
@pytest.mark.parametrize("target", [f"ftp://{NAME}/x", f"file://{NAME}/etc/hosts"])
def test_a_redirect_to_another_kind_of_address_is_refused(site, target):
    """urllib would open these itself, looking the name up on its own."""
    site.pages["/"] = f"->{target}"
    names, dialled = Names({NAME: [PUBLIC]}), Dialled(site.port)
    with pytest.raises(NotAllowed):
        fetcher_for(names, dialled).get(f"http://{NAME}/")
    assert names.asked == [NAME, NAME]


@pytest.mark.integration
def test_a_proxy_named_in_the_environment_is_not_used(site, monkeypatch):
    """A proxy would look the name up itself, so no address could be checked."""
    for variable in ("http_proxy", "HTTP_PROXY", "all_proxy"):
        monkeypatch.setenv(variable, f"http://127.0.0.1:{site.port}")
    dialled = Dialled(site.port)
    fetcher_for({NAME: [PUBLIC]}, dialled).get(f"http://{NAME}/")
    assert set(dialled.addresses) == {(PUBLIC, 80)}


@pytest.mark.integration
def test_the_next_address_is_tried_when_one_does_not_answer(site):
    working = Dialled(site.port)

    def connect(address, port, timeout):
        if address == PUBLIC_V6:
            raise ConnectionRefusedError("no IPv6 here")
        return working(address, port, timeout)

    result = fetcher_for({NAME: [PUBLIC_V6, PUBLIC]}, connect).get(f"http://{NAME}/")
    assert isinstance(result, Page)


# The test site: only with the flag, only for its own invented names, only on this computer.


@pytest.fixture(scope="module")
def fixture_port():
    server, _base = start_in_thread()
    yield server.server_address[1]
    server.shutdown()


@pytest.mark.integration
def test_the_fixture_site_is_reachable_by_an_invented_name(fixture_port):
    fetcher = Fetcher(
        allow_fixture_hosts=True, resolve=lambda _h, _p: ["127.0.0.1"], sleep=lambda _s: None
    )
    result = fetcher.get(f"http://brightloom.example.test:{fixture_port}/team/")
    assert isinstance(result, Page)
    assert "Marisol Quenby" in result.markdown


def test_an_invented_name_needs_the_flag_to_reach_this_computer():
    fetcher = Fetcher(resolve=lambda _h, _p: ["127.0.0.1"])
    with pytest.raises(AddressRefused):
        fetcher.get("http://brightloom.example.test/team/")


def test_the_flag_does_not_open_this_computer_to_a_real_name():
    fetcher = Fetcher(
        company_hosts=frozenset({NAME}),
        allow_fixture_hosts=True,
        resolve=lambda _h, _p: ["127.0.0.1"],
    )
    with pytest.raises(AddressRefused):
        fetcher.get(f"http://{NAME}/")


def test_the_flag_opens_this_computer_and_not_the_network_around_it():
    fetcher = Fetcher(allow_fixture_hosts=True, resolve=lambda _h, _p: ["192.168.1.1"])
    with pytest.raises(AddressRefused):
        fetcher.get("http://brightloom.example.test/team/")


# HTTPS: connecting to a checked address must not weaken the certificate check.


@pytest.fixture
def https_site(tmp_path, monkeypatch, site):
    """The site with a certificate for ``acme.example``, trusted for this test only."""
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("needs the openssl command to make a certificate")
    key, cert = tmp_path / "key.pem", tmp_path / "cert.pem"
    config = tmp_path / "openssl.cnf"
    config.write_text(
        "[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n"
        f"[dn]\nCN={NAME}\n"
        f"[ext]\nsubjectAltName=DNS:{NAME}\nbasicConstraints=critical,CA:TRUE\n"
        "keyUsage=critical,digitalSignature,keyCertSign\nsubjectKeyIdentifier=hash\n",
        encoding="ascii",
    )
    subprocess.run(
        [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
         "-config", str(config), "-keyout", str(key), "-out", str(cert)],
        check=True,
        capture_output=True,
    )  # fmt: skip
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    site.server.socket = context.wrap_socket(site.server.socket, server_side=True)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    return site


@pytest.mark.integration
def test_https_works_when_the_certificate_names_the_company(https_site):
    dialled = Dialled(https_site.port)
    result = fetcher_for({NAME: [PUBLIC]}, dialled).get(f"https://{NAME}/")
    assert isinstance(result, Page)
    assert dialled.addresses == [(PUBLIC, 443), (PUBLIC, 443)]


@pytest.mark.integration
def test_https_fails_when_the_certificate_names_someone_else(https_site):
    fetcher = fetcher_for({"other.example": [PUBLIC]}, Dialled(https_site.port), "other.example")
    # robots.txt cannot be read either, so skip it to see the reason for the failure.
    with pytest.raises(URLError) as caught:
        fetcher._open(  # noqa: SLF001
            Request("https://other.example/")
        )
    assert isinstance(caught.value.reason, ssl.SSLCertVerificationError)
    assert "other.example" in str(caught.value.reason)
    assert https_site.asked == []


@pytest.mark.integration
def test_https_fails_when_the_certificate_is_not_trusted(https_site, monkeypatch):
    monkeypatch.delenv("SSL_CERT_FILE")
    fetcher = fetcher_for({NAME: [PUBLIC]}, Dialled(https_site.port))
    result = fetcher.get(f"https://{NAME}/")
    assert not isinstance(result, Page)
    assert https_site.asked == []
