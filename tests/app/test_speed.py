"""Booth is quick with a big library (spec/components/companion-app.md,
REQ-APP-15): with five times the library Dean had on 2026-11-21 (20,000
sounds) and 100 benchmarks of 4 takes each, every view is ready within one
second. Marked ``macos``: ``scripts/mac-check`` times it on Dean's Mac,
where the second means something."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from mph.app import demo, server
from mph.bench import projects
from tests.app import live
from tests.app.conftest import ORIGIN, PORT

pytestmark = [pytest.mark.macos, pytest.mark.req("REQ-APP-15")]

VIEWS = (
    "/",
    "/ideas",
    "/health",
    "/projects",
    "/projects/demo-many-benchmarks",
    "/projects/demo-many-benchmarks?page=2",
    "/benchmarks/BM-DEMO-01",
    "/benchmarks/BM-DEMOA-01",
    "/benchmarks/BM-DEMOB-50?take=synth-kit",
    "/benchmarks/BM-DEMOT-05/finalize",
    "/search?q=pattern",
    "/search?q=pattern&page=2",
    "/search?q=kick",
    "/sounds",
    "/sounds?q=kick",
    "/sounds?role=kick&bpm=124",
    "/sounds?page=200",
    "/made",
)


@pytest.fixture(scope="module")
def huge(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("huge")
    demo.make(root, benchmarks=100, sounds=20_000)
    return root


def test_every_view_is_ready_within_a_second(huge: Path) -> None:
    library = demo.opened(huge)
    projects.use(library.settings)
    with TestClient(server.create(live.booth(library, PORT)), base_url=ORIGIN) as client:
        client.get("/projects")  # templates are compiled once, at the first page
        took = {}
        made = library.sounds()
        for view in (*VIEWS, f"/sounds/{made.bass}", f"/sounds/{made.beat}"):
            start = time.perf_counter()
            answer = client.get(view)
            took[view] = time.perf_counter() - start
            assert answer.status_code == 200, view
    slow = {view: round(seconds, 2) for view, seconds in took.items() if seconds > 1.0}
    assert slow == {}, f"slower than a second: {slow}"
