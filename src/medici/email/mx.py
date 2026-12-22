"""Ask DNS whether a domain receives mail. DNS only: this never contacts a mail server.

The standard library has no MX query, so this sends one small UDP question to the computer's own
resolver and reads the answer. Replies are untrusted bytes: every read is bounds-checked.
"""

from __future__ import annotations

import ipaddress
import secrets
import socket
import struct
import sys
import time
from pathlib import Path

from medici.email.evidence import normalise_domain

_DNS_PORT = 53
_MAX_SERVERS = 3
_MAX_PACKETS_PER_SERVER = 5  # stray packets tolerated while waiting for our reply
_MAX_PACKET = 4096
_MAX_NAME = 255
_TYPE_CNAME, _TYPE_MX, _CLASS_IN = 5, 15, 1
_NOERROR, _NXDOMAIN = 0, 3
_RESPONSE, _OPCODE, _TRUNCATED, _RECURSION_AVAILABLE = 0x8000, 0x7800, 0x0200, 0x0080
_RECURSION_DESIRED = 0x0100


class BadReply(ValueError):
    """The bytes are not a well-formed reply to our question."""


def build_query(domain: str, query_id: int) -> bytes:
    """One recursive question: which MX records does ``domain`` have?"""
    labels = (label.encode("ascii") for label in domain.split("."))
    name = b"".join(bytes([len(label)]) + label for label in labels) + b"\x00"
    header = struct.pack("!6H", query_id, _RECURSION_DESIRED, 1, 0, 0, 0)
    return header + name + struct.pack("!2H", _TYPE_MX, _CLASS_IN)


def _unpack(layout: str, data: bytes, at: int) -> tuple[int, ...]:
    try:
        return struct.unpack_from(layout, data, at)
    except struct.error:
        raise BadReply("reply is cut short") from None


def _read_name(data: bytes, at: int) -> tuple[bytes, int]:
    """Return the lower-case dotted name at ``at`` and the offset after it."""
    labels: list[bytes] = []
    length = 0
    after = None
    start = at
    while True:
        (size,) = _unpack("!B", data, at)
        if size >= 0xC0:
            (pointer,) = _unpack("!H", data, at)
            target = pointer & 0x3FFF
            after = at + 2 if after is None else after
            # Only ever jump backwards, so a chain of pointers must end.
            if target >= start:
                raise BadReply("name pointer does not go back")
            at = start = target
            continue
        if size > 63:
            raise BadReply("unknown label type")
        at += 1
        if size == 0:
            return b".".join(labels).lower(), at if after is None else after
        if at + size > len(data):
            raise BadReply("reply is cut short")
        length += size + 1
        if length > _MAX_NAME:
            raise BadReply("name is too long")
        labels.append(data[at : at + size])
        at += size


def _has_mail_record(data: bytes, at: int, count: int, domain: bytes, truncated: bool) -> bool:
    """Read the answers, following aliases. A null MX (RFC 7505) means "takes no mail"."""
    owners = {domain}
    found = False
    try:
        for _ in range(count):
            owner, at = _read_name(data, at)
            rtype, rclass, _ttl, size = _unpack("!HHIH", data, at)
            at += 10
            end = at + size
            if end > len(data):
                raise BadReply("reply is cut short")
            if rclass == _CLASS_IN and owner in owners and rtype in (_TYPE_CNAME, _TYPE_MX):
                target, after = _read_name(data, at + 2 if rtype == _TYPE_MX else at)
                if after != end:
                    raise BadReply("record length is wrong")
                if rtype == _TYPE_CNAME:
                    owners.add(target)
                elif target:
                    found = True
            at = end
    except BadReply:
        # A reply marked as truncated may stop anywhere; records read before that still count.
        if not truncated:
            raise
    return found


def parse_reply(data: bytes, domain: str, query_id: int) -> bool | None:
    """True or False for "has an MX record", None when the server did not settle it.

    Raises ``BadReply`` for anything that is not a well-formed reply to this exact question.
    """
    got_id, flags, questions, answers, _, _ = _unpack("!6H", data, 0)
    if got_id != query_id or not flags & _RESPONSE or flags & _OPCODE or questions != 1:
        raise BadReply("not a reply to this question")
    wanted = domain.encode("ascii")
    name, at = _read_name(data, 12)
    if name != wanted or _unpack("!2H", data, at) != (_TYPE_MX, _CLASS_IN):
        raise BadReply("not a reply to this question")

    code = flags & 0x000F
    if code not in (_NOERROR, _NXDOMAIN):
        return None
    truncated = bool(flags & _TRUNCATED)
    if _has_mail_record(data, at + 4, answers, wanted, truncated):
        return True
    if truncated or not flags & _RECURSION_AVAILABLE:
        return None
    return False


def parse_resolv_conf(text: str) -> list[str]:
    """Return the valid ``nameserver`` addresses in a resolv.conf file."""
    servers = []
    for line in text.splitlines():
        words = line.split()
        if len(words) >= 2 and words[0] == "nameserver":
            try:
                ipaddress.ip_address(words[1])
            except ValueError:
                continue
            servers.append(words[1])
    return servers


def _windows_nameservers() -> list[str]:
    """Ask Windows for the DNS servers of the connected adapters."""
    import ctypes

    class IpAddrString(ctypes.Structure):
        pass

    IpAddrString._fields_ = [
        ("next", ctypes.POINTER(IpAddrString)),
        ("address", ctypes.c_char * 16),
        ("mask", ctypes.c_char * 16),
        ("context", ctypes.c_uint32),
    ]

    class FixedInfo(ctypes.Structure):
        _fields_ = [
            ("host_name", ctypes.c_char * 132),
            ("domain_name", ctypes.c_char * 132),
            ("current_server", ctypes.POINTER(IpAddrString)),
            ("servers", IpAddrString),
        ]

    get_network_params = ctypes.WinDLL("iphlpapi").GetNetworkParams
    size = ctypes.c_uint32(0)
    get_network_params(None, ctypes.byref(size))  # fails, but says how much room it needs
    buffer = ctypes.create_string_buffer(max(size.value, ctypes.sizeof(FixedInfo)))
    if get_network_params(buffer, ctypes.byref(size)) != 0:
        return []
    entry = FixedInfo.from_buffer(buffer).servers
    servers = []
    while True:
        if entry.address:
            servers.append(entry.address.decode("ascii", "ignore"))
        if not entry.next:
            return servers
        entry = entry.next.contents


def system_nameservers() -> list[str]:
    """The resolvers this computer already uses. Never a public resolver of our own choosing:
    that would tell a third party which companies are being looked up."""
    try:
        if sys.platform == "win32":
            return _windows_nameservers()
        return parse_resolv_conf(Path("/etc/resolv.conf").read_text(errors="replace"))
    except (OSError, AttributeError):
        return []


def _ask(server: str, domain: str, deadline: float) -> bool | None:
    """Put the question to one resolver. Raises OSError (timeouts included) on failure."""
    query_id = secrets.randbelow(0x10000)
    flags = socket.AI_NUMERICHOST
    family, _, _, _, address = socket.getaddrinfo(
        server, _DNS_PORT, type=socket.SOCK_DGRAM, flags=flags
    )[0]
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(max(deadline - time.monotonic(), 0.01))
        sock.connect(address)  # the system then drops packets from anyone else
        sock.send(build_query(domain, query_id))
        for _ in range(_MAX_PACKETS_PER_SERVER):
            sock.settimeout(max(deadline - time.monotonic(), 0.01))
            try:
                return parse_reply(sock.recv(_MAX_PACKET), domain, query_id)
            except BadReply:
                continue
    return None


def lookup_mx(domain: str, *, timeout_s: float = 4.0) -> bool | None:
    """Whether ``domain`` publishes an MX record, or None when the lookup could not run.

    Asks at most three of the computer's own resolvers, within ``timeout_s`` in total.
    """
    host = normalise_domain(domain)
    if host is None:
        return None
    servers = system_nameservers()[:_MAX_SERVERS]
    end = time.monotonic() + timeout_s
    for position, server in enumerate(servers):
        now = time.monotonic()
        if now >= end:
            break
        try:
            answer = _ask(server, host, now + (end - now) / (len(servers) - position))
        except OSError:
            continue
        if answer is not None:
            return answer
    return None
