"""Host allowlist for outbound fetches."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

ALLOWED_SUFFIXES = (".example.test", ".example.invalid")
FIXTURE_HOSTS = frozenset({"127.0.0.1", "localhost"})
# Sites Medici never reads, whatever a posting names.
NEVER_READ = ("linkedin.com",)
_LOCAL_SUFFIXES = (".localhost", ".local", ".internal")
_IS_ADDRESS = "The posting names an IP address, not a company domain, so it is not read."
_HOST_NAME = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)*")


class NotAllowed(Exception):
    """Raised when a URL's host is not on the allowlist."""


class DomainRefused(NotAllowed):
    """Raised when a name cannot be a company's site. The message is safe to show: the name came
    from an untrusted posting, so it is not repeated."""


def company_host(domain: str) -> str:
    """The host name in ``domain``, tidied, or ``DomainRefused``.

    The posting is untrusted text, so an IP address, a local name or a site Medici never reads is
    refused. The checks run on the plain-letter form that a name lookup uses, so look-alike
    characters (full-width digits, other full stops, invisible hyphens) hide nothing. Where the
    name leads is checked later, when connecting (``medici.fetch.connect``).
    """
    host = domain.strip().rstrip(".").lower()
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        pass
    else:
        raise DomainRefused(_IS_ADDRESS)
    try:
        plain = host.encode("idna").decode("ascii").rstrip(".").lower()
    except UnicodeError:
        plain = ""
    if not _HOST_NAME.fullmatch(plain):
        raise DomainRefused("The posting does not name a company web domain, so it is not read.")
    last = plain.rsplit(".", 1)[-1]
    if "." in plain and re.fullmatch(r"[0-9]+|0x[0-9a-f]*", last):  # 127.1, 0x7f.1: an address
        raise DomainRefused(_IS_ADDRESS)
    if "." not in plain or plain.endswith(_LOCAL_SUFFIXES):
        raise DomainRefused(
            "The posting names a local address, not a company domain, so it is not read."
        )
    if any(plain == site or plain.endswith("." + site) for site in NEVER_READ):
        raise DomainRefused("Medici does not read that site.")
    return host


def host_allowed(
    host: str,
    *,
    company_hosts: frozenset[str] = frozenset(),
    allow_fixture_hosts: bool = False,
) -> bool:
    """Return True when the host may be fetched."""
    name = host.lower().split(":", 1)[0]
    if allow_fixture_hosts and name in FIXTURE_HOSTS:
        return True
    if name in company_hosts:
        return True
    return any(name == sfx[1:] or name.endswith(sfx) for sfx in ALLOWED_SUFFIXES)


def assert_allowed(
    url: str,
    *,
    company_hosts: frozenset[str] = frozenset(),
    allow_fixture_hosts: bool = False,
) -> None:
    """Raise NotAllowed when the URL is not http or https, or its host may not be read.

    The host is checked by name too, however the allowlist was built.
    """
    parts = urlparse(url)
    if parts.scheme not in {"http", "https"}:
        raise NotAllowed(url)
    host = parts.hostname
    if not host or not host_allowed(
        host,
        company_hosts=company_hosts,
        allow_fixture_hosts=allow_fixture_hosts,
    ):
        raise NotAllowed(url)
    if not (allow_fixture_hosts and host in FIXTURE_HOSTS):
        company_host(host)
