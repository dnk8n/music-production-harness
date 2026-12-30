"""Every view and component state meets WCAG 2.2 AA as axe-core checks it, in
light and dark, at desktop and phone widths (REQ-APP-09), and fits a
phone's width without sideways scrolling (REQ-APP-14)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Browser, Page, ViewportSize

from tests.app import browser
from tests.app.conftest import Served

pytestmark = pytest.mark.browser

VIEWS = (
    "/",
    "/ideas",
    "/health",
    "/projects",
    "/projects/demo-drums",
    "/projects/demo-track",
    "/benchmarks/BM-DEMO-01",
    "/benchmarks/BM-DEMO-01?take=synth-kit",
    "/benchmarks/BM-DEMO-01?take=fresh-take",
    "/benchmarks/BM-DEMO-02?take=renoise",
    "/benchmarks/BM-DEMO-03",
    "/benchmarks/BM-DEMOT-05",
    "/benchmarks/BM-DEMOT-05/finalize?take=renoise",
    "/benchmarks/BM-DEMOX-01",
    "/search?q=demo",
    "/search?q=nothing+like+this",
    "/sounds",
    "/sounds?q=demo+124",
    "/sounds?key=purple&bpm=fast",  # fields that can't be read
    "/made",
    "/components",
    "/benchmarks/BM-DEMO-99",  # a page that says it isn't there
    "/sounds/" + "f" * 64,  # and a sound
)
SOUNDS = ("bass", "beat", "rain", "shaker")  # a sound's page: found, made, fetched, moved
WCAG = ("wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa")
WINDOWS: dict[str, tuple[ViewportSize, browser.Scheme]] = {
    "desktop-light": (browser.DESKTOP, "light"),
    "desktop-dark": (browser.DESKTOP, "dark"),
    "phone-light": (browser.PHONE, "light"),
    "phone-dark": (browser.PHONE, "dark"),
}
AXE = Axe()


@pytest.fixture(params=list(WINDOWS), scope="module")
def window(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def shown(engine: Browser, served: Served, window: str) -> Iterator[Page]:
    viewport, scheme = WINDOWS[window]
    context = engine.new_context(
        base_url=served.url, viewport=viewport, color_scheme=scheme, reduced_motion="reduce"
    )
    page = context.new_page()
    console = browser.Console().watch(page)
    console.allow(r"^404 for .*/benchmarks/BM-DEMO-99$")
    console.allow(r"^404 for .*/sounds/f{64}$")
    console.allow(r"status of 404 \(Not Found\)$")
    yield page
    context.close()
    assert console.unexpected() == []


def everything_open(page: Page) -> None:
    """Open every section, so what is folded is checked too."""
    page.evaluate("document.querySelectorAll('details').forEach(d => { d.open = true; })")


def every_view(served: Served) -> tuple[str, ...]:
    made = served.library.sounds()
    gone = made.stems["vocals"]  # emptied from the cache
    return (*VIEWS, *(f"/sounds/{getattr(made, name)}" for name in SOUNDS), f"/sounds/{gone}")


def violations(page: Page) -> str:
    found = AXE.run(page, options={"runOnly": {"type": "tag", "values": list(WCAG)}})
    return "" if found.violations_count == 0 else found.generate_report()


@pytest.mark.req("REQ-APP-09")
@pytest.mark.req("REQ-APP-11")
def test_every_view_meets_wcag_2_2_aa(shown: Page, served: Served) -> None:
    found = {}
    for view in every_view(served):
        shown.goto(view)
        everything_open(shown)
        if report := violations(shown):
            found[view] = report
    assert not found, "\n\n".join(f"{view}:\n{report}" for view, report in found.items())


@pytest.mark.req("REQ-APP-09")
def test_a_form_that_failed_meets_wcag_2_2_aa(shown: Page) -> None:
    shown.goto("/benchmarks/BM-DEMO-01?take=synth-kit")
    form = shown.get_by_role("form", name="Rate synth-kit")
    form.get_by_label("What you heard").fill("drafted, not saved")  # "Not saved yet."
    shown.evaluate("document.querySelector('[data-audio]').volume = 0")
    shown.get_by_role("button", name="Play synth-kit").click()  # the player bar, playing
    assert violations(shown) == ""


@pytest.mark.req("REQ-APP-14")
def test_every_view_fits_a_phone_without_sideways_scrolling(
    engine: Browser, served: Served
) -> None:
    context = engine.new_context(base_url=served.url, viewport=browser.PHONE)
    page = context.new_page()
    wide = {}
    for view in every_view(served):
        page.goto(view)
        everything_open(page)
        width = page.evaluate("document.documentElement.scrollWidth")
        if width > browser.PHONE["width"]:
            wide[view] = width
    context.close()
    assert wide == {}, f"wider than {browser.PHONE['width']} pixels: {wide}"


@pytest.mark.req("REQ-APP-14")
def test_dark_follows_the_system(engine: Browser, served: Served) -> None:
    colours = {}
    for scheme in ("light", "dark"):
        context = engine.new_context(base_url=served.url, color_scheme=scheme)
        page = context.new_page()
        page.goto("/projects")
        colours[scheme] = page.evaluate("getComputedStyle(document.body).backgroundColor")
        context.close()
    assert colours["light"] != colours["dark"]
