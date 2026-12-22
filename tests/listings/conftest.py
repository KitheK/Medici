"""Shared fixtures for the listing store. All names and companies are invented."""

from __future__ import annotations

import pytest

from medici.listings.store import init_listings
from medici.store.db import connect


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_listings(connection)
    yield connection
    connection.close()
