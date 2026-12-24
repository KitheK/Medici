"""Which company names may be read at all (issue E14-5). No request is ever made here."""

from __future__ import annotations

import pytest

from medici.fetch import DomainRefused, Fetcher, NotAllowed, company_fetcher
from medici.fetch.allowlist import assert_allowed, company_host
from medici.fetch.robots import RobotsCache

IP_ADDRESSES = [
    "127.0.0.1",
    "127.1",
    "0x7f.1",
    "0177.0.0.1",
    "10.0.0.1.",
    "8.8.8.8",
    "169.254.169.254",
    "[::1]",
    "::ffff:127.0.0.1",
    "１２７.0.0.1",  # full-width digits, which name lookup reads as 127
    "8.8.8\u30028",  # an ideographic full stop, which name lookup reads as a dot
]
LOCAL_NAMES = ["localhost", "intranet", "2130706433", "files.local", "db.internal", "a.localhost"]
NEVER_READ = [
    "linkedin.com",
    "www.linkedin.com",
    "ca.linkedin.com",
    "LinkedIn.com.",
    "linkedin\u3002com",
    "linked\u00adin.com",  # a soft hyphen, which name lookup drops
]
NOT_NAMES = [
    "",
    "acme.example/path",
    "acme.example:22",
    "acme.example@other.example.test",
    "acme..example",
    "acme.example\r\nHost: x.example",
    "a b.example",
]


@pytest.mark.parametrize("domain", IP_ADDRESSES + LOCAL_NAMES + NEVER_READ + NOT_NAMES)
def test_a_name_that_is_not_a_company_site_is_refused(domain):
    with pytest.raises(DomainRefused):
        company_fetcher(domain)


@pytest.mark.parametrize("domain", ["127.0.0.1", "files.local", "linkedin.com", "a@b.example.test"])
def test_the_refusal_is_safe_to_show(domain):
    """The posting is untrusted text, so its own words are not repeated."""
    with pytest.raises(DomainRefused) as caught:
        company_host(domain)
    assert domain not in str(caught.value)


def test_a_refused_name_counts_as_not_allowed():
    """Every caller already handles ``NotAllowed`` as a site that cannot be read."""
    assert issubclass(DomainRefused, NotAllowed)


@pytest.mark.parametrize(
    "domain", ["realcompany.example", "www.realcompany.example", " RealCompany.Example. "]
)
def test_www_and_the_bare_name_are_one_site_and_nothing_else_is_allowed(domain):
    hosts = company_fetcher(domain)._company_hosts  # noqa: SLF001
    assert hosts == {"realcompany.example", "www.realcompany.example"}
    with pytest.raises(NotAllowed):
        assert_allowed("https://other.example/", company_hosts=hosts)


def test_a_company_name_with_accents_is_accepted():
    assert company_host("Bücher.example") == "bücher.example"


@pytest.mark.parametrize(
    "domain", ["linkedin.com", "8.8.8.8", "127.0.0.1", "[::1]", "db.internal", "linkedin\u3002com"]
)
def test_a_fetcher_built_directly_refuses_the_same_names(domain):
    """The batch and the agent build theirs from the listing's domain without this check."""

    def no_network(req, timeout=0):  # noqa: ARG001
        raise AssertionError(f"requested {req.full_url}")

    fetcher = Fetcher(company_hosts=frozenset({domain.strip("[]")}), urlopen_fn=no_network)
    with pytest.raises(NotAllowed):
        fetcher.get(f"https://{domain}/")


def test_a_company_fetcher_has_no_switch_for_the_test_site():
    with pytest.raises(TypeError):
        company_fetcher("realcompany.example", allow_fixture_hosts=True)


def test_robots_txt_is_never_read_with_an_unchecked_opener_by_default():
    with pytest.raises(TypeError):
        RobotsCache().can_fetch("https://realcompany.example/")
