from __future__ import annotations

import pytest

from tests.tools_shared.workbench import Bench


@pytest.fixture
def bench(tmp_path) -> Bench:
    return Bench(tmp_path / "medici.db")
