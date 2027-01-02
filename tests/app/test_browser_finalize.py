"""The release form in a real browser (spec/components/companion-app.md, REQ-UX-18): what is
typed is kept, the page's own questions disturb nothing, and what is wrong is found and put
right. The whole way through it is a journey (``test_journeys``)."""

from __future__ import annotations

import re
import threading

import pytest
from playwright.sync_api import Browser, FilePayload, Locator, Page, Route, expect

from mph import jpeg, m3u
from mph.app.demo_release import picture
from mph.bench import releases
from mph.catalogue import shares
from tests.app import browser
from tests.app.browser import Console
from tests.app.conftest import Served

pytestmark = [pytest.mark.browser, pytest.mark.req("REQ-UX-18")]

TRACK = "BM-DEMOT-05"
ADDRESS = f"/benchmarks/{TRACK}/finalize?take=renoise"
SOON = 15_000  # ms: long work answers once a second
HATS, KICK = "the stem of Hats (chh)", "the stem of Kick"  # one plays a synth, one a recording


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


def pick(page: Page, thing: str, where: str = "In the bundle") -> Locator:
    """The choice of a thing in the table of what goes into the bundle."""
    return page.get_by_role("radio", name=f"{where}: {thing}", exact=True)


def heading(page: Page, group: str) -> Locator:
    """A heading of that table, which says how many of its things are in."""
    return page.locator(".contents summary").filter(has_text=re.compile(f"^{group}"))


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


@pytest.mark.req("REQ-APP-26")
def test_opening_the_covers_from_the_header_takes_them_off_it_on_their_own_page(
    form: Page,
) -> None:
    form.get_by_label("Draw one from the track").check()
    press(form, "Draw six covers")
    header = form.locator("#work")
    ready = header.get_by_role("link", name=re.compile("^The covers for .* are drawn$"))
    expect(ready).to_be_visible(timeout=SOON)
    ready.click()
    expect(form).to_have_url(re.compile(r"#finalize-cover$"))
    expect(header).to_have_text("")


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
    pick(form, HATS).check()
    pick(form, "master.wav", "Excluded").check()
    field(form, "Description").fill("All my own words")
    form.reload()
    expect(field(form, "Title")).to_have_value("Typed")
    expect(field(form, "Key")).to_have_value("A minor")
    expect(form.get_by_label("No cover")).to_be_checked()
    expect(pick(form, HATS)).to_be_checked()
    expect(pick(form, "master.wav", "Excluded")).to_be_checked()
    expect(heading(form, "What made it")).to_contain_text("3 of 5 in the bundle")
    expect(field(form, "Description")).to_have_value("All my own words")
    expect(unsaved).to_be_visible()
    press(form, discard)
    expect(field(form, "Title")).to_have_value("Demo track, the whole track")
    expect(form.get_by_label("No cover")).not_to_be_checked()
    expect(pick(form, HATS, "Excluded")).to_be_checked()
    expect(pick(form, "master.wav")).to_be_checked()
    expect(heading(form, "What made it")).to_contain_text("4 of 5 in the bundle")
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
def test_what_held_a_button_that_is_gone_has_the_focus(form: Page) -> None:
    """By keyboard alone, a changed text goes back to mph's, and Tab goes on from there."""
    text = field(form, "Description")
    before = text.input_value()
    text.fill("All my own words")
    press(form, "Save for later")
    back = form.get_by_role("button", name="Go back to mph")
    back.focus()
    form.keyboard.press("Enter")
    expect(back).to_have_count(0)
    expect(text).to_have_value(before)
    expect(form.get_by_role("region", name="On Bandcamp")).to_be_focused()
    form.keyboard.press("Tab")
    expect(text).to_be_focused()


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
    small = form.get_by_role("radiogroup", name="Pick a cover").get_by_role("radio")
    expect(small).to_have_count(6)
    expect(title).to_have_value("Half a title")
    expect(title).to_be_focused()
    expect(form.get_by_label("Cover 0")).to_be_checked()
    expect(form.get_by_role("button", name="Draw six more")).to_be_visible()


@pytest.mark.req("REQ-APP-13")
@pytest.mark.req("REQ-APP-26")
def test_booth_that_doesnt_answer_is_said_once(
    form: Page, held: threading.Semaphore, console: Console
) -> None:
    console.allow(r"finalize/progress/covers|/work: |net::ERR_FAILED")
    console.allow(r"Failed to fetch|NetworkError when attempting|Load failed")  # each browser's
    form.get_by_label("Draw one from the track").check()
    told = browser.listen(form)
    gone: list[Route] = []

    def refuse(route: Route) -> None:
        gone.append(route)
        route.abort()

    asked = re.compile(r"/progress/|/work$")  # what the page asks by itself: the header's line too
    form.route(asked, refuse)
    press(form, "Draw six covers")
    for _ in range(300):
        if len([r for r in gone if "/progress/" in r.request.url]) > 2:
            break
        form.wait_for_timeout(20)
    form.unroute(asked)
    expect(said(form)).to_have_text("Booth is answering again.", timeout=SOON)
    held.release(10)  # and the page goes on where it was
    expect(said(form)).to_have_text("The covers are drawn.", timeout=SOON)
    expect(said(form).locator("[aria-hidden]")).to_have_count(0)
    assert [one.announced for one in told() if one.announced] == [
        "Drawing six covers.",
        "Booth isn't answering. Is `mph app` still running in the terminal?",
        "Booth is answering again.",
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
    # What mph made of the take goes with mph's render, and what it came from with the other.
    for group, shown in (("What it came from", True), ("What made it", False), ("Stems", False)):
        expect(heading(form, group)).to_be_visible(visible=shown)
    expect(heading(form, "Recordings")).to_be_visible()
    row = form.get_by_role("row", name=re.compile("^Cover.jpg"))
    expect(row).to_be_hidden()  # there is none
    form.get_by_label("Use my own picture").check()
    expect(row).to_be_visible()


# --- what goes into the bundle -----------------------------------------------------------------


@pytest.mark.req("REQ-REL-11")
@pytest.mark.req("REQ-REL-13")
def test_the_table_counts_what_is_in_and_names_what_is_private(form: Page) -> None:
    stems, recordings = heading(form, "Stems"), heading(form, "Recordings")
    allow = form.locator("[data-allow]")
    tick = allow.get_by_role("checkbox")
    named = allow.get_by_role("listitem").filter(visible=True)
    expect(stems).to_contain_text("0 of 4 in the bundle")
    expect(allow).to_be_hidden()  # nothing in it is private
    pick(form, HATS).check()
    expect(stems).to_contain_text("1 of 4 in the bundle")
    expect(allow).to_be_hidden()
    pick(form, KICK).check()
    expect(named).to_have_text([KICK])
    expect(tick).not_to_be_checked()
    expect(allow).to_contain_text(shares.WORD[:60])
    tick.check()
    pick(form, "demo kick").check()  # the word was for something else, so it is asked again
    expect(named).to_have_text([KICK, "demo kick"])
    expect(tick).not_to_be_checked()
    tick.check()
    pick(form, "master.wav", "Excluded").check()  # which isn't private, and changes nothing
    expect(tick).to_be_checked()

    press(form, "All: Stems")
    expect(said(form)).to_have_text(re.compile("^Stems 4 of 4 in the bundle"))
    expect(tick).not_to_be_checked()
    expect(named).to_have_count(4)
    press(form, "All but private: Stems")
    expect(stems).to_contain_text("1 of 4 in the bundle")
    press(form, "None: Recordings")
    expect(recordings).to_contain_text("0 of 4 in the bundle")
    expect(allow).to_be_hidden()
    # A version of the user's own has no stems of mph's, and so nothing of theirs to confirm.
    press(form, "All: Stems")
    expect(allow).to_be_visible()
    form.get_by_label("One I finished myself").check()
    expect(allow).to_be_hidden()
    form.get_by_role("radio", name=re.compile("^mph.s own render")).check()
    expect(allow).to_be_visible()


@pytest.mark.req("REQ-REL-13")
def test_every_release_asks_for_the_word_again(form: Page, served: Served) -> None:
    form.get_by_label("No cover").check()
    pick(form, "demo kick").check()
    tick = form.get_by_role("checkbox", name=re.compile("^I am allowed to pass on"))
    press(form, "Finalize")
    expect(tick).to_be_focused()  # it is what is missing, and nothing starts
    expect(tick).to_have_accessible_description(re.compile("^Say that you may pass on what is"))
    assert not list(served.library.home.rglob("*.zip"))
    tick.check()
    press(form, "Finalize")
    expect(said(form)).to_have_text(re.compile(r"^Finalized: .*\.zip$"), timeout=SOON)
    done = form.get_by_role("region", name="The finished track")
    expect(done).to_contain_text(re.compile("In it because you said, on .*: demo kick\\."))
    # What goes in is as it was, and the tick is gone, also from the browser's own notes.
    for _ in range(2):
        expect(pick(form, "demo kick")).to_be_checked()
        expect(tick).not_to_be_checked()
        form.reload()
    tick.check()
    form.reload()
    expect(tick).not_to_be_checked()
    with served.library.lib.connect() as conn:
        assert [one.thing.name for one in shares.passed(conn)] == ["samples/kick/demo kick.wav"]


@pytest.mark.req("REQ-REL-12")
def test_what_was_left_out_can_be_copied_shown_and_played(form: Page, served: Served) -> None:
    form.get_by_label("No cover").check()
    press(form, "Finalize")
    table = form.get_by_role("table", name="Excluded from the bundle")
    expect(table).to_be_visible(timeout=SOON)
    row = table.get_by_role("row", name=re.compile("^demo kick from Demo Kit"))
    where = str(next(served.library.root.rglob("Demo Kit/demo kick.wav")))
    browser.may_copy(form, served.url)
    for name, words in (
        ("demo kick from Demo Kit", "demo kick from Demo Kit"),
        ("what demo kick from Demo Kit is", "plays Kick"),
        ("the licence of demo kick from Demo Kit", "own recording"),
        ("where demo kick from Demo Kit is", where),
    ):
        row.get_by_role("button", name=f"Copy: {name}", exact=True).click()
        expect(said(form)).to_have_text(f"Copied: {words}")
        assert browser.copied(form) == words
    show = row.get_by_role("button", name="Show in Finder: demo kick from Demo Kit")
    show.focus()
    form.keyboard.press("Enter")
    expect(said(form)).to_have_text("Showing demo kick.wav in the Finder.")
    assert ("open", "-R", where) in served.library.runner.calls
    expect(show).to_be_focused()
    # The audio among it is a playlist to download, by a browser with no window to ask where.
    form.evaluate("() => { delete window.showSaveFilePicker; }")
    with form.expect_download() as started:
        form.get_by_role("link", name="Download the playlist").click()
    found = started.value
    name = found.suggested_filename.replace("_", " ")  # some builds of WebKit write no spaces
    assert name.endswith("(Club master), excluded.m3u8")
    assert where in m3u.files(found.path().read_text("utf-8"))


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
