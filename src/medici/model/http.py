"""Shared HTTP helpers and address check for model clients."""

from __future__ import annotations

import http.client
import ipaddress
import json
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from medici.model.client import TransportError


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """urllib would resend the key header to wherever a redirect points."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def is_loopback_url(url: str) -> bool:
    """True only for a plain http(s) URL whose host is this machine."""
    if any(char.isspace() or not char.isprintable() for char in url):
        return False
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        _ = parts.port  # raises ValueError when the port is not a number
        if parts.scheme not in {"http", "https"} or "@" in parts.netloc or "%" in parts.netloc:
            return False
        if parts.query or parts.fragment:
            return False
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def default_post_json(
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    *,
    provider: str,
) -> dict[str, Any]:
    """POST JSON to ``url`` and return the decoded response object.

    Errors drop their cause (``from None``): it can hold the key or the response body.
    """
    handlers: list[urllib.request.BaseHandler] = [_RefuseRedirects()]
    if is_loopback_url(url):
        # A configured proxy would carry the prompt off this machine.
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    try:
        request = urllib.request.Request(
            url, data=json.dumps(body).encode(), headers=headers, method="POST"
        )
        with opener.open(request, timeout=120) as response:
            data = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        exc.close()
        raise TransportError(f"{provider} HTTP {exc.code}") from None
    except (OSError, http.client.HTTPException) as exc:
        raise TransportError(f"{provider} request failed: {type(exc).__name__}") from None
    except ValueError:
        # An invalid header value (its message quotes the key) or a body that is not JSON.
        raise TransportError(f"{provider} request or response was not valid") from None
    if not isinstance(data, dict):
        raise TransportError(f"{provider} response was not a JSON object")
    return data


def get_status(url: str, headers: dict[str, str]) -> int:
    """The status of a GET. The answer itself is not read, and a redirect is not followed."""
    opener = urllib.request.build_opener(_RefuseRedirects())
    try:
        request = urllib.request.Request(url, headers=headers, method="GET")
        with opener.open(request, timeout=15) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code
    except (OSError, http.client.HTTPException, ValueError) as exc:
        # The message could quote the key.
        raise TransportError(f"request failed: {type(exc).__name__}") from None
