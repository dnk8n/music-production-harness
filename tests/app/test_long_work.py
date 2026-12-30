"""Long work through Booth's routes (spec/components/companion-app.md): a take's render asked
for from its page (REQ-UX-08) waits in the one line (REQ-APP-20), the header says how it goes
on every view, and what ended waits on the Inbox until Dean opens it (REQ-APP-26, REQ-UX-01)."""

from __future__ import annotations

import html
import re
import threading
import time

import httpx2 as httpx
import pytest
from starlette.testclient import TestClient

from mph.app import demo, server, views
from mph.app.demo_release import Tools
from mph.bench import feedback
from tests.app.conftest import FROM_A_PAGE
from tests.app.test_finalize import words

HTMX = {**FROM_A_PAGE, "HX-Request": "true"}
RIMS = "BM-DEMO-03"  # never rendered: both its takes can be
RIM_PAGE = f"/benchmarks/{RIMS}"
WHOLE_PAGE = ("HX-Retarget", "#main")
NOT_OPEN = "Renoise isn't open"


def tools(library: demo.Demo) -> Tools:
    assert library.runner.tools is not None
    return library.runner.tools


def render(
    client: TestClient, take: str, benchmark_id: str = RIMS, **headers: str
) -> httpx.Response:
    sent = HTMX if not headers else {**FROM_A_PAGE, **headers}
    return client.post(f"/benchmarks/{benchmark_id}/renders", data={"take": take}, headers=sent)


def settled(booth: server.Booth) -> None:
    """Waits until the line is empty."""
    deadline = time.monotonic() + 20
    while booth.work.jobs.line():
        assert time.monotonic() < deadline, booth.work.jobs.line()
        time.sleep(0.01)


def status(page: str) -> str:
    found = re.search(r'id="status"[^>]*>([^<]*)<', page)
    assert found is not None
    return html.unescape(found.group(1)).strip()


def line(page: str) -> str:
    """What the header's line says."""
    found = re.search(r'<div id="work".*?</div>', page, re.S)
    assert found is not None
    return words(found.group(0)).strip()


@pytest.mark.req("REQ-UX-08")
@pytest.mark.req("REQ-APP-20")
@pytest.mark.req("REQ-APP-26")
def test_a_render_waits_in_the_line_and_its_page_follows_it(
    client: TestClient, booth: server.Booth, library: demo.Demo, held: threading.Semaphore
) -> None:
    first = render(client, "renoise")
    assert first.status_code == 200 and status(first.text) == f"Rendering {RIMS}, renoise."
    assert f'hx-get="{RIM_PAGE}/renders?take=renoise"' in first.text
    second = render(client, "supercollider")
    assert status(second.text) == f"Rendering {RIMS}, supercollider waits: 1 job goes first."
    again = render(client, "renoise")
    assert status(again.text) == f"Rendering {RIMS}, renoise is in the line already."
    deadline = time.monotonic() + 10  # it starts, and says so
    while "never rendered" not in (part := client.get(f"{RIM_PAGE}/renders?take=renoise")).text:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert "HX-Retarget" not in part.headers and part.headers["Cache-Control"] == "no-store"
    assert f"Runs now: Rendering {RIMS}, renoise rendering, never rendered" in words(part.text)
    assert "Take off" not in part.text
    waiting = client.get(f"{RIM_PAGE}/renders?take=supercollider").text
    assert f"Next: Rendering {RIMS}, supercollider" in words(waiting) and "Take off" in waiting
    header = client.get("/work").text
    assert line(header) == f"Rendering {RIMS}, renoise · 1 more waits"
    assert 'hx-trigger="every 1s"' in header
    sound = library.sounds().rain
    for view in (
        *("/", "/projects", "/projects/demo-drums", "/benchmarks/BM-DEMO-01", RIM_PAGE),
        *("/benchmarks/BM-DEMOT-05/finalize?take=renoise", "/ideas", "/health", "/search?q=hat"),
        *("/sounds", f"/sounds/{sound}", "/made", "/components"),
    ):
        assert line(client.get(view).text) == line(header), view  # it is on every one
    held.release(1000)
    settled(booth)
    done = client.get(f"{RIM_PAGE}/renders?take=renoise")
    assert (done.headers.get(WHOLE_PAGE[0]), done.headers["HX-Reswap"]) == ("#main", "outerMorph")
    assert status(done.text) == f"{RIMS}, renoise is rendered"
    assert f'data-src="/audio/renders/{RIMS}/' in done.text  # it plays
    assert "Render renoise" not in done.text
    assert (
        line(client.get("/projects").text)
        == f"✓ {RIMS}, supercollider is rendered · 1 more in the Inbox"
    )


@pytest.mark.req("REQ-UX-08")
def test_a_take_that_plays_already_has_nothing_to_render(client: TestClient) -> None:
    answer = render(client, "renoise", "BM-DEMO-01")
    assert answer.status_code == 200
    assert status(answer.text) == "There is nothing to render for BM-DEMO-01, renoise now."
    plain = render(client, "renoise", "BM-DEMO-01", Accept="text/html")
    assert (
        plain.status_code == 303
        and plain.headers["location"] == "/benchmarks/BM-DEMO-01?take=renoise"
    )


@pytest.mark.req("REQ-UX-08")
@pytest.mark.req("REQ-APP-07")
def test_without_the_pages_script_a_render_goes_back_to_the_take(
    client: TestClient, booth: server.Booth, held: threading.Semaphore
) -> None:
    answer = render(client, "renoise", Accept="text/html")
    assert answer.status_code == 303 and answer.headers["location"] == f"{RIM_PAGE}?take=renoise"
    page = client.get(answer.headers["location"]).text
    assert f"Runs now: Rendering {RIMS}, renoise" in words(page)
    held.release(1000)
    settled(booth)


@pytest.mark.req("REQ-UX-08")
@pytest.mark.req("REQ-APP-20")
def test_a_render_that_waits_can_be_taken_off_and_one_that_runs_goes_on(
    client: TestClient, booth: server.Booth, held: threading.Semaphore
) -> None:
    render(client, "renoise")
    render(client, "supercollider")
    back = f"{RIM_PAGE}?take=supercollider"

    def take_off(take: str) -> httpx.Response:
        sent = {"kind": "render", "subject": f"{RIMS}?take={take}", "back": back}
        return client.post("/work/off", data=sent, headers=HTMX)

    answer = take_off("supercollider")
    assert answer.status_code == 200
    assert status(answer.text) == f"Took “Rendering {RIMS}, supercollider” off the line."
    assert "Render supercollider" in answer.text  # its own view, as it is now
    assert status(take_off("supercollider").text) == "It isn't in the line any more."
    held.release()
    while not booth.work.jobs.line()[0].doing:
        time.sleep(0.01)
    assert (
        status(take_off("renoise").text)
        == f"“Rendering {RIMS}, renoise” has started, so it goes on."
    )
    plain = client.post(
        "/work/off", data={"kind": "render", "subject": "x", "back": "/"}, headers=FROM_A_PAGE
    )
    assert plain.status_code == 303 and plain.headers["location"] == "/"
    held.release(1000)
    settled(booth)


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-APP-26")
def test_work_that_failed_waits_on_the_inbox_to_be_tried_again_or_taken_off(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    tools(library).breaks = NOT_OPEN
    render(client, "renoise")
    settled(booth)
    inbox = client.get("/").text
    said = f"Couldn't render {RIMS}, renoise: {NOT_OPEN}"
    assert said in words(inbox) and 'action="/work/ended/1/again"' in inbox
    assert line(inbox) == f"✗ {said}"  # and the header says it, until it is opened
    page = client.get(f"{RIM_PAGE}?take=renoise").text
    alert = re.search(r'role="alert">([^<]*)<', page)
    assert alert is not None and html.unescape(alert[1]) == said and "Try again" in page
    tools(library).breaks = ""
    tried = client.post("/work/ended/1/again", data={"back": "/"}, headers=HTMX)
    assert status(tried.text) == f"Trying again: Rendering {RIMS}, renoise."
    settled(booth)
    assert feedback.latest(library.lib.renders, RIMS, "renoise") is not None
    stale = client.post("/work/ended/1/again", data={"back": "/"}, headers=HTMX)
    assert status(stale.text) == "It was asked for again already."
    rendered = f"{RIMS}, renoise is rendered"
    assert rendered in words(client.get("/").text)
    seen = client.post("/work/ended/2/seen", data={"back": "/"}, headers=HTMX)
    assert status(seen.text) == f"Took “{rendered}” off the Inbox."
    assert 'action="/work/ended/2/seen"' not in seen.text and line(seen.text) == ""
    opened = client.post("/work/ended/2/seen", data={}, headers=FROM_A_PAGE)  # by the page's script
    assert opened.status_code == 204


@pytest.mark.req("REQ-APP-26")
@pytest.mark.parametrize("what", ["show", "again", "nothing"])
def test_a_notice_answers_only_the_buttons_it_has(
    client: TestClient, booth: server.Booth, what: str
) -> None:
    render(client, "renoise")
    settled(booth)
    assert client.post(f"/work/ended/1/{what}", data={}, headers=HTMX).status_code == 404
    assert client.post("/work/ended/7/seen", data={}, headers=HTMX).status_code == 404


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-APP-26")
def test_the_inbox_asks_for_its_part_while_work_goes_on_then_all_of_it(
    client: TestClient, booth: server.Booth, held: threading.Semaphore
) -> None:
    render(client, "renoise")
    inbox = client.get("/").text
    assert 'hx-get="/inbox/progress"' in inbox and f"Rendering {RIMS}, renoise" in inbox
    part = client.get("/inbox/progress")
    assert "HX-Retarget" not in part.headers and "<html" not in part.text
    held.release(1000)
    settled(booth)
    whole = client.get("/inbox/progress")
    assert whole.headers.get(WHOLE_PAGE[0]) == "#main" and 'id="main"' in whole.text
    assert 'hx-get="/inbox/progress"' not in whole.text


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-APP-15")
def test_the_inbox_stays_on_the_page_that_is_open(
    client: TestClient,
    booth: server.Booth,
    held: threading.Semaphore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(views, "PAGE_SIZE", 3)  # the demo has 4 takes to hear
    render(client, "renoise")
    render(client, "supercollider")
    here = "/?page=2"
    inbox = client.get(here).text
    assert "4 to 4 of 4" in inbox and 'hx-get="/inbox/progress?page=2"' in inbox
    assert 'hx-get="/inbox/progress?page=2"' in client.get("/inbox/progress?page=2").text
    assert f'name="back" value="{here}"' in inbox  # Take off shows this page again
    waits = {"kind": "render", "subject": f"{RIMS}?take=supercollider", "back": here}
    assert "4 to 4 of 4" in client.post("/work/off", data=waits, headers=HTMX).text
    held.release(1000)
    settled(booth)
    whole = client.get("/inbox/progress?page=2").text  # with one more take to hear
    assert "4 to 5 of 5" in whole and f'name="back" value="{here}"' in whole
    seen = client.post("/work/ended/1/seen", data={"back": here}, headers=HTMX).text
    assert "4 to 5 of 5" in seen
