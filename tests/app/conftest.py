"""Fixtures for Booth's tests (spec/components/companion-app.md, REQ-APP-23):
the demo library (REQ-APP-25), made once and copied for each test, and a
client that asks Booth what a browser would."""

from __future__ import annotations

import dataclasses
import os
import shutil
import threading
from collections.abc import Iterator
from datetime import UTC
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, sync_playwright
from starlette.testclient import TestClient

from mph.app import demo, server
from mph.bench import feedback, projects
from tests.app import browser, live

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
FROM_A_PAGE = {"Sec-Fetch-Site": "same-origin", "Origin": ORIGIN}  # what a browser sends


@pytest.fixture(scope="session")
def demo_made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("demo")
    demo.make(root)
    return root


@pytest.fixture(scope="session")
def big_made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo library with 51 more benchmarks: one more than a page holds."""
    root = tmp_path_factory.mktemp("big")
    demo.make(root, benchmarks=51)
    return root


@pytest.fixture
def big(big_made: Path) -> demo.Demo:
    made = demo.opened(big_made)  # only read, so not copied
    projects.use(made.settings)
    return made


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
def held(library: demo.Demo) -> Iterator[threading.Semaphore]:
    """Long work goes on a step at a time, when a test says so (REQ-APP-26)."""
    go = threading.Semaphore(0)
    assert library.runner.tools is not None
    library.runner.tools.pace = lambda: go.acquire(timeout=20)
    yield go
    go.release(1000)


@pytest.fixture
def booth(library: demo.Demo) -> server.Booth:
    return live.booth(library, PORT)


@pytest.fixture
def client(booth: server.Booth) -> Iterator[TestClient]:
    with TestClient(server.create(booth), base_url=ORIGIN, follow_redirects=False) as found:
        yield found


# --- in a real browser (REQ-APP-23, REQ-APP-24) -------------------------------------------


@dataclasses.dataclass(frozen=True, slots=True)
class Served:
    """Booth serving a copy of the demo library, and that library."""

    url: str
    library: demo.Demo

    def render_file(self, benchmark_id: str, take: str, name: str) -> Path:
        """A file of a take's newest render, to take away or put back."""
        report = feedback.latest(self.library.lib.renders, benchmark_id, take)
        assert report is not None
        return self.library.lib.renders / benchmark_id / str(report["score_hash"]) / name


@pytest.fixture(scope="session")
def engine() -> Iterator[Browser]:
    """The browser to test in."""
    with sync_playwright() as playwright:
        found = browser.launched(playwright)
        if found is None:
            why = f"no {browser.NAMED} for Booth's browser tests: {browser.HOW[browser.NAMED]}"
            if os.environ.get("MPH_BROWSER_REQUIRED"):  # in CI: a skip would pass unseen
                pytest.fail(why)
            pytest.skip(why)
        yield found
        found.close()


@pytest.fixture
def served(library: demo.Demo) -> Iterator[Served]:
    with live.serving(live.booth(library, 0)) as url:
        yield Served(url, library)


@pytest.fixture
def console() -> browser.Console:
    return browser.Console()


@pytest.fixture
def page(engine: Browser, served: Served, console: browser.Console) -> Iterator[Page]:
    """A desktop window on Booth, light, with reduced motion; the test fails if
    the page logs anything it shouldn't (REQ-APP-24)."""
    context = engine.new_context(
        base_url=served.url,
        viewport=browser.DESKTOP,
        color_scheme="light",
        reduced_motion="reduce",
    )
    context.set_default_timeout(10_000)
    opened = context.new_page()
    console.watch(opened)
    yield opened
    context.close()
    assert console.unexpected() == [], "the page logged problems"
