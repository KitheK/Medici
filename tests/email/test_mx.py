"""The MX lookup: recorded and damaged DNS replies, never a real query."""

import re
import socket
import struct
from pathlib import Path

import pytest

from medici.email import mx
from medici.email.mx import BadReply, build_query, lookup_mx, parse_reply

DOMAIN = "brightloom.example.test"
ID = 0x1A2B
QUESTION = b"\x0abrightloom\x07example\x04test\x00\x00\x0f\x00\x01"
QNAME = b"\xc0\x0c"  # pointer to the question's name
OK = 0x8180  # response, recursion desired and available, no error


def record(rtype: int, data: bytes, owner: bytes = QNAME, rclass: int = 1) -> bytes:
    return owner + struct.pack("!HHIH", rtype, rclass, 300, len(data)) + data


def reply(*answers: bytes, flags: int = OK, count: int | None = None, question=QUESTION, id_=ID):
    total = len(answers) if count is None else count
    return struct.pack("!6H", id_, flags, 1, total, 0, 0) + question + b"".join(answers)


MAIL = record(15, b"\x00\x0a\x04mail" + QNAME)
NULL_MX = record(15, b"\x00\x00\x00")


def parse(data: bytes):
    return parse_reply(data, DOMAIN, ID)


def test_query_is_one_recursive_mx_question():
    assert build_query(DOMAIN, ID) == struct.pack("!6H", ID, 0x0100, 1, 0, 0, 0) + QUESTION


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (reply(MAIL), True),
        (reply(MAIL, MAIL), True),
        (reply(MAIL, question=QUESTION.replace(b"bright", b"BRIGHT")), True),
        (reply(), False),
        (reply(flags=OK | 3), False),  # NXDOMAIN
        (reply(NULL_MX), False),  # RFC 7505: the domain says it takes no mail
        (reply(record(1, b"\xc0\x00\x02\x01")), False),  # an A record is not an MX record
        (reply(record(15, b"\x00\x0a\x04mail\x00", owner=b"\x05other\x04test\x00")), False),
        (reply(record(15, b"\x00\x0a\x04mail\x00", rclass=3)), False),
        (reply(flags=OK | 2), None),  # SERVFAIL
        (reply(flags=OK | 5), None),  # REFUSED
        (reply(flags=0x8100), None),  # no recursion, so an empty answer is only a referral
        (reply(MAIL, flags=OK | 0x0200), True),  # cut short, but one record arrived whole
        (reply(flags=OK | 0x0200), None),  # cut short with nothing usable
        (reply(MAIL[:-4], flags=OK | 0x0200), None),
    ],
)
def test_recorded_replies(data, expected):
    assert parse(data) is expected


def test_mx_found_through_an_alias():
    alias = record(5, b"\x04host\x07example\x04test\x00")
    behind = record(15, b"\x00\x0a\x04mail\x00", owner=b"\x04host\x07example\x04test\x00")
    assert parse(reply(alias, behind)) is True


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x1a\x2b",
        reply(MAIL, id_=ID + 1),
        reply(MAIL, flags=0x0100),  # a query, not a reply
        reply(MAIL, flags=OK | 0x0800),  # another opcode
        reply(MAIL, question=QUESTION.replace(b"bright", b"blight")),
        reply(MAIL, question=QUESTION[:-3] + b"\x01\x00\x01"),  # asks for A
        struct.pack("!6H", ID, OK, 0, 1, 0, 0) + MAIL,
        reply(count=1),  # promises an answer that is not there
        reply(count=65535),
        reply(record(15, b"\x00")),  # too short to be an MX record
        reply(record(15, b"\x00\x0a\xc0\xff")),  # pointer past the end
        reply(record(15, b"\x00\x0a" + QNAME + b"junk")),
        reply(QNAME + struct.pack("!HHIH", 15, 1, 300, 500) + b"\x00\x0a"),
        reply(record(15, b"\x00\x0a\x80abc")),  # reserved label type
    ],
)
def test_damaged_replies_are_rejected(data):
    with pytest.raises(BadReply):
        parse(data)


def test_a_name_that_points_at_itself_does_not_loop():
    start = 12 + len(QUESTION)
    with pytest.raises(BadReply):
        parse(reply(record(15, b"\x00\x0a\x00", owner=struct.pack("!H", 0xC000 | start))))


def test_every_truncation_of_a_good_reply_is_rejected_or_unknown():
    whole = reply(MAIL)
    for length in range(len(whole)):
        with pytest.raises(BadReply):
            parse(whole[:length])


def test_every_one_byte_corruption_is_handled():
    whole = reply(MAIL)
    for position in range(len(whole)):
        for value in (0x00, 0x3F, 0x40, 0xC0, 0xFF):
            damaged = whole[:position] + bytes([value]) + whole[position + 1 :]
            try:
                assert parse(damaged) in (True, False, None)
            except BadReply:
                pass


class FakeSocket:
    """Stands in for a UDP socket. ``script`` maps a server to its replies, or to an error."""

    script: dict[str, object] = {}
    contacted: list[tuple[str, int]] = []
    timeouts: list[float] = []

    def __init__(self, family, kind):
        assert kind == socket.SOCK_DGRAM

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def settimeout(self, value):
        assert value > 0
        self.timeouts.append(value)

    def connect(self, address):
        self.contacted.append(address[:2])
        self.behaviour = self.script[address[0]]
        self.sent = 0

    def send(self, data):
        assert data[12:] == QUESTION
        self.query = data

    def recv(self, size):
        if isinstance(self.behaviour, Exception):
            raise self.behaviour
        if self.sent >= len(self.behaviour):
            raise TimeoutError
        data = self.behaviour[self.sent]
        self.sent += 1
        return self.query[:2] + data[2:] if data[:2] == struct.pack("!H", ID) else data


@pytest.fixture
def dns(monkeypatch):
    def install(script):
        FakeSocket.script, FakeSocket.contacted, FakeSocket.timeouts = script, [], []
        monkeypatch.setattr(mx.socket, "socket", FakeSocket)
        monkeypatch.setattr(mx, "system_nameservers", lambda: list(script))
        return FakeSocket

    return install


def test_lookup_asks_the_system_resolver_on_the_dns_port(dns):
    fake = dns({"192.0.2.1": [reply(MAIL)]})
    assert lookup_mx(DOMAIN) is True
    assert fake.contacted == [("192.0.2.1", 53)]


def test_lookup_ignores_a_stray_reply_and_waits_for_its_own(dns):
    dns({"192.0.2.1": [b"noise", reply(id_=ID + 1), reply(MAIL)]})
    assert lookup_mx(DOMAIN) is True


def test_lookup_stops_listening_to_a_server_that_sends_only_noise(dns):
    dns({"192.0.2.1": [b"noise"] * 10_000})
    assert lookup_mx(DOMAIN) is None


@pytest.mark.parametrize(
    "trouble", [TimeoutError(), OSError("unreachable"), [], [reply(flags=OK | 2)]]
)
def test_lookup_tries_the_next_server_then_gives_up_with_none(dns, trouble):
    dns({"192.0.2.1": trouble, "192.0.2.2": [reply(MAIL)]})
    assert lookup_mx(DOMAIN) is True
    dns({"192.0.2.1": trouble, "192.0.2.2": trouble})
    assert lookup_mx(DOMAIN) is None


def test_lookup_has_one_time_limit_and_a_server_limit(dns):
    fake = dns({f"192.0.2.{n}": [] for n in range(1, 30)})
    assert lookup_mx(DOMAIN, timeout_s=0.3) is None
    assert len(fake.contacted) <= 3
    assert max(fake.timeouts) <= 0.3


def test_lookup_is_none_without_a_resolver_or_a_usable_domain(dns):
    fake = dns({})
    assert lookup_mx(DOMAIN) is None
    dns({"192.0.2.1": [reply(MAIL)]})
    assert lookup_mx("not a domain") is None
    assert fake.contacted == []


def test_resolv_conf_is_read_for_nameservers():
    text = (
        "# comment\nsearch example.test\nnameserver 192.0.2.53 # local\n"
        "nameserver fe80::1%eth0\nnameserver nonsense\nnameserver\nnameserver 2001:db8::53\n"
    )
    assert mx.parse_resolv_conf(text) == ["192.0.2.53", "fe80::1%eth0", "2001:db8::53"]


def test_the_email_step_has_no_way_to_speak_smtp():
    folder = Path(mx.__file__).parent
    source = "\n".join(p.read_text(encoding="utf-8") for p in folder.glob("*.py"))
    assert not re.search(r"smtplib|SOCK_STREAM|create_connection|\b(25|465|587)\b", source)
