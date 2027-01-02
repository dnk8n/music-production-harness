"""Booth's journeys for what needs Dean now, long work, ideas and health, end to end
(spec/components/companion-app.md, REQ-APP-22): each test follows its journey's steps in
order, in a real browser, against Booth serving the demo library."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import pytest
from playwright.sync_api import Locator, Page, expect

from mph import doctor
from mph.app import demo, ended, health, server
from mph.app.demo_release import Tools
from mph.bench import feedback
from tests.app import live
from tests.app.browser import Console
from tests.app.conftest import Served

pytestmark = [pytest.mark.browser, pytest.mark.e2e]

SOON = 15_000  # ms: long work is asked about once a second
RIMS = "BM-DEMO-03"  # never rendered: both its takes can be
NOT_OPEN = "Renoise isn't open"
RELEASE = {  # a release made before Booth started, as the app keeps it
    "n": 1,
    "key": ["release", "BM-DEMOT-05"],
    "about": {
        "doing": "Finalizing Demo track",
        "done": "Demo track is finalized",
        "failed": "Couldn't finalize Demo track",
        "href": "/benchmarks/BM-DEMOT-05/finalize?take=renoise",
    },
    "steps": [],
    "failed": False,
    "why": "",
    "at": "2026-12-25T09:30:00Z",
}


@dataclass
class Doctor:
    """The demo's doctor, which a test can hold while it checks."""

    check: health.Check
    go: threading.Semaphore | None = None

    def __call__(self) -> tuple[doctor.Report, int, int]:
        if self.go is not None:
            assert self.go.acquire(timeout=20)
        return self.check()


@pytest.fixture
def released(library: demo.Demo) -> None:
    """A release that ended before Booth started, kept in data_dir/booth/ended.jsonl."""
    log = library.lib.data_dir / ended.FILE
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(RELEASE) + "\n")


@pytest.fixture
def held_doctor(library: demo.Demo) -> Doctor:
    return Doctor(demo.check(library))


@pytest.fixture
def served(library: demo.Demo, held_doctor: Doctor) -> Iterator[Served]:
    """Booth on the demo library, with a doctor the test can hold."""
    booth = server.Booth(
        library.lib, library.runner, 0, library.cfg, home=library.home, check=held_doctor
    )
    with live.serving(booth) as url:
        yield Served(url, library)


def tools(served: Served) -> Tools:
    found = served.library.runner.tools
    assert found is not None
    return found


def held(served: Served) -> threading.Semaphore:
    """Long work goes on a step at a time, when the test says so."""
    go = threading.Semaphore(0)
    tools(served).pace = lambda: go.acquire(timeout=20)
    return go


def said(page: Page) -> Locator:
    return page.get_by_role("status")


def nav(page: Page, name: str) -> None:
    page.get_by_role("navigation", name="Main").get_by_role("link", name=name).click()


def every_take_heard(served: Served) -> None:
    """Dean rates every rendered take resolved, in another window."""
    lib = served.library.lib
    with lib.connect() as conn:
        for bench in feedback.listing(lib.renders, conn):
            for take in bench["takes"]:
                if take["report"]:
                    payload = {
                        "id": bench["id"],
                        "scope": "take",
                        "score_hash": take["report"]["score_hash"],
                        "stars": 5,
                        "status": "resolved",
                        "notes": "",
                    }
                    feedback.rate(conn, lib.renders, payload)


def tab_to(page: Page, reached: Callable[[], bool], most: int = 40) -> None:
    """Presses Tab until ``reached``, as somebody at the keyboard would."""
    for _ in range(most):
        page.keyboard.press("Tab")
        if reached():
            return
    pytest.fail(f"Tab didn't get there in {most} presses")


def focused(page: Page, script: str) -> Callable[[], bool]:
    return lambda: bool(
        page.evaluate(f"() => {{ const e = document.activeElement; return {script}; }}")
    )


# --- REQ-UX-01 ------------------------------------------------------------------------------


def to_hear(page: Page) -> None:
    """Steps 1 and 2."""
    # 1. Opening the app shows the Inbox.
    page.goto("/")
    expect(page).to_have_title("Inbox · Booth")
    # 2. The takes waiting for Dean's ear: rendered again since they were rated, then never
    #    rated, each naming its project, benchmark and take and linking to it chosen.
    hear = page.get_by_role("region", name="To hear")
    expect(hear.get_by_role("heading", level=3)).to_have_text(
        [
            "BM-DEMO-01 Four on the floor · supercollider",
            "BM-DEMO-02 Shuffled garage hats · supercollider",
            "BM-DEMO-02 Shuffled garage hats · renoise",
            "BM-DEMO-01 Four on the floor · synth-kit",
        ]
    )
    first = hear.get_by_role("listitem").first
    expect(first).to_contain_text("Demo drums")
    expect(first).to_contain_text("Rendered again since you rated it 2 stars")
    hear.get_by_role("link", name=re.compile(r"Shuffled garage hats · renoise$")).click()
    expect(page).to_have_url(re.compile(r"/benchmarks/BM-DEMO-02\?take=renoise$"))


def in_the_line(page: Page) -> Locator:
    """Step 3: the renders running or waiting, with progress, each waiting one with "Take
    off". Returns the Inbox's long work."""
    page.goto(f"/benchmarks/{RIMS}?take=renoise")
    page.get_by_role("button", name="Render renoise").click()
    expect(said(page)).to_have_text(f"Rendering {RIMS}, renoise.")
    expect(page.locator("#work")).to_contain_text(f"Rendering {RIMS}, renoise")  # the header too
    takes = page.get_by_role("list", name="Takes")
    takes.get_by_role("link", name=re.compile("^supercollider")).click()
    page.get_by_role("button", name="Render supercollider").click()
    waits = f"Rendering {RIMS}, supercollider waits: 1 job goes first."
    expect(said(page)).to_have_text(waits)
    nav(page, "Inbox")
    work = page.get_by_role("region", name="Long work")
    jobs = work.locator(".job")
    expect(jobs.nth(0)).to_contain_text(f"Runs now: Rendering {RIMS}, renoise")
    expect(jobs.nth(0)).to_contain_text("rendering, never rendered")
    expect(jobs.nth(1)).to_contain_text(f"Next: Rendering {RIMS}, supercollider")
    work.get_by_role("button", name=f"Take off “Rendering {RIMS}, supercollider”").click()
    expect(said(page)).to_have_text(f"Took “Rendering {RIMS}, supercollider” off the line.")
    expect(jobs).to_have_count(1)
    return work


def ended_work(page: Page, served: Served, go: threading.Semaphore, work: Locator) -> None:
    """Step 4: the long work that ended, newest first, until it is opened or taken off: a
    release, with "Show in Finder"; a render that failed says why, with "Try again"; a
    render links to its take."""
    tools(served).breaks = NOT_OPEN
    go.release()
    failed = work.locator(".notice").filter(has_text="Couldn't render")
    expect(failed).to_contain_text(
        f"Couldn't render {RIMS}, renoise: {NOT_OPEN}", timeout=SOON
    )  # without a reload
    expect(page.locator("#work")).to_contain_text(f"Couldn't render {RIMS}, renoise")
    release = work.locator(".notice").filter(has_text="Demo track is finalized")
    expect(release.get_by_role("button", name="Show in Finder")).to_be_visible()
    tools(served).breaks = ""
    go.release(100)
    failed.get_by_role("button", name="Try again").click()
    expect(said(page)).to_have_text(f"Trying again: Rendering {RIMS}, renoise.")
    rendered = work.locator(".notice").filter(has_text=f"{RIMS}, renoise is rendered")
    expect(rendered).to_be_visible(timeout=SOON)
    expect(work.locator(".notice").first).to_contain_text("is rendered")  # newest first
    rendered.get_by_role("link", name=f"{RIMS}, renoise is rendered").click()
    expect(page).to_have_url(re.compile(rf"/benchmarks/{RIMS}\?take=renoise$"))
    expect(page.get_by_role("button", name="Play renoise")).to_be_visible()
    nav(page, "Inbox")
    expect(work.get_by_text("is rendered")).to_have_count(0)  # opened, so it is off
    release.get_by_role("button", name="Take off “Demo track is finalized”").click()
    expect(said(page)).to_have_text("Took “Demo track is finalized” off the Inbox.")
    expect(work).to_contain_text("Nothing renders or finalizes now.")


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-APP-20")
@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-QRY-12")
def test_see_what_needs_me(released: None, page: Page, served: Served) -> None:
    go = held(served)
    to_hear(page)
    work = in_the_line(page)
    ended_work(page, served, go, work)
    # 5. It counts the open ideas and the doctor's problems, linking to Ideas and Health, and
    #    lists the takes waiting for an agent under a heading of their own.
    glance = page.get_by_role("region", name="Ideas and health")
    expect(glance.get_by_role("link", name="3 open ideas")).to_have_attribute("href", "/ideas")
    expect(glance.get_by_role("link", name="Health: 2 problems")).to_have_attribute(
        "href", "/health"
    )
    agents = page.get_by_role("region", name="Waiting for an agent")
    expect(agents.get_by_role("heading", level=3)).to_have_text(
        "BM-DEMOT-05 Demo track, the whole track · renoise"
    )
    expect(agents).to_contain_text("The drop needs more lift")
    # 6. With nothing waiting, it says so.
    every_take_heard(served)
    page.reload()
    expect(page.get_by_text("Nothing waits for you")).to_be_visible()


# --- REQ-UX-07 ------------------------------------------------------------------------------


@pytest.mark.req("REQ-UX-07")
@pytest.mark.req("REQ-APP-10")
def test_rate_a_take_by_keyboard_alone(page: Page) -> None:
    # 1. From the Inbox, Tab reaches the first waiting take and Enter opens it.
    page.goto("/")
    tab_to(page, focused(page, "e.closest('.to-hear li') !== null"))
    expect(page.locator(":focus")).to_have_text("BM-DEMO-01 Four on the floor · supercollider")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"/benchmarks/BM-DEMO-01\?take=supercollider$"))
    # 2. Space plays it, the arrow keys move between stars, Tab reaches Resolved, the notes
    #    and Save, and Enter saves.
    page.keyboard.press(" ")
    bar = page.get_by_role("region", name="Player")
    expect(bar.get_by_role("button", name="Pause")).to_be_visible()
    form = page.get_by_role("form", name="Rate supercollider")
    tab_to(page, focused(page, "e.name === 'stars'"), most=80)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    expect(form.get_by_label("4 stars")).to_be_checked()  # from its 2 stars
    page.keyboard.press("Tab")  # to the status, which goes by the stars until one is chosen
    page.keyboard.press("ArrowRight")
    expect(form.get_by_label("Resolved", exact=True)).to_be_focused()
    expect(form.get_by_label("Resolved", exact=True)).to_be_checked()
    page.keyboard.press("Tab")
    expect(form.get_by_label("What you heard")).to_be_focused()
    page.keyboard.type("Better with the claps up.")
    save = form.get_by_role("button", name="Save rating for supercollider")
    tab_to(page, focused(page, "e.type === 'submit'"), most=4)
    expect(save).to_be_focused()
    page.keyboard.press("Enter")
    # 3. Focus stays on the form, which says it saved.
    expect(form.get_by_text("Saved.")).to_be_visible()
    expect(said(page)).to_have_text(
        "Saved your rating for BM-DEMO-01 supercollider: 4 stars, resolved."
    )
    assert form.evaluate("form => form.contains(document.activeElement)")


# --- REQ-UX-08 ------------------------------------------------------------------------------


@pytest.mark.req("REQ-UX-08")
@pytest.mark.req("REQ-APP-20")
@pytest.mark.req("REQ-RET-06")
def test_render_on_demand(page: Page, served: Served) -> None:
    go = held(served)
    # 1. A take never made shows Render; pressing it puts the render in the line.
    page.goto(f"/benchmarks/{RIMS}?take=renoise")
    panel = page.get_by_role("region", name=re.compile("^renoise"))
    panel.get_by_role("button", name="Render renoise").click()
    expect(said(page)).to_have_text(f"Rendering {RIMS}, renoise.")
    # 2. While it waits the take shows its place in the line, with "Take off", then the
    #    render's progress.
    page.get_by_role("list", name="Takes").get_by_role(
        "link", name=re.compile("^supercollider")
    ).click()
    other = page.get_by_role("region", name=re.compile("^supercollider"))
    other.get_by_role("button", name="Render supercollider").click()
    waiting = f"Rendering {RIMS}, supercollider"
    expect(other).to_contain_text(f"Next: {waiting}")
    other.get_by_role("button", name=f"Take off “{waiting}”").click()
    expect(said(page)).to_have_text(f"Took “{waiting}” off the line.")
    expect(other.get_by_role("button", name="Render supercollider")).to_be_visible()
    page.get_by_role("list", name="Takes").get_by_role("link", name=re.compile("^renoise")).click()
    expect(panel).to_contain_text(f"Runs now: Rendering {RIMS}, renoise")
    expect(panel).to_contain_text("rendering, never rendered")
    expect(page.locator("#work")).to_contain_text(f"Rendering {RIMS}, renoise")
    # 3. When it is done the take can play, without a reload; if it failed, the take says why.
    go.release()
    expect(panel.get_by_role("button", name="Play renoise")).to_be_visible(timeout=SOON)
    page.get_by_role("list", name="Takes").get_by_role(
        "link", name=re.compile("^supercollider")
    ).click()
    tools(served).breaks = NOT_OPEN
    other.get_by_role("button", name="Render supercollider").click()
    go.release()
    why = f"Couldn't render {RIMS}, supercollider: {NOT_OPEN}"
    expect(other.get_by_role("alert")).to_have_text(why, timeout=SOON)
    expect(other.get_by_role("button", name="Try again")).to_be_visible()
    tools(served).breaks = ""
    # 4. Playing a pruned take puts its render in the line and plays it when it is ready.
    page.goto("/benchmarks/BM-DEMO-02?take=renoise")
    pruned = page.get_by_role("region", name=re.compile("^renoise"))
    expect(pruned).to_contain_text("audio pruned")
    pruned.get_by_role("button", name="Play renoise").click()
    expect(pruned).to_contain_text("Runs now: Rendering BM-DEMO-02, renoise")
    go.release(100)
    expect(said(page)).to_have_text("Rendered: playing renoise.", timeout=SOON)
    page.wait_for_function(
        "() => { const a = document.querySelector('[data-audio]');"
        " return !a.paused && a.getAttribute('src').includes('/BM-DEMO-02/'); }"
    )


# --- REQ-UX-10 ------------------------------------------------------------------------------


@pytest.mark.req("REQ-UX-10")
@pytest.mark.req("REQ-APP-07")
@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-FBK-08")
def test_add_and_drop_ideas(page: Page, console: Console) -> None:
    console.allow(r"^422 for .*/ideas$")  # the refused id, on purpose
    console.allow(r"status of 422 \(Unprocessable (Content|Entity)\)$")
    # 1. "+ Benchmark idea" on a project's page opens a form: title, notes and an optional
    #    id. What is typed is kept until it is saved or discarded.
    page.goto("/projects/demo-drums")
    page.get_by_text("+ Benchmark idea", exact=True).click()
    form = page.locator("#idea-benchmark")
    form.get_by_label("Title").fill("Rolling toms")
    form.get_by_label("What you want, and why").fill("Low and high toms, rolling into the drop.")
    page.reload()
    expect(form.get_by_label("Title")).to_have_value("Rolling toms")
    expect(form.get_by_text("Not saved yet.")).to_be_visible()
    # 2. Saving with no id fills one in and shows the idea where it would go.
    form.get_by_role("button", name="Save the idea").click()
    expect(said(page)).to_have_text(
        "Added the benchmark idea “Rolling toms”, BM-DEMO-05 in Demo drums."
    )
    added = page.locator(".idea.just")
    expect(added).to_contain_text("Rolling toms")
    expect(added).to_contain_text("BM-DEMO-05")
    expect(form.get_by_label("Title")).to_have_value("")  # nothing left to keep
    # ... and a typed id that is taken or malformed is refused, with the reason next to the
    # field, and nothing typed is lost.
    form.get_by_label("Title").fill("Shaker")
    form.get_by_label("Id (optional)").fill("BM-DEMO-01")
    form.get_by_role("button", name="Save the idea").click()
    ref = form.get_by_label("Id (optional)")
    expect(ref).to_have_attribute("aria-invalid", "true")
    expect(form).to_contain_text("BM-DEMO-01")
    expect(form.get_by_label("Title")).to_have_value("Shaker")
    expect(ref).to_have_value("BM-DEMO-01")
    ref.fill("")
    form.get_by_role("button", name="Save the idea").click()
    expect(said(page)).to_have_text("Added the benchmark idea “Shaker”, BM-DEMO-06 in Demo drums.")
    # 3. Drop takes an open idea and the open ideas under it, and offers Undo, which brings
    #    back just those.
    page.get_by_role("button", name="Drop “Rolling toms”").click()
    expect(said(page)).to_have_text("Dropped “Rolling toms”.")
    undo = page.get_by_role("button", name="Undo: bring back “Rolling toms”")
    expect(undo).to_be_focused()  # where Drop was
    undo.click()
    expect(said(page)).to_have_text("Brought back “Rolling toms”.")
    page.get_by_role("button", name="Drop “Shaker”").click()
    expect(said(page)).to_have_text("Dropped “Shaker”.")  # saved, before the page is left
    # 4. Ideas lists every idea, open, built and dropped, by project; the header's search
    #    finds an idea by its id or title.
    nav(page, "Ideas")
    expect(page).to_have_title("Ideas · Booth")
    expect(page.get_by_role("heading", level=2)).to_have_text(["Demo breaks", "Demo drums"])
    drums = page.get_by_role("region", name="Demo drums")
    expect(drums.locator(".idea")).to_have_count(4)
    expect(drums.locator(".idea").filter(has_text="Shaker")).to_contain_text("dropped")
    page.get_by_role("searchbox").fill("rolling")
    page.keyboard.press("Enter")
    found = page.get_by_role("region", name="Ideas")
    expect(found.get_by_role("link")).to_have_text("Rolling toms (BM-DEMO-05)")
    page.get_by_role("searchbox").fill("BM-DEMO-05")
    page.keyboard.press("Enter")
    expect(page).to_have_title("Ideas · Booth")  # an exact id opens it
    expect(page.locator(".idea").filter(has_text="Rolling toms")).to_be_visible()


# --- REQ-UX-15 ------------------------------------------------------------------------------


@pytest.mark.req("REQ-UX-15")
@pytest.mark.req("REQ-RET-07")
def test_check_health(page: Page, held_doctor: Doctor) -> None:
    # 1. Health shows the doctor's findings, each problem with its fix as a command to copy;
    #    the config files in use and the data folder; and the disk renders use.
    page.goto("/")
    nav(page, "Health")
    expect(page).to_have_title("Health · Booth")
    problems = page.get_by_role("region", name="Problems")
    expect(problems.locator(".finding")).to_have_count(2)
    expect(problems.locator(".finding").first).to_contain_text("component:renoise")
    fix = problems.locator(".command").filter(has_text="mph install renoise")
    expect(fix.get_by_role("button", name="Copy")).to_be_visible()
    expect(page.get_by_role("region", name="Config and data")).to_contain_text("Data folder:")
    expect(page.get_by_role("region", name="Disk")).to_contain_text("Renders use")
    # 2. The doctor checks beside the page: it opens at once with the last check and when it
    #    was made, says while it checks, and "Check again" checks anew.
    expect(page.locator("#checked")).to_contain_text("Checked")
    held_doctor.go = threading.Semaphore(0)
    page.get_by_role("button", name="Check again").click()
    expect(said(page)).to_have_text("Checking again…")
    expect(page.locator("#checked")).to_contain_text("Checking: each tool is started")
    held_doctor.go.release()
    expect(page.locator("#checked")).not_to_contain_text("Checking:", timeout=SOON)
    expect(problems.locator(".finding")).to_have_count(2)
    # 3. It changes nothing: fixes run in the terminal, and its one form checks again.
    expect(page.locator("#main form")).to_have_count(1)
    expect(page.locator("#main form")).to_have_attribute("action", "/health")
