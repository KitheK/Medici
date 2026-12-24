"""Asking Logo.dev for one company's logo, against an invented Logo.dev."""

from __future__ import annotations

import json
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import pytest

from medici.logos.source import (
    MAX_IMAGE,
    Gone,
    LogoDev,
    NoLogo,
    NotReady,
    Stopped,
    image_type,
    same_company,
)

KEY = "sk_invented_000001"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40
SIGNED = "https://img.logo.dev/assets/SEALED"


class Response(BytesIO):
    def __init__(self, body: bytes, status: int = 200, length: int | None = None) -> None:
        super().__init__(body)
        self.status = status
        self.headers = {"Content-Length": str(len(body) if length is None else length)}


def logo_answer(url: str = SIGNED) -> dict:
    return {"data": {"object": "image", "status": "ready", "url": url}, "metadata": {}}


class Site:
    """Logo.dev, answering from this test. A value may be an error, bytes, or a dict for JSON."""

    def __init__(self, **answers) -> None:
        self.answers = {
            "robots": b"User-agent: *\nAllow: /\n",
            "search": {"data": [{"name": "Brightloom Analytics", "domain": "b.example.test"}]},
            "logo": logo_answer(),
            "image": PNG,
            **answers,
        }
        self.asked: list[tuple[str, str | None]] = []
        self.sent_at: list[tuple[str, float]] = []
        self.now = 100.0

    def open(self, request, timeout=None):
        url = request.full_url
        self.asked.append((url, request.get_header("Authorization")))
        self.sent_at.append((urlsplit(url).netloc, self.now))
        path = urlsplit(url).path
        kind = {"/robots.txt": "robots", "/v2/search": "search", "/v2/brands/logo": "logo"}
        answer = self.answers[kind.get(path, "image")]
        if isinstance(answer, int):
            if answer >= 300:
                headers = {"Location": "https://other.example.test/x"}
                raise HTTPError(url, answer, "no", headers, None)
            return Response(b"{}", answer)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, Response):
            return answer
        return Response(answer if isinstance(answer, bytes) else json.dumps(answer).encode())

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def source(self) -> LogoDev:
        return LogoDev(urlopen_fn=self.open, clock=lambda: self.now, sleep=self.sleep)

    def find(self, name="Brightloom Analytics", *, listed=lambda: True) -> bytes:
        return self.source().find(name, KEY, still_listed=listed)


def test_a_logo_comes_from_the_signed_address_without_the_key():
    site = Site()
    assert site.find() == PNG
    pages = [(url, key) for url, key in site.asked if not url.endswith("robots.txt")]
    bearer = f"Bearer {KEY}"
    assert [key for _url, key in pages] == [bearer, bearer, None]
    assert pages[-1][0] == SIGNED
    assert KEY not in "".join(url for url, _key in site.asked)


def test_only_the_company_name_is_sent():
    site = Site(search={"data": [{"name": "Salt & Fig?#", "domain": "saltfig.example.test"}]})
    site.find("Salt & Fig?#")
    search, logo = (urlsplit(url) for url, _key in site.asked if "/v2/" in url)
    assert parse_qs(search.query) == {"q": ["Salt & Fig?#"], "limit": ["1"]}
    assert parse_qs(logo.query) == {"name": ["Salt & Fig?#"]}


def test_nothing_is_sent_once_the_listing_is_gone():
    site = Site()
    with pytest.raises(Gone):
        site.find(listed=lambda: False)
    assert not [url for url, _key in site.asked if "/v2/" in url]
    # It can also go between the two questions.
    answers = iter([True, False])
    with pytest.raises(Gone):
        site.find(listed=lambda: next(answers))
    assert not [url for url, _key in site.asked if "/v2/brands" in url]


def test_a_different_company_is_refused_before_its_logo_is_paid_for():
    site = Site(search={"data": [{"name": "Brightloom Bakery"}]})
    with pytest.raises(NoLogo):
        site.find()
    assert not [url for url, _key in site.asked if "/v2/brands" in url]


@pytest.mark.parametrize(
    ("asked", "found", "same"),
    [
        ("Brightloom Analytics Inc.", "Brightloom Analytics", True),
        ("Oakmoss Labs, L.L.C.", "oakmoss labs", True),
        ("Café Fennel", "Cafe Fennel", True),
        ("Salt & Fig", "Salt and Fig", True),
        ("Open Quill", "OpenQuill", True),
        ("Oakmoss", "Oakmoss Labs", False),
        ("Oakmoss Labs", "Oakmoss", False),
        ("Inc", "Co", False),
        ("!!!", "???", False),
        ("Oakmoss", None, False),
    ],
)
def test_only_the_same_name_counts_as_the_same_company(asked, found, same):
    assert same_company(asked, found) is same


def test_robots_txt_is_read_first_and_obeyed():
    site = Site(robots=b"User-agent: *\nDisallow: /v2/\n")
    with pytest.raises(Stopped):
        site.find()
    assert [url for url, _key in site.asked] == ["https://api.logo.dev/robots.txt"]
    site = Site(robots=URLError("no answer"))
    with pytest.raises(Stopped):
        site.find()
    assert len(site.asked) == 1


def test_robots_txt_of_the_image_host_is_obeyed_too():
    site = Site()
    source, real = site.source(), site.open

    def open_(request, timeout=None):
        if request.full_url == "https://img.logo.dev/robots.txt":
            site.answers["robots"] = b"User-agent: *\nDisallow: /assets/\n"
        return real(request, timeout)

    source._urlopen = open_
    with pytest.raises(Stopped):
        source.find("Brightloom Analytics", KEY, still_listed=lambda: True)
    assert SIGNED not in [url for url, _key in site.asked]


def test_each_host_is_asked_at_most_once_a_second():
    site = Site()
    source = site.source()
    for _ in range(3):
        source.find("Brightloom Analytics", KEY, still_listed=lambda: True)
    for host in ("api.logo.dev", "img.logo.dev"):
        times = [at for asked, at in site.sent_at if asked == host]
        assert len(times) > 3
        assert all(after - before >= 1 for before, after in zip(times, times[1:], strict=False))


@pytest.mark.parametrize("step", ["search", "logo", "image"])
@pytest.mark.parametrize("status", [301, 302, 307])
def test_a_redirect_is_never_followed(step, status):
    site = Site(**{step: status})
    with pytest.raises((NoLogo, Stopped)):
        site.find()
    assert {urlsplit(url).netloc for url, _key in site.asked} <= {"api.logo.dev", "img.logo.dev"}


@pytest.mark.parametrize(
    "url",
    [
        "https://img.logo.dev/brightloom.example.test?token=pk_invented",
        "https://img.logo.dev/name/Brightloom?token=pk_invented",
        "https://img.logo.dev/assets/../name/Brightloom",
        "https://img.logo.dev/assets/%2e%2e/name/Brightloom",
        "https://img.logo.dev/assets/x?token=pk_invented",
        "http://img.logo.dev/assets/x",
        "https://img.logo.dev:8443/assets/x",
        "https://img.logo.dev@other.example.test/assets/x",
        "https://other.example.test/assets/x",
        "https://img.logo.dev.example.test/assets/x",
        "file:///assets/x",
        "https://[broken/assets/x",
        "https://img.logo.dev/assets/x y",
        7,
        None,
    ],
)
def test_only_a_signed_download_address_is_fetched(url):
    site = Site(logo=logo_answer(url))
    with pytest.raises(NoLogo):
        site.find()
    assert not [asked for asked, _key in site.asked if "img.logo.dev" in asked]


@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_key_stops_every_question(status):
    with pytest.raises(Stopped) as stopped:
        Site(search=status).find()
    assert stopped.value.seconds == float("inf")
    # An expired download address says nothing about the key.
    with pytest.raises(NoLogo):
        Site(image=status).find()


@pytest.mark.parametrize(
    "problem", [402, 429, 500, 503, TimeoutError(), URLError("x"), b"not json"]
)
def test_a_problem_at_the_service_pauses_every_question(problem):
    with pytest.raises(Stopped) as stopped:
        Site(search=problem).find()
    assert 0 < stopped.value.seconds < 24 * 3600


@pytest.mark.parametrize(
    "answer", [404, 400, {"data": []}, {"data": None}, {"data": ["x"]}, {}, []]
)
def test_an_unknown_company_has_no_logo(answer):
    with pytest.raises(NoLogo):
        Site(search=answer).find()


def test_a_logo_still_being_prepared_is_asked_for_later():
    with pytest.raises(NotReady):
        Site(logo=202).find()


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (PNG, "image/png"),
        (b"\xff\xd8\xff\xe0" + b"\0" * 20, "image/jpeg"),
        (b"RIFF\x20\0\0\0WEBPVP8 " + b"\0" * 20, "image/webp"),
        (b"RIFF\x20\0\0\0WAVEfmt " + b"\0" * 20, None),
        (b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>", None),
        (b"<?xml version='1.0'?><svg/>", None),
        (b"GIF89a" + b"\0" * 20, None),
        (b"<html>", None),
        (b"", None),
        (PNG + b"\0" * MAX_IMAGE, None),
    ],
)
def test_an_image_is_known_by_its_content(data, kind):
    assert image_type(data) == kind


@pytest.mark.parametrize(
    "image",
    [b"<svg/>", b"", PNG + b"\0" * MAX_IMAGE, Response(PNG, length=len(PNG) + 5)],
    ids=["svg", "empty", "too large", "cut short"],
)
def test_anything_but_a_whole_small_image_is_refused(image):
    with pytest.raises(NoLogo):
        Site(image=image).find()


def test_no_error_repeats_the_key_or_the_company():
    problems = (401, 500, 404, TimeoutError(f"{KEY} Brightloom"), {"data": [{"name": "Oakmoss"}]})
    for problem in problems:
        with pytest.raises((NoLogo, Stopped)) as error:
            Site(search=problem).find()
        assert error.value.__cause__ is None
        assert error.value.__suppress_context__ or error.value.__context__ is None
        assert KEY not in str(error.value) and "Brightloom" not in str(error.value)
