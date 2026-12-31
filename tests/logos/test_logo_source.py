"""Fetching a company's icon from its own site, against an invented web (E15-11)."""

from __future__ import annotations

import json
import struct
import threading
import time
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

import pytest

from medici.logos.domains import Site, sites_for
from medici.logos.images import MAX_IMAGE, image_size, image_type
from medici.logos.source import Gone, Later, NoLogo, Sites

HOME = "https://oakmoss.example/"
TRUSTED = [Site("oakmoss.example", trusted=True)]
GUESSED = [Site("oakmoss.example", trusted=False)]


def png(size: int, mark: bytes = b"") -> bytes:
    head = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", size, size)
    return head + b"\x08\x06\0\0\0" + b"\0" * 40 + mark


def ico(*sizes: int, claims: int | None = None) -> bytes:
    """An icon file with a picture of each size. ``claims`` is what its list says instead."""
    pictures = [
        struct.pack("<IiiHHIIiiII", 40, n, 2 * n, 1, 32, 0, 0, 0, 0, 0, 0) for n in sizes or (32,)
    ]
    start, entries = 6 + 16 * len(pictures), b""
    for number, picture in enumerate(pictures):
        side = (claims or (sizes or (32,))[number]) % 256
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, 40, start + 40 * number)
        assert len(picture) == 40
    return struct.pack("<HHH", 0, 1, len(pictures)) + entries + b"".join(pictures)


def jpeg(width: int, height: int) -> bytes:
    note = b"\xff\xe1" + struct.pack(">H", 6) + b"\xff\xc0AB"  # looks like a size, but is not
    size = b"\xff\xc2" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\0"
    return b"\xff\xd8" + note + size + b"\xff\xda" + b"\0" * 20


def webp(width: int, height: int, kind: bytes = b"VP8X") -> bytes:
    if kind == b"VP8X":
        body = b"\0" * 4 + struct.pack("<I", width - 1)[:3] + struct.pack("<I", height - 1)[:3]
    elif kind == b"VP8L":
        body = b"\x2f" + struct.pack("<I", (width - 1) | (height - 1) << 14)
    else:
        body = b"\0\0\0\x9d\x01\x2a" + struct.pack("<HH", width, height)
    chunk = kind + struct.pack("<I", len(body)) + body + b"\0" * 20
    return b"RIFF" + struct.pack("<I", len(chunk) + 4) + b"WEBP" + chunk


def page(*links: str, title: str = "Oakmoss") -> bytes:
    return f"<html><head><title>{title}</title>{''.join(links)}</head><body>".encode()


def icon(href: str, rel: str = "icon", sizes: str = "") -> str:
    return f'<link rel="{rel}" href="{href}" sizes="{sizes}">'


class Response(BytesIO):
    def __init__(self, body: bytes, length: int | None = None) -> None:
        super().__init__(body)
        self.status = 200
        self.headers = {"Content-Length": str(len(body) if length is None else length)}


class Web:
    """Pages by address. A value is bytes, a status, an error, or where it redirects to."""

    def __init__(self, pages: dict) -> None:
        self.pages = {"https://oakmoss.example/robots.txt": b"User-agent: *\nAllow: /\n", **pages}
        self.asked: list[str] = []
        self.sent_at: list[tuple[str, float]] = []
        self.now = 100.0

    def open(self, request, timeout=None):
        url = request.full_url
        assert not request.get_header("Cookie") and not request.get_header("Authorization")
        self.asked.append(url)
        self.sent_at.append((urlsplit(url).netloc, self.now))
        answer = self.pages.get(url, 404)
        if isinstance(answer, Response):
            return answer
        if isinstance(answer, bytes):
            return Response(answer)
        if isinstance(answer, Exception):
            raise answer
        location = answer if isinstance(answer, str) else ""
        code = 301 if isinstance(answer, str) else answer
        raise HTTPError(url, code, "no", {"Location": location}, None)

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def find(self, company="Oakmoss", sites=TRUSTED, *, listed=lambda: True):
        source = Sites(urlopen_fn=self.open, clock=lambda: self.now, sleep=self.sleep)
        return source.find(company, sites, still_listed=listed)

    @property
    def icons(self) -> list[str]:
        return [url for url in self.asked if not url.endswith(("robots.txt", ".example/"))]


def test_the_largest_icon_is_taken():
    links = [
        icon("/32.png", sizes="32x32"),
        icon("/512.png", sizes="512x512"),
        icon("/192.png", sizes="any 192x192"),
        icon("/touch.png", rel="apple-touch-icon"),  # 180 when it does not say
    ]
    web = Web({HOME: page(*links), "https://oakmoss.example/512.png": png(512)})
    assert web.find() == ("oakmoss.example", png(512))
    assert web.icons == ["https://oakmoss.example/512.png"]


def test_an_icon_that_cannot_be_used_makes_way_for_the_next():
    links = [icon("a.png", sizes="128x128"), icon("b.svg", sizes="any"), icon("c.png")]
    web = Web(
        {
            HOME: page('<base href="/static/">', *links),
            "https://oakmoss.example/static/a.png": b"<html>not an image",
            "https://oakmoss.example/static/c.png": png(48),
        }
    )
    assert web.find()[1] == png(48)


def test_a_small_business_with_only_a_favicon():
    web = Web({HOME: page(), "https://oakmoss.example/favicon.ico": ico()})
    assert web.find() == ("oakmoss.example", ico())
    assert image_type(ico()) == "image/x-icon"


def test_a_site_that_shuts_its_home_page_may_still_have_a_favicon():
    web = Web({HOME: 403, "https://oakmoss.example/favicon.ico": ico()})
    assert web.find()[1] == ico()


@pytest.mark.parametrize("bad", [404, 500, b"", b"<svg><script/></svg>", png(1), b"GIF89a"])
def test_what_is_not_a_usable_image_is_no_logo(bad):
    web = Web({HOME: page(icon("/i.png")), "https://oakmoss.example/i.png": bad})
    with pytest.raises(NoLogo):
        web.find()


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (jpeg(40, 40), "image/jpeg"),
        (webp(40, 40), "image/webp"),
        (jpeg(8, 8), None),
        (webp(8, 8), None),
        (b"\xff\xd8\xff" + b"\0" * 40, None),
        (b"RIFF\0\0\0\0WEBP" + b"\0" * 40, None),
    ],
)
def test_other_kinds_of_image_are_told_by_their_content(data, kind):
    assert image_type(data) == kind


def test_a_company_is_never_asked_at_a_private_address(monkeypatch):
    """With the real opener, which checks each address before it connects."""
    local = [(2, 1, 6, "", ("127.0.0.1", 443))]
    monkeypatch.setattr("socket.getaddrinfo", lambda *_args, **_options: local)
    monkeypatch.setattr("socket.socket.connect", lambda *_args: pytest.fail("it connected"))
    with pytest.raises(Later):
        Sites(sleep=lambda _seconds: None).find("Oakmoss", TRUSTED, still_listed=lambda: True)


def test_an_image_that_is_too_large_or_cut_short_is_not_used():
    for bad in (Response(png(200) + b"\0" * MAX_IMAGE), Response(png(200), length=9999)):
        with pytest.raises(NoLogo):
            Web({HOME: page(icon("/i.png")), "https://oakmoss.example/i.png": bad}).find()


CDN = "https://cdn.files.example/x/i.png"


def test_the_icon_may_be_on_the_image_server_the_companys_page_names():
    web = Web({HOME: page(icon(CDN, sizes="180x180")), CDN: png(180)})
    assert web.find()[1] == png(180)
    assert [url for url in web.asked if "cdn" in url] == [
        "https://cdn.files.example/robots.txt",
        CDN,
    ]


def test_an_image_server_is_asked_only_once_the_page_names_the_company():
    web = Web({HOME: page(icon(CDN), title="Someone else"), CDN: png(180)})
    with pytest.raises(NoLogo):
        web.find(sites=GUESSED)
    assert not [url for url in web.asked if "cdn" in url]


@pytest.mark.privacy
def test_the_rules_of_the_image_server_hold():
    rules = b"User-agent: *\nDisallow: /x\n"
    web = Web({HOME: page(icon(CDN)), CDN: png(180), "https://cdn.files.example/robots.txt": rules})
    with pytest.raises(NoLogo):
        web.find()
    assert CDN not in web.asked


@pytest.mark.privacy
def test_some_places_are_never_asked_for_an_icon():
    links = [
        icon("http://oakmoss.example/plain.png"),
        icon("data:image/png;base64,AAAA"),
        icon("https://media.linkedin.com/i.png"),
        icon("https://media.licdn.com/i.png"),
        icon("https://lnkd.in/i.png"),
        '<link rel="manifest" href="https://static.licdn.com/m.json">',
        icon("https://127.0.0.1/i.png"),
        icon("https://printer.local/i.png"),
        icon("https://user:secret@cdn.example.test/i.png"),
        icon("https://cdn.files.example:8443/i.png"),
    ]
    web = Web({HOME: page(*links)})
    with pytest.raises(NoLogo):
        web.find()
    assert {urlsplit(url).netloc for url in web.asked} == {"oakmoss.example"}


def test_a_redirect_is_followed_within_the_site_and_nowhere_else():
    www = "https://www.oakmoss.example/"
    web = Web({HOME: www, www: page(icon("/i.png")), f"{www}i.png": png(180)})
    assert web.find()[1] == png(180)
    web = Web({HOME: "https://parked.example/", "https://parked.example/": page(icon("/i.png"))})
    with pytest.raises(NoLogo):
        web.find()
    assert not [url for url in web.asked if "parked" in url]
    web = Web({HOME: "https://www.oakmoss.example/", www: HOME})  # round and round
    with pytest.raises(NoLogo):
        web.find()


def test_a_redirect_to_plain_http_on_the_same_site_is_followed_over_https():
    """Many sites send "oakmoss.example" to "http://www.oakmoss.example" and from there to https."""
    www = "https://www.oakmoss.example/"
    web = Web(
        {HOME: www.replace("https", "http"), www: page(icon("/i.png")), f"{www}i.png": png(180)}
    )
    assert web.find()[1] == png(180)
    assert all(url.startswith("https://") for url in web.asked)


def test_robots_txt_is_obeyed():
    rules = b"User-agent: *\nDisallow: /private\nDisallow: /favicon.ico\n"
    web = Web(
        {
            "https://oakmoss.example/robots.txt": rules,
            HOME: page(icon("/private/i.png")),
            "https://oakmoss.example/private/i.png": png(180),
            "https://oakmoss.example/favicon.ico": ico(),
        }
    )
    with pytest.raises(NoLogo):
        web.find()
    assert web.icons == ["https://oakmoss.example/apple-touch-icon.png"]  # the one allowed


def test_there_is_a_second_between_two_requests_to_a_host():
    links = [icon(f"/{n}.png") for n in range(5)]
    web = Web({HOME: page(*links)})
    with pytest.raises(NoLogo):
        web.find()
    times = [at for _host, at in web.sent_at]
    assert all(b - a >= 1 for a, b in zip(times, times[1:], strict=False))
    assert len(web.icons) <= 5  # three from the page, and the two usual places


@pytest.mark.parametrize(
    "said",
    [
        {"title": "Oakmoss | Home"},
        {"title": "Welcome to us - Oakmoss Inc."},
        {"title": "Careers", "more": '<meta property="og:site_name" content="OAKMOSS">'},
        {"title": "Careers", "more": '<meta name="application-name" content="Oakmoss">'},
    ],
)
def test_a_guess_is_used_when_its_home_page_names_the_company(said):
    links = [icon("/i.png"), said.get("more", "")]
    web = Web({HOME: page(*links, title=said["title"]), "https://oakmoss.example/i.png": png(180)})
    assert web.find(sites=GUESSED)[1] == png(180)


@pytest.mark.parametrize(
    "text", ["<title>Shop</title><script>Oakmoss</script>", "<svg><title>Oakmoss</title></svg>"]
)
def test_only_the_title_of_the_page_itself_can_name_the_company(text):
    page_text = f"<html><head>{text}</head><body> | Oakmoss | </body>".encode()
    web = Web({HOME: page_text, "https://oakmoss.example/favicon.ico": ico()})
    with pytest.raises(NoLogo):
        web.find(sites=GUESSED)


@pytest.mark.parametrize(
    "home",
    [
        page(title="Oakmoss Bakery"),
        page(title="This domain is for sale"),
        page(title="Oakmoss - this domain is for sale"),
        page(title="Oakmoss | Parked domain"),
        page(title=""),
        403,
    ],
)
def test_a_guess_whose_home_page_does_not_is_left_after_one_visit(home):
    web = Web({HOME: home, "https://oakmoss.example/favicon.ico": ico()})
    with pytest.raises(NoLogo):
        web.find(sites=GUESSED)
    assert web.asked == ["https://oakmoss.example/robots.txt", HOME]


def test_the_next_address_is_tried_when_the_first_is_not_the_company():
    second = "https://oakmoss.test/"
    web = Web(
        {
            HOME: page(title="Someone else"),
            second: page(icon("/i.png")),
            f"{second}i.png": png(180),
        }
    )
    sites = [*GUESSED, Site("oakmoss.test", trusted=False)]
    assert web.find(sites=sites) == ("oakmoss.test", png(180))


def test_nothing_is_asked_once_the_role_is_gone():
    web = Web({HOME: page()})
    with pytest.raises(Gone):
        web.find(listed=lambda: False)
    assert web.asked == []


@pytest.mark.parametrize("error", [URLError("Oakmoss is offline"), TimeoutError(), OSError()])
def test_a_network_failure_is_tried_again_sooner_and_quotes_nothing(error):
    web = Web({HOME: error})
    with pytest.raises(Later) as caught:
        web.find()
    assert "akmoss" not in str(caught.value)


@pytest.mark.parametrize("sites", [TRUSTED, GUESSED])
def test_a_computer_that_is_offline_does_not_mean_there_is_no_logo(sites):
    """A name that does not exist looks the same, so neither is written down as "none"."""
    web = Web({"https://oakmoss.example/robots.txt": URLError("no such name")})
    with pytest.raises(Later):
        web.find(sites=sites)
    assert web.asked == ["https://oakmoss.example/robots.txt"]


@pytest.mark.parametrize("status", [429, 503])
def test_a_site_that_is_busy_is_tried_again_sooner(status):
    with pytest.raises(Later):
        Web({HOME: status}).find()


OTHER = Site("oakmoss.test", trusted=False)
NO_NAME = {"https://oakmoss.test/robots.txt": URLError("no such name")}


def test_a_guess_that_does_not_exist_does_not_hide_the_answer_of_another():
    """Most ".ca" guesses do not exist. Else the same question is asked every hour."""
    with pytest.raises(NoLogo):
        Web({HOME: page(title="Someone else"), **NO_NAME}).find(sites=[*GUESSED, OTHER])


def test_a_companys_own_site_that_is_down_is_tried_again_whatever_the_guesses_say():
    web = Web({HOME: 503, "https://oakmoss.test/": page(title="Someone else")})
    with pytest.raises(Later):
        web.find(sites=[*TRUSTED, OTHER])


LEVER = "https://jobs.lever.co/oakmoss"
BOARD = Site(LEVER, trusted=True, board=True)
GUESS = Site("oakmoss.com", trusted=False, guessed=True)


def board(address: str = "https://www.oakmoss.example") -> bytes:
    return f'<a href="{address}">Oakmoss Home Page</a>'.encode()


def test_the_address_on_the_job_board_is_used_and_nothing_is_guessed():
    """A guess can lead to another company of the same name."""
    guess = "https://oakmoss.com/"
    web = Web({LEVER: board(), HOME: page(title="Hello"), guess: page(icon("/i.png"))})
    with pytest.raises(NoLogo):
        web.find(sites=[BOARD, GUESS])
    assert HOME in web.asked and guess not in web.asked
    web.pages[HOME] = page(icon("/i.png"), title="Hello")
    web.pages["https://oakmoss.example/i.png"] = png(180)
    assert web.find(sites=[BOARD, GUESS]) == ("oakmoss.example", png(180))


def test_the_link_may_be_at_the_foot_of_a_long_board():
    """Lever's pages were over half a megabyte, with the link at the end."""
    web = Web({LEVER: b"<p>job</p>" * 100_000 + board(), HOME: page(icon("/i.png"))})
    web.pages["https://oakmoss.example/i.png"] = png(180)
    assert web.find(sites=[BOARD])[0] == "oakmoss.example"


class Broken(Response):
    def read(self, *_args):
        raise ConnectionResetError


@pytest.mark.parametrize("answer", [500, 502, 504, Broken(b"")])
def test_a_board_with_a_fault_is_no_reason_to_guess_either(answer):
    web = Web({LEVER: answer, "https://oakmoss.com/": page(icon("/i.png"))})
    with pytest.raises(Later):
        web.find(sites=[BOARD, GUESS])
    assert "https://oakmoss.com/" not in web.asked


def test_a_guessed_site_that_is_busy_exists_so_it_is_tried_again():
    web = Web({LEVER: b"<p>Jobs</p>", "https://oakmoss.com/": 429})
    with pytest.raises(Later):
        web.find(sites=[BOARD, GUESS])


def test_once_the_board_names_the_site_nobody_else_is_visited():
    other = Site("helper.example", trusted=False)
    web = Web({LEVER: board(), HOME: page()})
    with pytest.raises(NoLogo):
        web.find(sites=[BOARD, other, GUESS])
    assert not [url for url in web.asked if "helper" in url]


def test_a_small_company_does_not_get_the_logo_of_a_large_one_with_its_name():
    web = Web({LEVER: board(), HOME: page()})
    with pytest.raises(NoLogo):
        web.find("TD", sites=[BOARD, Site("td.com", trusted=True)])
    assert not [url for url in web.asked if "td.com" in url]


def test_a_board_that_names_no_site_leaves_the_other_addresses():
    guess = "https://oakmoss.com/"
    web = Web({LEVER: b"<p>Jobs</p>", guess: page(icon("/i.png")), f"{guess}i.png": png(180)})
    assert web.find(sites=[BOARD, GUESS])[0] == "oakmoss.com"


def test_a_board_that_cannot_be_read_now_is_no_reason_to_guess():
    web = Web({LEVER: 503, "https://oakmoss.com/": page(icon("/i.png"))})
    with pytest.raises(Later):
        web.find(sites=[BOARD, GUESS])
    assert "https://oakmoss.com/" not in web.asked


@pytest.mark.parametrize(
    "line", ["&copy; 2026 Oakmoss Inc. All rights reserved.", "Copyright © 2019–2026 Oakmoss"]
)
def test_the_copyright_line_may_name_the_company(line):
    body = page(icon("/i.png"), title="Maps for all") + f"<footer><p>{line}</p>".encode()
    web = Web({HOME: body, "https://oakmoss.example/i.png": png(180)})
    assert web.find(sites=GUESSED)[1] == png(180)


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><path d="M0 0h9v9z"/></svg>'


@pytest.mark.parametrize("line", ["© 2026 oakmoss.com", "© Oakmoss.example, all rights reserved"])
def test_an_address_in_the_copyright_line_is_not_a_name(line):
    """A page for a parked address says only this."""
    body = page(icon("/i.png"), title="Welcome") + f"<p>{line}</p>".encode()
    with pytest.raises(NoLogo):
        Web({HOME: body, "https://oakmoss.example/i.png": png(180)}).find(sites=GUESSED)


def test_a_drawing_is_taken_before_any_picture():
    web = Web(
        {
            HOME: page(icon("/512.png", sizes="512x512"), icon("/i.svg", sizes="any")),
            "https://oakmoss.example/i.svg": SVG,
        }
    )
    assert web.find()[1] == SVG
    assert image_type(b"\xef\xbb\xbf<?xml version='1.0'?>\n<!-- x -->" + SVG) == "image/svg+xml"


@pytest.mark.privacy
@pytest.mark.parametrize(
    "part",
    [
        "<script>1</script>",
        "<SCRIPT/>",
        '<path onload="x()"/>',
        "<path onclick = 'x()'/>",
        "<foreignObject/>",
        '<image href="https://tracker.example/i.png"/>',
        '<use xlink:href="//tracker.example/a.svg#x"/>',
        "<style>@import 'https://tracker.example/a.css';</style>",
        "<style>a{background:url(https://tracker.example/i.png)}</style>",
        '<a href="javascript:x()"/>',
        '<animate attributeName="href"/>',
        "<animateTransform/>",
        '<style><g/>@import "https://tracker.example/a.css";</style>',
        '<a-b:script xmlns:a-b="http://www.w3.org/2000/svg"/>',
        '<x:div xmlns:x="http://www.w3.org/1999/xhtml"/>',
        '<path style="fill:\\75rl(https://tracker.example/i.png)"/>',
        "<style>a{background:image-set('https://tracker.example/i.png' 1x)}</style>",
        '<path fill="url(&#104;ttps://tracker.example/a.svg)"/>',
    ],
)
def test_a_drawing_that_could_do_more_than_be_seen_is_refused(part):
    assert image_type(SVG.replace(b"<path", part.encode() + b"<path", 1)) is None


@pytest.mark.parametrize(
    "bad",
    [
        b'<!DOCTYPE svg [<!ENTITY a "aaaa">]>' + SVG,
        b"<html>" + SVG,
        b"<svg><path/></svg>",
        SVG.replace(b"M0", b"\xff\xfe"),
    ],
)
def test_what_only_looks_like_a_drawing_is_refused(bad):
    assert image_type(bad) is None


def test_a_hostile_file_is_refused_at_once():
    """Work that grows with each comment, or depth, would stop the whole app."""
    started = time.monotonic()
    for bad in (
        b"<!---->" * 30_000,
        b"<!--" * 60_000,
        b" " * 250_000,
        SVG.replace(b"<path", b"<g>" * 60_000 + b"<path"),
        SVG.replace(b"<path", b"<g>" * 30_000 + b"</g>" * 30_000 + b"<script/><path"),
    ):
        assert image_type(bad) is None
    assert time.monotonic() - started < 5


@pytest.mark.parametrize(
    "part",
    [
        "<title>a" + " " * 400_000 + "a</title>",
        "copyright" + "\n" * 400_000,
        "© " * 200_000,
        "<title>" + "-" * 400_000,
        '"publicWebsite"' + " " * 400_000,
    ],
)
def test_a_hostile_page_takes_no_time(part):
    started = time.monotonic()
    web = Web({LEVER: part.encode(), HOME: f"<html>{part}".encode()})
    with pytest.raises(NoLogo):
        web.find(sites=[BOARD, *GUESSED])
    assert time.monotonic() - started < 5


def test_a_drawing_that_doubles_itself_again_and_again_is_refused():
    """Thirty small groups, each drawing the next one twice, would hold the browser up."""
    groups = "".join(
        f'<g id="a{n}"><use href="#a{n + 1}"/><use href="#a{n + 1}"/></g>' for n in range(30)
    )
    assert image_type(SVG.replace(b"<path", groups.encode() + b"<path", 1)) is None


def test_a_drawing_from_an_editor_keeps_its_notes():
    notes = b'<metadata><n:x xmlns:n="http://editor.example/ns">Made here</n:x></metadata><path'
    assert image_type(SVG.replace(b"<path", notes, 1)) == "image/svg+xml"


def test_a_drawing_that_is_refused_makes_way_for_the_manifest():
    links = [icon("/i.svg"), icon("/16.png", sizes="16x16"), '<link rel="manifest" href="/m">']
    web = Web({HOME: page(*links), "https://oakmoss.example/i.svg": b"<svg><script/></svg>"})
    web.pages |= {
        "https://oakmoss.example/m": MANIFEST,
        "https://oakmoss.example/512.png": png(512),
        "https://oakmoss.example/16.png": png(16),
    }
    assert web.find()[1] == png(512)


def test_a_drawing_may_use_its_own_parts():
    inside = b'<defs><g id="a"/></defs><use href="#a"/><path fill="url(#b)"/><path'
    assert image_type(SVG.replace(b"<path", inside, 1)) == "image/svg+xml"


MANIFEST = b"""{"icons": [{"src": "icons/192.png", "sizes": "192x192"},
 {"src": "/512.png", "sizes": "384x384 512x512"},
 {"src": "/mono.png", "sizes": "900x900", "purpose": "monochrome"}]}"""


def test_small_icons_make_way_for_the_ones_in_the_manifest():
    link = '<link rel="manifest" href="/app/site.webmanifest">'
    web = Web(
        {
            HOME: page(icon("/32.png", sizes="32x32"), link),
            "https://oakmoss.example/app/site.webmanifest": MANIFEST,
            "https://oakmoss.example/app/icons/192.png": png(192),
        }
    )
    assert web.find()[1] == png(192)
    assert web.icons == [
        "https://oakmoss.example/32.png",
        "https://oakmoss.example/app/site.webmanifest",
        "https://oakmoss.example/512.png",
        "https://oakmoss.example/app/icons/192.png",
    ]


@pytest.mark.privacy
def test_a_manifest_cannot_send_medici_to_a_host_the_page_did_not_name():
    cdn = "https://cdn.files.example"
    link = f'<link rel="manifest" href="{cdn}/m.json">'
    icons = (
        b'{"icons": [{"src": "https://third.example/i.png", "sizes": "512x512"},'
        b' {"src": "i.png", "sizes": "192x192"}]}'
    )
    web = Web({HOME: page(link), f"{cdn}/m.json": icons, f"{cdn}/i.png": png(192)})
    assert web.find()[1] == png(192)
    assert not [url for url in web.asked if "third" in url]


def test_the_manifest_is_not_read_when_the_page_has_a_large_icon():
    link = '<link rel="manifest" href="/m.json">'
    web = Web({HOME: page(icon("/i.png", sizes="180x180"), link)})
    web.pages["https://oakmoss.example/i.png"] = png(180)
    web.find()
    assert "https://oakmoss.example/m.json" not in web.asked


@pytest.mark.parametrize("bad", [b"[]", b"{", b'{"icons": 5}', b'{"icons": [5, {"src": 5}]}'])
def test_a_damaged_manifest_changes_nothing(bad):
    link = '<link rel="manifest" href="/m.json">'
    web = Web({HOME: page(icon("/32.png", sizes="32x32"), link)})
    web.pages |= {"https://oakmoss.example/m.json": bad, "https://oakmoss.example/32.png": png(32)}
    assert web.find()[1] == png(32)


def test_several_searches_share_the_wait_for_one_site():
    """Two threads, one source: still a second between two requests to a site."""
    web = Web({HOME: page()})
    source = Sites(urlopen_fn=web.open, clock=lambda: web.now, sleep=web.sleep)

    def search():
        with pytest.raises(NoLogo):
            source.find("Oakmoss", TRUSTED, still_listed=lambda: True)

    threads = [threading.Thread(target=search) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    times = [at for _host, at in web.sent_at]
    assert len(times) == 1 + 4 * 3 and web.asked.count(web.asked[0]) == 1  # robots.txt once
    assert all(b - a >= 1 for a, b in zip(times, times[1:], strict=False))


def test_the_names_of_one_site_share_the_wait():
    www = "https://www.oakmoss.example/"
    web = Web({HOME: www, www: page(icon(f"{HOME}i.png")), f"{HOME}i.png": png(180)})
    web.find()
    times = [at for _host, at in web.sent_at]
    assert len({host for host, _at in web.sent_at}) == 2
    assert all(b - a >= 1 for a, b in zip(times, times[1:], strict=False))


def test_rules_that_could_not_be_read_are_no_answer_for_another_name_either():
    web = Web({"https://oakmoss.example/robots.txt": URLError("offline")})
    source = Sites(urlopen_fn=web.open, clock=lambda: web.now, sleep=web.sleep)
    for company in ("Oakmoss", "Oakmoss Inc."):
        with pytest.raises(Later):
            source.find(company, TRUSTED, still_listed=lambda: True)


def test_a_long_page_is_read_only_at_its_start():
    body = page(icon("/i.png")) + b"x" * 5_000_000
    web = Web({HOME: body, "https://oakmoss.example/i.png": png(180)})
    assert web.find()[1] == png(180)


# The real size (E15-13)


@pytest.mark.parametrize(
    ("data", "size"),
    [
        (png(180), (180, 180)),
        (jpeg(300, 200), (300, 200)),
        (jpeg(300, 200).replace(b"\xff\xc2", b"\xff\xff\xff\xc2"), (300, 200)),  # filled up
        (webp(300, 200), (300, 200)),
        (webp(300, 200, b"VP8L"), (300, 200)),
        (webp(300, 200, b"VP8 "), (300, 200)),
        (ico(16), (16, 16)),
        (ico(16, 48, 32), (48, 48)),
        (ico(256), (256, 256)),
        (ico(16, claims=256), (16, 16)),  # the picture itself counts, not the list
        (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 40"/>', (80, 40)),
        (b'<svg xmlns="http://www.w3.org/2000/svg" width="20px" height="10"/>', (20, 10)),
        (b"", None),
        (b"<html>", None),
        (png(180)[:20], None),
        (jpeg(300, 200)[:12], None),
        (ico(48)[:30], None),
        (b"\0\0\1\0\xff\xff" + b"\xff" * 60, None),
        (b"\xff\xd8" + b"\xff\xe1\0\0" * 60_000, None),
    ],
)
def test_the_size_is_read_from_the_image_itself(data, size):
    assert image_size(data) == size


def test_a_png_inside_an_icon_file_is_measured_too():
    inside = png(256)
    entry = struct.pack("<BBBBHHII", 16, 16, 0, 0, 1, 32, len(inside), 22)
    assert image_size(struct.pack("<HHH", 0, 1, 1) + entry + inside) == (256, 256)


def site(*links: str, **files: bytes) -> Web:
    """A home page, and files by name: ``_`` stands for the full stop."""
    pages = {f"{HOME}{name.replace('_', '.')}": data for name, data in files.items()}
    return Web({HOME: page(*links), **pages})


def test_a_page_that_overstates_an_icon_does_not_end_the_search():
    links = [icon("/a.png", sizes="512x512"), icon("/b.png", sizes="32x32")]
    web = site(*links, a_png=png(32), b_png=png(180))
    assert web.find()[1] == png(180)


def test_the_search_stops_at_the_first_icon_that_really_measures_128():
    links = [icon("/a.png", sizes="180x180"), icon("/b.png", sizes="96x96")]
    web = site(*links, a_png=png(128), b_png=png(512))
    assert web.find()[1] == png(128)
    assert web.icons == [f"{HOME}a.png"]


@pytest.mark.parametrize("best", ["b.png", "m.png", "l.png", "apple-touch-icon.png", "favicon.ico"])
def test_the_largest_of_all_places_is_used(best):
    data = {"@type": "Organization", "url": HOME, "logo": "/l.png"}
    links = [
        icon("/a.png", sizes="48x48"),
        icon("/b.png", sizes="32x32"),
        '<link rel="manifest" href="/m.json">',
        f'<script type="application/ld+json">{json.dumps(data)}</script>',
    ]
    web = site(*links, a_png=png(48))
    names = ("b.png", "m.png", "l.png", "apple-touch-icon.png", "favicon.ico")
    web.pages |= {HOME + name: png(100 if name == best else 40) for name in names}
    web.pages[f"{HOME}m.json"] = b'{"icons": [{"src": "/m.png", "sizes": "40x40"}]}'
    assert web.find()[1] == png(100)
    assert len(web.icons) == 7


def test_a_small_icon_is_better_than_none():
    assert site(icon("/a.png"), a_png=png(16)).find()[1] == png(16)


def test_an_icon_file_drawn_from_the_top_down_is_measured_too():
    data = ico(48)
    height = struct.pack("<i", 96)
    assert image_size(data.replace(height, struct.pack("<i", -96), 1)) == (48, 48)


def test_there_is_a_limit_on_the_images_of_one_site():
    many = [{"src": f"/m{n}.png", "sizes": "64x64"} for n in range(20)]
    data = {"@type": "Brand", "url": HOME, "logo": [f"/l{n}.png" for n in range(20)]}
    links = [icon(f"/{n}.png") for n in range(20)] + [
        '<link rel="manifest" href="/m.json">',
        f'<script type="application/ld+json">{json.dumps(data)}</script>',
    ]
    web = site(*links)
    web.pages[f"{HOME}m.json"] = json.dumps({"icons": many}).encode()
    with pytest.raises(NoLogo):
        web.find()
    assert len([url for url in web.icons if not url.endswith("m.json")]) == 8


def with_data(data: object, **files: bytes) -> Web:
    block = data if isinstance(data, str) else json.dumps(data)
    return site(f'<script type="application/ld+json">{block}</script>', **files)


@pytest.mark.parametrize(
    "data",
    [
        {"@type": "Organization", "name": "Oakmoss Inc.", "logo": "/l.png"},
        {"@type": "Corporation", "url": HOME, "logo": {"@type": "ImageObject", "url": "/l.png"}},
        {"@graph": [{"@type": "WebSite", "publisher": {"url": HOME, "logo": "/l.png"}}]},
        [{"@type": "Brand", "name": "Oakmoss", "logo": [{"contentUrl": f"{HOME}l.png"}]}],
    ],
)
def test_the_logo_in_the_structured_data_of_the_company(data):
    web = with_data(data, l_png=png(300), favicon_ico=ico(16))
    assert web.find()[1] == png(300)


@pytest.mark.parametrize(
    "data",
    [
        {"@type": "Organization", "name": "Someone else", "logo": "/l.png"},
        {"@type": "Organization", "url": "https://partner.example/", "logo": "/l.png"},
        {"@type": "Organization", "logo": "/l.png"},  # whose?
        {"@type": "Organization", "@id": f"{HOME}#acme", "name": "Acme", "logo": "/l.png"},
        {"@type": "Organization", "@id": f"{HOME}#acme", "logo": "/l.png"},
        {"@type": "Brand", "url": f"{HOME}brands/acme", "name": "Acme", "logo": "/l.png"},
        {"@type": "Brand", "url": f"{HOME}brands/acme", "logo": "/l.png"},
        {"@type": "Organization", "name": "Oakmoss", "image": "/l.png"},
        {"@type": "Organization", "name": "Oakmoss", "logo": 5},
        {"@type": "Organization", "name": "Oakmoss", "logo": "https://media.licdn.com/l.png"},
        "{oops",
        "[" * 50_000,
        "5",
    ],
)
def test_structured_data_that_is_not_the_companys_logo_changes_nothing(data):
    web = with_data(data, l_png=png(300), favicon_ico=ico(16))
    assert web.find()[1] == ico(16)
    assert {urlsplit(url).hostname for url in web.asked} == {"oakmoss.example"}


@pytest.mark.parametrize(
    ("logo", "taken"),
    [
        (png(300), True),
        (jpeg(125, 100), True),
        (jpeg(80, 100), True),
        (jpeg(300, 200), False),
        (jpeg(200, 300), False),
        (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 232 124"/>', False),
        (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"/>', True),
        (b'<svg xmlns="http://www.w3.org/2000/svg"/>', False),  # no way to tell
    ],
)
def test_only_a_logo_that_is_about_square_is_taken_from_structured_data(logo, taken):
    data = {"@type": "Organization", "name": "Oakmoss", "logo": "/l.png"}
    web = with_data(data, l_png=logo, favicon_ico=ico(16))
    assert web.find()[1] == (logo if taken else ico(16))


def website(web, company="Oakmoss", *, link=None, text=None):
    source = Sites(urlopen_fn=web.open, clock=lambda: web.now, sleep=web.sleep)
    return source.website(company, sites_for(company, link, None, text))


OWN_BOARD = "https://jobs.lever.co/oakmoss"
ON_BOARD = {
    "https://jobs.lever.co/robots.txt": b"User-agent: *\nAllow: /\n",
    OWN_BOARD: b'<a href="https://www.oakmoss-labs.example/">Oakmoss Home Page</a>',
}


def test_the_website_is_the_one_the_employer_put_on_its_job_board():
    web = Web(ON_BOARD)
    assert website(web, link=f"{OWN_BOARD}/1") == "oakmoss-labs.example"
    assert OWN_BOARD in web.asked and len(web.asked) == 2  # and nobody else is asked


def test_the_website_of_a_large_employer_is_known_and_nobody_is_asked():
    web = Web({})
    assert website(web, "Royal Bank of Canada") == "rbc.com"
    assert web.asked == []


def test_an_address_in_the_posting_that_has_the_companys_whole_name_is_its_website():
    web = Web({})
    assert website(web, text="See https://oakmoss.example about it.") == "oakmoss.example"
    assert website(web, link="https://careers.oakmoss.example/1") == "oakmoss.example"
    assert web.asked == []


@pytest.mark.parametrize("ending", ["jobs", "careers"])
def test_a_site_only_for_jobs_is_not_where_the_people_are(ending):
    web = Web({})
    assert website(web, link=f"https://www.oakmoss.{ending}/en/1") is None
    assert (
        website(web, link=f"https://oakmoss.{ending}/1", text="https://oakmoss.example")
        == "oakmoss.example"
    )
    assert web.asked == []


@pytest.mark.parametrize(("title", "found"), [("Oakmoss", "omoss.example"), ("Fernhill", None)])
def test_any_other_address_in_the_posting_must_name_the_company(title, found):
    web = Web(
        {"https://omoss.example/robots.txt": b"", "https://omoss.example/": page(title=title)}
    )
    assert website(web, text="See https://omoss.example for more.") == found


@pytest.mark.privacy
def test_an_address_made_from_the_name_alone_is_never_the_website():
    """It may be a namesake's, and an email guess at it would go to a stranger."""
    web = Web({f"https://oakmoss.{end}/": page() for end in ("com", "ca")})
    assert website(web) is None
    assert web.asked == []


@pytest.mark.parametrize("answer", [URLError("no"), 503, 403, 404, "https://other.example/"])
def test_when_the_job_board_cannot_be_read_no_other_address_is_tried(answer):
    web = Web({**ON_BOARD, OWN_BOARD: answer})
    assert website(web, link=f"{OWN_BOARD}/1", text="https://oakmoss.example") is None


def test_a_job_board_that_names_no_website_leaves_the_posting_to_say():
    web = Web({**ON_BOARD, OWN_BOARD: b"<p>Jobs</p>"})
    assert website(web, link=f"{OWN_BOARD}/1", text="https://oakmoss.example") == "oakmoss.example"


@pytest.mark.privacy
def test_robots_txt_closes_a_job_board_for_the_website_too():
    web = Web({**ON_BOARD, "https://jobs.lever.co/robots.txt": b"User-agent: *\nDisallow: /\n"})
    assert website(web, link=f"{OWN_BOARD}/1", text="https://oakmoss.example") is None
    assert OWN_BOARD not in web.asked


def test_a_site_only_for_jobs_does_not_count_on_a_job_board_either():
    board = b'<a href="https://oakmoss.careers/">Oakmoss Home Page</a>'
    web = Web({**ON_BOARD, OWN_BOARD: board})
    assert website(web, link=f"{OWN_BOARD}/1") is None
    assert website(web, link=f"{OWN_BOARD}/1", text="https://oakmoss.example") == "oakmoss.example"
