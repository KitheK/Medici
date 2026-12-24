"""Logos, keys, the profile and your data each have their own API file (E15-1)."""

from __future__ import annotations

import pytest

from medici.api import data, keys, logos, profile
from medici.api.schemas import ApiError
from medici.api.service import ROUTES, Answer, find_route

PNG = b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/keys"),
        ("PUT", "/api/keys/anthropic"),
        ("POST", "/api/keys/logos/test"),
        ("POST", "/api/keys/opt_outs/create"),
        ("POST", "/api/keys/logos/delete"),
        ("GET", "/api/profile"),
        ("PUT", "/api/profile/education"),
        ("GET", "/api/profile/preview.pdf"),
        ("POST", "/api/profile/suggest"),
        ("GET", "/api/data"),
        ("GET", "/api/data/export"),
        ("POST", "/api/data/delete"),
    ],
)
@pytest.mark.integration
def test_the_agreed_addresses_answer_not_available_until_they_are_built(client, method, path):
    reply = client.get(path) if method == "GET" else client.send(method, path)
    assert (reply.status, reply.json["error"]["code"]) == (503, "not_available")


@pytest.mark.integration
def test_there_is_no_logo_yet_so_the_page_shows_letters(client):
    listing = client.get("/api/listings").json["listings"][0]["id"]
    assert client.get(f"/api/listings/{listing}/logo").status == 404


def test_a_name_in_an_address_is_plain_words_only():
    assert find_route("PUT", "/api/keys/opt_outs").item == "opt_outs"
    for name in ("Anthropic", "a-b", "a.b", "a" * 31, "%61", "", "1"):
        with pytest.raises(ApiError):
            find_route("PUT", f"/api/keys/{name}")


def test_no_address_is_claimed_twice_and_every_part_can_answer_its_own():
    parts = [route for part in (logos, keys, profile, data) for route in part.ROUTES]
    addresses = [(method, path) for method, path, _ in (*ROUTES, *parts)]
    assert len(addresses) == len(set(addresses))
    for part in (logos, keys, profile, data):
        assert all(callable(getattr(part, name)) for _, _, name in part.ROUTES)


@pytest.mark.integration
def test_an_image_is_sent_as_its_own_type_and_only_this_browser_may_keep_it(client, monkeypatch):
    image = Answer(200, image=("image/png", PNG))
    monkeypatch.setattr(logos, "company_logo", lambda _service, _id, _body: image)
    reply = client.get("/api/listings/1/logo")
    assert (reply.status, reply.headers["content-type"], reply.body) == (200, "image/png", PNG)
    assert reply.headers["cache-control"] == "private, max-age=86400"
    assert reply.headers["x-content-type-options"] == "nosniff"
