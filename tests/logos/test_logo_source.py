"""Fetching a company's icon from its own site, against an invented web (E15-11)."""

from __future__ import annotations

import struct
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

import pytest

from medici.logos.domains import Site
from medici.logos.images import MAX_IMAGE, image_type
from medici.logos.source import Gone, Later, NoLogo, Sites

HOME = "https://oakmoss.example/"
TRUSTED = [Site("oakmoss.example", trusted=True)]
GUESSED = [Site("oakmoss.example", trusted=False)]


def png(size: int, mark: bytes = b"") -> bytes:
    head = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", size, size)
    return head + b"\x08\x06\0\0\0" + b"\0" * 40 + mark


def ico(size: int = 32) -> bytes:
    return struct.pack("<HHHBBBBHHII", 0, 1, 1, size, size, 0, 0, 1, 32, 40, 22) + b"\0" * 40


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
    assert not [url for url in web.asked if url.endswith(".svg")]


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
        (b"\xff\xd8\xff" + b"\0" * 40, "image/jpeg"),
        (b"RIFF\0\0\0\0WEBP" + b"\0" * 40, "image/webp"),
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


def test_icons_on_other_sites_are_never_asked_for():
    links = [
        icon("https://cdn.example/i.png"),
        icon("//tracker.example/i.png"),
        icon("http://oakmoss.example/plain.png"),
        icon("data:image/png;base64,AAAA"),
        icon("https://static.oakmoss.example/i.png", sizes="16x16"),
    ]
    web = Web({HOME: page(*links), "https://static.oakmoss.example/i.png": png(64)})
    assert web.find()[1] == png(64)
    assert {urlsplit(url).hostname for url in web.asked} == {
        "oakmoss.example",
        "static.oakmoss.example",
    }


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
    assert web.icons == []


def test_there_is_a_second_between_two_requests_to_a_host():
    links = [icon(f"/{n}.png") for n in range(5)]
    web = Web({HOME: page(*links)})
    with pytest.raises(NoLogo):
        web.find()
    times = [at for _host, at in web.sent_at]
    assert all(b - a >= 1 for a, b in zip(times, times[1:], strict=False))
    assert len(web.icons) <= 4  # three from the page, and the favicon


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
    second = "https://oakmoss.other/"
    web = Web(
        {
            HOME: page(title="Someone else"),
            second: page(icon("/i.png")),
            f"{second}i.png": png(180),
        }
    )
    sites = [*GUESSED, Site("oakmoss.other", trusted=False)]
    assert web.find(sites=sites) == ("oakmoss.other", png(180))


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


OTHER = Site("oakmoss.other", trusted=False)
NO_NAME = {"https://oakmoss.other/robots.txt": URLError("no such name")}


def test_a_guess_that_does_not_exist_does_not_hide_the_answer_of_another():
    """Most ".ca" guesses do not exist. Else the same question is asked every hour."""
    with pytest.raises(NoLogo):
        Web({HOME: page(title="Someone else"), **NO_NAME}).find(sites=[*GUESSED, OTHER])


def test_a_companys_own_site_that_is_down_is_tried_again_whatever_the_guesses_say():
    web = Web({HOME: 503, "https://oakmoss.other/": page(title="Someone else")})
    with pytest.raises(Later):
        web.find(sites=[*TRUSTED, OTHER])


def test_a_long_page_is_read_only_at_its_start():
    body = page(icon("/i.png")) + b"x" * 5_000_000
    web = Web({HOME: body, "https://oakmoss.example/i.png": png(180)})
    assert web.find()[1] == png(180)
