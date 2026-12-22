"""Tests for the crawl path allowlist (issue E3-1)."""

from __future__ import annotations

import pytest

from medici.crawl.paths import is_crawlable_path


@pytest.mark.parametrize(
    "path",
    ["", "/", "/team/", "/Team", "/about-us", "/careers/fleet-intern.html", "/blog/",
     "/career/", "/press/", "/en/team/", "/en-gb/about", "/team.html"],
)
def test_homepage_and_allowlisted_sections_are_crawlable(path):
    assert is_crawlable_path(path)


@pytest.mark.parametrize(
    "path",
    ["/login", "/private/", "/customers/team", "/teamwork", "/team/../private/",
     "/team/%2e%2e/private/", "/team/%252e%252e/private/", "/team\\..\\private"],
)
def test_other_and_disguised_paths_are_not_crawlable(path):
    assert not is_crawlable_path(path)
