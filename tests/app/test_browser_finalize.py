"""The release form in a real browser (spec/components/companion-app.md, REQ-UX-18): what is
typed is kept, the page's own questions disturb nothing, and what is wrong is found and put
right. The whole way through it is a journey (``test_journeys``)."""

from __future__ import annotations

import re
import threading

import pytest
from playwright.sync_api import Browser, FilePayload, Locator, Page, Route, expect

from mph import jpeg
from mph.app.demo_release import picture
from mph.bench import releases
from tests.app import browser
from tests.app.browser import Console
from tests.app.conftest import Served

pytestmark = [pytest.mark.browser, pytest.mark.req("REQ-UX-18")]

TRACK = "BM-DEMOT-05"
ADDRESS = f"/benchmarks/{TRACK}/finalize?take=renoise"
SOON = 15_000  # ms: long work answers once a second


@pytest.fixture
def form(page: Page) -> Page:
    page.goto(ADDRESS)
    expect(page.get_by_role("heading", level=1)).to_have_text(
        "Finalize Demo track, the whole track"
    )
    return page


def typed(served: Served) -> releases.Release:
    return releases.load(served.library.cfg.data_dir, TRACK)


def field(page: Page, name: str) -> Locator:
    return page.get_by_label(name, exact=True)


def press(page: Page, name: str) -> None:
    page.get_by_role("button", name=name, exact=True).click()


def said(page: Page) -> Locator:
    return page.get_by_role("status")


@pytest.mark.req("REQ-APP-17")
def test_the_form_is_saved_without_the_pages_script_too(engine: Browser, served: Served) -> None:
    # The browser sends the form itself then, and says "Origin: null" in any browser.
    context = engine.new_context(base_url=served.url, java_script_enabled=False)
    form = context.new_page()
    form.goto(ADDRESS)
    field(form, "Title").fill("By the browser")
    form.get_by_role("button", name="Save for later").last.click()
    expect(form.get_by_role("heading", level=1)).to_have_text(re.compile("^Finalize"))
    expect(field(form, "Title")).to_have_value("By the browser")
    assert typed(served).said["title"] == "By the browser"
    context.close()


@pytest.mark.req("REQ-APP-12")
def test_what_is_filled_in_is_kept_until_it_is_saved_or_discarded(
    form: Page, served: Served
) -> None:
    unsaved, discard = form.get_by_text("Not saved yet."), "Discard changes"
    expect(unsaved).to_be_hidden()
    expect(form.get_by_role("button", name=discard)).to_be_hidden()
    field(form, "Title").fill("Typed")
    field(form, "Key").select_option("A minor")
    form.get_by_label("No cover").check()
    form.get_by_label("With its stems").check()
    field(form, "Description").fill("All my own words")
    form.reload()
    expect(field(form, "Title")).to_have_value("Typed")
    expect(field(form, "Key")).to_have_value("A minor")
    expect(form.get_by_label("No cover")).to_be_checked()
    expect(form.get_by_label("With its stems")).to_be_checked()
    expect(field(form, "Description")).to_have_value("All my own words")
    expect(unsaved).to_be_visible()
    press(form, discard)
    expect(field(form, "Title")).to_have_value("Demo track, the whole track")
    expect(form.get_by_label("No cover")).not_to_be_checked()
    expect(form.get_by_label("With its stems")).not_to_be_checked()
    expect(unsaved).to_be_hidden()
    assert typed(served) == releases.Release()  # all of it was in the browser alone
    field(form, "Title").fill("Typed")
    press(form, "Save for later")
    expect(said(form)).to_have_text("Saved.")
    expect(unsaved).to_be_hidden()
    assert typed(served).said["title"] == "Typed"
    form.reload()
    expect(field(form, "Title")).to_have_value("Typed")
    expect(unsaved).to_be_hidden()


@pytest.mark.req("REQ-APP-12")
def test_what_is_typed_while_a_save_is_on_its_way_stays(form: Page, served: Served) -> None:
    waiting: list[Route] = []
    form.route(
        re.compile("/finalize"),
        lambda route: (
            waiting.append(route) if route.request.method == "POST" else route.continue_()
        ),
    )
    field(form, "Title").fill("Sent")
    with form.expect_request(lambda request: request.method == "POST"):
        press(form, "Save for later")
    field(form, "Mix").fill("Typed after it")
    waiting[0].continue_()
    expect(said(form)).to_have_text("Saved.")
    expect(field(form, "Title")).to_have_value("Sent")
    expect(field(form, "Mix")).to_have_value("Typed after it")
    expect(form.get_by_text("Not saved yet.")).to_be_visible()
    assert typed(served).said["title"] == "Sent" and "mix" not in typed(served).said


def test_enter_in_a_field_saves_and_does_no_more(form: Page, served: Served) -> None:
    field(form, "Artist").fill("Somebody")
    field(form, "Artist").press("Enter")
    expect(said(form)).to_have_text("Saved.")
    assert typed(served).said["artist"] == "Somebody"
    assert served.library.runner.calls and not list(served.library.home.rglob("*.zip"))


@pytest.mark.req("REQ-APP-10")
@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-CAT-13")
def test_what_held_a_button_that_is_gone_has_the_focus(form: Page) -> None:
    """By keyboard alone, a sound is marked as the user's to share, and Tab goes on from
    there."""
    form.get_by_text("Mine to share").focus()
    form.keyboard.press("Enter")
    form.keyboard.press("Tab")
    expect(form.get_by_role("button", name="I agree")).to_be_focused()
    form.keyboard.press("Enter")
    back = form.get_by_role("button", name="Take it back: demo hat open")
    expect(back).to_be_visible()
    expect(form.get_by_role("listitem").filter(has=back)).to_be_focused()
    form.keyboard.press("Tab")
    expect(back).to_be_focused()
    form.keyboard.press("Enter")
    expect(form.get_by_text("Mine to share")).to_be_visible()
    form.keyboard.press("Tab")
    expect(form.locator("summary").filter(has_text="Mine to share")).to_be_focused()


@pytest.mark.req("REQ-APP-13")
def test_what_is_wrong_gets_the_focus_and_what_was_typed_stays(
    form: Page, console: Console
) -> None:
    console.allow(r"422")
    field(form, "Tempo (BPM)").fill("fast")
    field(form, "Artist").fill("Somebody")
    press(form, "Finalize")
    tempo = field(form, "Tempo (BPM)")
    expect(tempo).to_be_focused()
    expect(tempo).to_have_attribute("aria-invalid", "true")
    expect(tempo).to_have_accessible_description(re.compile("is a number from 20 to 400"))
    expect(form.get_by_role("alert")).to_contain_text("Before it can be saved:")
    expect(field(form, "Artist")).to_have_value("Somebody")
    tempo.fill("124")
    press(form, "Save for later")
    expect(said(form)).to_have_text("Saved.")
    expect(tempo).not_to_have_attribute("aria-invalid", "true")
    expect(form.get_by_role("alert")).to_have_count(0)


@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-APP-13")
def test_a_refused_form_can_be_discarded(form: Page, console: Console) -> None:
    console.allow(r"422")
    form.get_by_text("More", exact=True).click()
    field(form, "Track number").fill("none")
    form.get_by_text("More", exact=True).click()  # folded away again
    expect(field(form, "Track number")).to_be_hidden()
    press(form, "Save for later")
    expect(field(form, "Track number")).to_be_focused()  # it opens to be put right
    expect(form.get_by_text("Not saved yet.")).to_be_visible()
    press(form, "Discard changes")
    expect(form.get_by_role("alert")).to_have_count(0)
    expect(field(form, "Track number")).to_have_value("")


@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-APP-26")
def test_covers_appear_while_the_user_types_and_picks(
    form: Page, held: threading.Semaphore
) -> None:
    form.get_by_label("Draw one from the track").check()
    press(form, "Draw six covers")
    expect(form.get_by_text("Drawing covers…")).to_be_visible()
    title = field(form, "Title")
    title.fill("Half a tit")
    held.release(3)  # its first word, then two covers
    expect(form.get_by_role("radio", name="Cover 1")).to_be_visible(timeout=SOON)
    form.get_by_label("Cover 0").check()
    title.focus()
    held.release(2)
    expect(form.get_by_role("radio", name="Cover 3")).to_be_visible(timeout=SOON)
    expect(title).to_be_focused()
    form.keyboard.type("le")
    expect(title).to_have_value("Half a title")
    expect(form.get_by_label("Cover 0")).to_be_checked()
    held.release(10)
    expect(said(form)).to_have_text("The covers are drawn.", timeout=SOON)
    expect(form.get_by_role("radio")).to_have_count(3 + 6 + 2)  # its kinds, and its versions
    expect(title).to_have_value("Half a title")
    expect(title).to_be_focused()
    expect(form.get_by_label("Cover 0")).to_be_checked()
    expect(form.get_by_role("button", name="Draw six more")).to_be_visible()


@pytest.mark.req("REQ-APP-13")
@pytest.mark.req("REQ-APP-26")
def test_booth_that_doesnt_answer_is_said_once(
    form: Page, held: threading.Semaphore, console: Console
) -> None:
    console.allow(r"finalize/progress/covers|net::ERR_FAILED")
    console.allow(r"Failed to fetch|NetworkError when attempting|Load failed")  # each browser's
    form.get_by_label("Draw one from the track").check()
    form.evaluate(
        """() => { window.told = []; const status = document.getElementById('status');
                   new MutationObserver(() => status.textContent && told.push(status.textContent))
                     .observe(status, {childList: true}); }"""
    )
    gone: list[Route] = []

    def refuse(route: Route) -> None:
        gone.append(route)
        route.abort()

    form.route(re.compile("/progress/"), refuse)
    press(form, "Draw six covers")
    for _ in range(300):
        if len(gone) > 2:
            break
        form.wait_for_timeout(20)
    form.unroute(re.compile("/progress/"))
    held.release(10)  # it answers again, and the page goes on where it was
    expect(said(form)).to_have_text("The covers are drawn.", timeout=SOON)
    assert form.evaluate("told") == [
        "Drawing six covers.",
        "Booth isn't answering. Is `mph app` still running in the terminal?",
        "The covers are drawn.",
    ]


@pytest.mark.req("REQ-REL-06")
def test_a_picture_is_sent_once_it_is_chosen_unless_it_is_too_large(
    form: Page, served: Served
) -> None:
    form.get_by_label("Use my own picture").check()
    field(form, "Title").fill("Saved with it")
    box = field(form, "Your picture")
    mine = FilePayload(name="mine.jpg", mimeType="image/jpeg", buffer=picture(jpeg.SIDE, "mine"))
    sent: list[str] = []
    form.on("request", lambda r: sent.append(r.method) if r.method == "POST" else None)
    box.evaluate("(box) => { box.dataset.most = '10'; }")  # as if it took no more than that
    box.set_input_files(mine)
    expect(said(form)).to_have_text(re.compile(r"^That picture is too big: Booth takes up to 25"))
    assert sent == [] and box.input_value() == ""
    box.evaluate("(box) => { box.dataset.most = '99999999'; }")
    box.set_input_files(mine)
    shown = form.get_by_role("img", name="Your picture")
    expect(shown).to_be_visible()
    assert shown.evaluate("(img) => img.decode().then(() => img.naturalWidth)") == jpeg.SIDE
    assert typed(served).said["title"] == "Saved with it"


def test_what_is_chosen_shows_only_what_belongs_to_it(form: Page) -> None:
    expect(form.get_by_role("button", name="Draw six covers")).to_be_hidden()
    form.get_by_label("Use my own picture").check()
    expect(field(form, "Your picture")).to_be_visible()
    form.get_by_label("No cover").check()
    expect(field(form, "Your picture")).to_be_hidden()
    expect(field(form, "Your finished file")).to_be_hidden()
    form.get_by_label("One I finished myself").check()
    expect(field(form, "Your finished file")).to_be_visible()
    expect(form.get_by_label("With its stems")).to_be_hidden()


@pytest.mark.req("REQ-APP-13")
def test_the_page_says_where_the_folder_is_chosen(form: Page, held: threading.Semaphore) -> None:
    # The window is another program's, so the page can't be used until it is closed.
    form.get_by_role("button", name="Choose: Save it in").click()
    expect(said(form)).to_have_text("Choose it in the window that macOS opens.")
    held.release()
    expect(said(form)).to_have_text(re.compile(r"^Chose "))


def test_finalize_is_off_while_it_runs_and_says_why(form: Page, held: threading.Semaphore) -> None:
    form.get_by_label("No cover").check()
    press(form, "Finalize")
    expect(form.get_by_text("Making the release…")).to_be_in_viewport()  # where it is told
    off = form.get_by_role("button", name="Finalize", exact=True)
    expect(off).to_be_disabled()  # aria-disabled: it can still be found, and says why
    off.click(force=True)
    expect(said(form)).to_have_text("It is being finalized now.")
    held.release(10)
    expect(said(form)).to_have_text(re.compile(r"^Finalized: .*\.zip$"), timeout=SOON)
    expect(off).to_be_enabled()


@pytest.mark.req("REQ-APP-11")
def test_a_text_is_copied_whole(page: Page, served: Served) -> None:
    browser.may_copy(page, served.url)
    page.goto("/components")
    button = page.get_by_role("button", name="Copy: Description").first
    button.click()
    expect(said(page)).to_have_text("Copied: Description")
    whole = page.locator(f"#{button.get_attribute('data-copy-from')}").input_value()
    assert "\n" in whole and browser.copied(page) == whole
