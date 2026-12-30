"""What the tests of the parts share."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from mph.catalogue import db


@pytest.fixture
def rated(tmp_path: Path) -> Iterator[tuple[Path, sqlite3.Connection]]:
    conn = db.connect(tmp_path / "catalogue.sqlite")
    yield tmp_path / "renders", conn
    conn.close()
