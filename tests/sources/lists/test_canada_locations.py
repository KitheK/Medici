import pytest

from medici.sources.lists.canada import is_canadian


@pytest.mark.parametrize(
    "place",
    [
        "Toronto, ON, Canada",
        "Toronto, ON",
        "Toronto, ON,",
        "Toronto",
        "Toronto Headquarters",
        "Toronto, CA",
        "Toronto, Ontario, CA",
        "Toronto, CAN",
        "CAN - Remote",
        "CA-ON-Toronto",
        "Remote in Canada",
        "Remote, Canada",
        "Remote - US/Canada",
        "Remote, Québec",
        "Québec City, QC",
        "Montréal",
        "Ontario, Canada",
        "Ontario",
        "London, Ontario",
        "Hamilton, ON",
        "San Francisco, CA / Toronto, ON",
        "New York or Vancouver",
        "St. John's, NL, Canada",
        "Saskatoon, SK",
    ],
)
def test_canadian_places(place):
    assert is_canadian(place)


@pytest.mark.parametrize(
    "place",
    [
        "Ontario, CA",
        "Ontario, California",
        "Ontario, CA, USA",
        "Riverside-San Bernardino-Ontario, CA, CA",
        "Remote - Ontario, CA",
        "San Jose, CA",
        "CA",
        "Remote, CA",
        "La Cañada Flintridge, CA",
        "La Canada, CA",
        "Vancouver, WA",
        "Vancouver, Washington",
        "Waterloo, IA",
        "Waterloo, Belgium",
        "Ottawa, IL",
        "New Brunswick, NJ",
        "London",
        "London, UK",
        "Hamilton, New Zealand",
        "Amsterdam, NL",
        "Bratislava, SK",
        "Lima, PE",
        "Remote in USA",
        "Remote",
        "North America",
        "on site",
        "",
    ],
)
def test_other_places(place):
    assert not is_canadian(place)
