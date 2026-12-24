"""Connect only to public addresses, and only to the address that was checked.

A company's domain comes from an untrusted posting, and whoever owns a name decides where it
points: at this computer, the home router, or a cloud's metadata service. So each connection looks
the name up once, checks every address it got, and connects to those same addresses. The name is
never looked up again in between, so re-pointing it (DNS rebinding) changes nothing. Over HTTPS
the certificate is still checked against the name, not the address.

The opener here knows only http and https. urllib's usual one would also open ``ftp:`` and
``file:`` addresses, and would hand the request to a proxy named in the environment, which looks
the name up itself where nothing can check it.
"""

from __future__ import annotations

import ipaddress
import socket
import ssl
from collections.abc import Callable, Sequence
from functools import cached_property, partial
from http.client import HTTPConnection, HTTPSConnection
from urllib.request import (
    AbstractHTTPHandler,
    HTTPDefaultErrorHandler,
    HTTPErrorProcessor,
    OpenerDirector,
    Request,
    UnknownHandler,
)

from medici.fetch.allowlist import NotAllowed

Resolve = Callable[[str, int], Sequence[str]]  # host, port -> addresses, as text
Connect = Callable[[str, int, float | None], socket.socket]  # address, port, timeout

# On networks with IPv6 only, IPv4 addresses are reached through these (RFC 6052).
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


class AddressRefused(NotAllowed):
    """Raised, before connecting, when a name leads to an address that is not public."""


def system_resolve(host: str, port: int) -> list[str]:
    """Every address the system knows for this name."""
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(sockaddr[0]) for *_kind, sockaddr in found))


def system_connect(address: str, port: int, timeout: float | None) -> socket.socket:
    return socket.create_connection((address, port), timeout)


def _parse(address: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """The address, or the IPv4 address carried inside it. None when it is not one."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip in _NAT64:
            return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip


def is_public(address: str) -> bool:
    """True only for an ordinary address on the public internet."""
    ip = _parse(address)
    if ip is None or not ip.is_global:
        return False
    # Multicast can count as global, and older Pythons count these two IPv6 ranges as global.
    if isinstance(ip, ipaddress.IPv6Address) and (ip.is_site_local or ip.sixtofour is not None):
        return False
    return not (ip.is_multicast or ip.is_reserved)


def is_loopback(address: str) -> bool:
    ip = _parse(address)
    return ip is not None and ip.is_loopback


class _Dialler:
    def __init__(
        self, resolve: Resolve, connect: Connect, may_use_loopback: Callable[[str], bool]
    ) -> None:
        self._resolve = resolve
        self._connect = connect
        self._may_use_loopback = may_use_loopback

    def __call__(self, host: str, port: int, timeout: float | None) -> socket.socket:
        addresses = list(self._resolve(host, port))
        loopback_ok = self._may_use_loopback(host)
        # One bad address refuses the name: a company's site has no private addresses to offer.
        if not addresses or not all(
            is_public(address) or (loopback_ok and is_loopback(address)) for address in addresses
        ):
            raise AddressRefused("the name does not lead to a public address")
        for address in addresses[:-1]:
            try:
                return self._connect(address, port, timeout)
            except OSError:
                continue
        return self._connect(addresses[-1], port, timeout)


class _HTTP(HTTPConnection):
    def __init__(self, host: str, *, dial: _Dialler, **options) -> None:
        super().__init__(host, **options)
        self._dial = dial

    def connect(self) -> None:
        self.sock = self._dial(self.host, self.port, self.timeout)


class _HTTPS(HTTPSConnection):
    def __init__(self, host: str, *, dial: _Dialler, context: ssl.SSLContext, **options) -> None:
        super().__init__(host, context=context, **options)
        self._dial = dial
        self._tls = context

    def connect(self) -> None:
        sock = self._dial(self.host, self.port, self.timeout)
        try:
            # The name, not the address: it is what the certificate must match.
            self.sock = self._tls.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


class _Handler(AbstractHTTPHandler):
    def __init__(self, dial: _Dialler) -> None:
        super().__init__()
        self._dial = dial

    @cached_property
    def _tls(self) -> ssl.SSLContext:
        context = ssl.create_default_context()  # checks the certificate and the host name
        context.set_alpn_protocols(["http/1.1"])
        return context

    def http_open(self, req: Request):
        return self.do_open(partial(_HTTP, dial=self._dial), req)

    def https_open(self, req: Request):
        return self.do_open(partial(_HTTPS, dial=self._dial, context=self._tls), req)

    http_request = AbstractHTTPHandler.do_request_
    https_request = AbstractHTTPHandler.do_request_


def checked_opener(
    *,
    resolve: Resolve | None = None,
    connect: Connect | None = None,
    may_use_loopback: Callable[[str], bool] = lambda _host: False,
) -> OpenerDirector:
    """An opener for http and https only, without proxies, that checks each address it uses.

    Redirects are not followed: they come back as ``HTTPError``, for the caller to check.
    """
    opener = OpenerDirector()
    for handler in (
        _Handler(_Dialler(resolve or system_resolve, connect or system_connect, may_use_loopback)),
        HTTPErrorProcessor(),
        HTTPDefaultErrorHandler(),
        UnknownHandler(),
    ):
        opener.add_handler(handler)
    return opener
