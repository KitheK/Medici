"""Ask Logo.dev for one company's logo. It is told the company's name and nothing else.

Three requests, each to a fixed host: the search says which company it would pick for the name, so
that another company's logo is neither shown nor paid for; the logo lookup answers with a signed
download address; the file is then fetched from there, without the key. The terms are summed up in
docs/frontend-plan.md.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from urllib.request import Request

from medici.fetch.connect import checked_opener
from medici.fetch.ratelimit import RateLimiter
from medici.fetch.robots import USER_AGENT, RobotsCache
from medici.logos.images import MAX_IMAGE, image_type

API = "https://api.logo.dev"
IMAGE_HOST = "img.logo.dev"
_TIMEOUT = 20  # Logo.dev asks for at least 15: it can prepare an image while we wait
_MAX_ANSWER = 256 * 1024
MINUTE, HOUR, DAY = 60.0, 3600.0, 24 * 3600.0

# Words that only say what kind of business it is. They count only at the end of a name.
_BUSINESS = frozenset(
    "ab ag bv co company corp corporation gmbh inc incorporated kk limited llc llp lp ltd nv oy"
    " plc pty sa sas spa srl ulc".split()
)


class NoLogo(Exception):
    """This company has none to show. ``seconds`` says how long to leave it before asking again."""

    def __init__(self, seconds: float = DAY) -> None:
        super().__init__("no logo for this company")
        self.seconds = seconds


class NotReady(Exception):
    """Logo.dev is preparing this company's logo, which it says usually takes under a minute."""


class Gone(Exception):
    """No live listing names the company any more, so nothing was sent."""


class Stopped(Exception):
    """Ask about no company for this long. A refused key stops everything until it changes."""

    def __init__(self, seconds: float) -> None:
        super().__init__("Logo.dev cannot be asked now")
        self.seconds = seconds


def _words(name: object) -> list[str]:
    if not isinstance(name, str):
        return []
    plain = unicodedata.normalize("NFKD", name).casefold().replace("&", " and ")
    plain = "".join(c for c in plain if not unicodedata.combining(c) and c not in ".'’")
    words = re.findall(r"\w+", plain)
    while len(words) > 1 and words[-1] in _BUSINESS:
        words.pop()
    return words


def same_company(asked: object, found: object) -> bool:
    """True only when the names agree, apart from case, accents, spacing and "Inc." or the like."""
    name = "".join(_words(asked))
    return bool(name) and name == "".join(_words(found))


def _is_download(url: object) -> bool:
    """Only a signed address may be fetched: passing on ordinary image addresses is not fair use."""
    if not isinstance(url, str) or not url.isascii() or not url.isprintable() or " " in url:
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return (
        (parts.scheme, parts.netloc) == ("https", IMAGE_HOST)
        and parts.path.startswith("/assets/")
        and not {".", ".."} & set(unquote(parts.path).split("/"))
        and "token" not in parse_qs(parts.query, keep_blank_values=True)
    )


class LogoDev:
    """``urlopen_fn``, ``clock`` and ``sleep`` replace the network and the waiting, for tests."""

    def __init__(
        self,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._urlopen = urlopen_fn or checked_opener().open  # follows no redirect
        self._limiter = RateLimiter(clock=clock, sleep=sleep)
        self._robots = RobotsCache()

    def find(self, company: str, key: str, *, still_listed: Callable[[], bool]) -> bytes:
        """The logo, or one of the exceptions above. ``still_listed`` is asked before each send."""
        found = self._ask("/v2/search", {"q": company, "limit": "1"}, key, still_listed)
        first = found[0] if isinstance(found, list) and found else None
        if not isinstance(first, dict) or not same_company(company, first.get("name")):
            raise NoLogo
        logo = self._ask("/v2/brands/logo", {"name": company}, key, still_listed)
        url = logo.get("url") if isinstance(logo, dict) else None
        if not _is_download(url):
            raise NoLogo
        status, image = self._get(url, {}, MAX_IMAGE)
        if status != 200 or image is None or image_type(image) is None:
            raise NoLogo(HOUR)
        return image

    def _ask(
        self, path: str, query: dict[str, str], key: str, still_listed: Callable[[], bool]
    ) -> Any:
        if not still_listed():
            raise Gone
        url = f"{API}{path}?{urlencode(query)}"
        status, body = self._get(url, {"Authorization": f"Bearer {key}"}, _MAX_ANSWER)
        if status == 202:
            raise NotReady
        if status in {400, 404}:
            raise NoLogo
        if status in {401, 403}:
            raise Stopped(float("inf"))
        if status == 402:  # out of credits
            raise Stopped(HOUR)
        if status == 429:
            raise Stopped(10 * MINUTE)
        try:
            if status != 200 or body is None:
                raise ValueError
            answer = json.loads(body)
        except (ValueError, RecursionError):
            raise Stopped(MINUTE) from None
        return answer.get("data") if isinstance(answer, dict) else None

    def _get(self, url: str, headers: dict[str, str], limit: int) -> tuple[int, bytes | None]:
        """The status and body. The body is None when it is over the limit or was cut short."""
        if not self._robots.can_fetch(
            url, urlopen_fn=self._urlopen, before_fetch=self._limiter.wait
        ):
            raise Stopped(HOUR)
        self._limiter.wait(urlsplit(url).netloc)
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT, **headers})
            with self._urlopen(request, timeout=_TIMEOUT) as response:
                body = _read(response, limit + 1)
                length = response.headers.get("Content-Length")
                status = response.status
        except HTTPError as error:
            error.close()
            return error.code, None
        except Exception:
            # Its message could quote the key or the company.
            raise Stopped(MINUTE) from None
        whole = len(body) <= limit and (length is None or length == str(len(body)))
        return status, body if whole else None


def _read(response: Any, limit: int) -> bytes:
    body = b""
    while len(body) < limit and (chunk := response.read(limit - len(body))):
        body += chunk
    return body
