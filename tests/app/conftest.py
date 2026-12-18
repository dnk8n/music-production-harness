"""Fixtures for Booth's tests (spec/components/companion-app.md, REQ-APP-23):
the demo library (REQ-APP-25), made once and copied for each test, and a
client that asks Booth what a browser would."""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Iterator
from datetime import UTC
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from mph.app import demo, server
from mph.bench import projects

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
FROM_A_PAGE = {"Sec-Fetch-Site": "same-origin", "Origin": ORIGIN}  # what a browser sends


@pytest.fixture(scope="session")
def demo_made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("demo")
    demo.make(root)
    return root


@pytest.fixture
def library(demo_made: Path, tmp_path: Path) -> demo.Demo:
    """A fresh copy of the demo library, its projects the only ones on, its
    times shown in UTC."""
    root = tmp_path / "demo"
    shutil.copytree(demo_made, root)
    made = demo.opened(root)
    projects.use(made.settings)
    return dataclasses.replace(made, lib=dataclasses.replace(made.lib, tz=UTC))


@pytest.fixture
def booth(library: demo.Demo) -> server.Booth:
    return server.Booth(library.lib, library.runner, PORT)


@pytest.fixture
def client(booth: server.Booth) -> Iterator[TestClient]:
    with TestClient(server.create(booth), base_url=ORIGIN, follow_redirects=False) as found:
        yield found
