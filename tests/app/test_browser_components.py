"""Booth's components in a real browser (REQ-APP-23): the player bar, the
keyboard, take tabs, rating forms, drafts, open sections and the status
area, each on the Components view (or a demo benchmark, where it needs a
benchmark's takes), through the roles and names a screen reader would use."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable

import pytest
from playwright.sync_api import Locator, Page, Route, ViewportSize, expect

from mph.bench import ratings
from tests.app import browser
from tests.app.browser import Console
from tests.app.conftest import Served

pytestmark = [pytest.mark.browser, pytest.mark.req("REQ-APP-23")]


def components(page: Page) -> Page:
    page.goto("/components")
    expect(page.get_by_role("heading", level=1)).to_have_text("Components")
    return page


def player(page: Page) -> Locator:
    return page.get_by_role("region", name="Player")


# On Linux WebKit reads back a volume that the sound server rounded, a moment after it was set.
MATCHED = pytest.approx(0.71, abs=0.001)


def audio_state(page: Page) -> dict[str, object]:
    state: dict[str, object] = page.evaluate(
        """() => { const a = document.querySelector('[data-audio]');
                   return {paused: a.paused, src: a.getAttribute('src') || '',
                           volume: a.volume, time: a.currentTime}; }"""
    )
    return state


def take_tab(page: Page, take: str) -> Locator:
    return page.get_by_role("list", name="Takes").get_by_role(
        "link", name=re.compile(rf"^{take}\b")
    )


def started_at(page: Page, act: Callable[[], object]) -> float:
    """Where the player starts playing what ``act`` put in it. What it played
    before may start just as ``act`` comes, so each start is kept with its
    source."""
    page.evaluate(
        """() => { const a = document.querySelector('[data-audio]');
                   if (!window.starts) a.addEventListener('playing', () => {
                     window.starts.push({src: a.getAttribute('src'), time: a.currentTime}); });
                   window.starts = []; }"""
    )
    act()
    src = page.evaluate("() => document.querySelector('[data-audio]').getAttribute('src')")
    page.wait_for_function("src => window.starts.some((s) => s.src === src)", arg=src)
    return float(page.evaluate("src => window.starts.find((s) => s.src === src).time", src))


def rating_form(page: Page, heading: str) -> Locator:
    return page.get_by_role("form", name=heading)


def choose(form: Locator, label: str) -> None:
    """Click a star or a status, as Dean does: on its label."""
    form.locator("label").filter(has_text=re.compile(rf"^\s*{re.escape(label)}\s*$")).click()


@pytest.mark.req("REQ-APP-08")
def test_the_player_plays_says_what_and_stops(page: Page) -> None:
    components(page)
    play = page.locator("#main [data-play]").first
    play.click()
    bar = player(page)
    expect(bar.get_by_role("button", name="Pause")).to_be_visible()
    expect(bar.get_by_role("link", name="A made-up take")).to_have_attribute("href", "/components")
    expect(play).to_have_attribute("aria-pressed", "true")
    state = audio_state(page)
    assert state["src"] == "/components/tone.wav" and state["volume"] == MATCHED
    page.keyboard.press("Escape")
    expect(bar.get_by_text("Nothing playing")).to_be_visible()
    expect(play).to_have_attribute("aria-pressed", "false")
    expect(bar.get_by_role("button", name="Play")).to_be_disabled()


@pytest.mark.req("REQ-FBK-01")
def test_match_loudness_is_a_switch_that_holds(page: Page) -> None:
    components(page)
    page.locator("#main [data-play]").first.click()
    assert audio_state(page)["volume"] == MATCHED
    player(page).get_by_label("Match loudness").uncheck()
    assert audio_state(page)["volume"] == pytest.approx(1.0, abs=0.001)
    page.reload()
    expect(player(page).get_by_label("Match loudness")).not_to_be_checked()
    expect(player(page).get_by_label("Keep the playhead")).not_to_be_checked()


@pytest.mark.req("REQ-APP-10")
@pytest.mark.req("REQ-APP-08")
def test_space_plays_and_pauses_but_not_in_a_box_or_on_a_control(page: Page) -> None:
    components(page)
    page.get_by_role("heading", level=1).click()  # nothing focused
    page.keyboard.press(" ")
    expect(player(page).get_by_role("button", name="Pause")).to_be_visible()
    page.keyboard.press(" ")
    expect(player(page).get_by_role("button", name="Play")).to_be_visible()
    notes = rating_form(page, "A take not rated yet").get_by_label("What you heard")
    notes.click()
    page.keyboard.press(" ")
    expect(notes).to_have_value(" ")
    expect(player(page).get_by_role("button", name="Play")).to_be_visible()
    page.get_by_role("button", name="A button", exact=True).focus()
    page.keyboard.press(" ")
    expect(player(page).get_by_role("button", name="Play")).to_be_visible()
    page.get_by_role("link", name="A link", exact=True).focus()  # a link has no use for Space
    page.keyboard.press(" ")
    expect(player(page).get_by_role("button", name="Pause")).to_be_visible()


@pytest.mark.req("REQ-FBK-01")
@pytest.mark.req("REQ-UX-03")
def test_keep_the_playhead_hands_on_a_paused_takes_moment(page: Page) -> None:
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    bar = player(page)
    page.get_by_role("button", name="Play renoise").click()
    page.wait_for_function("() => document.querySelector('[data-audio]').currentTime > 1.5")
    bar.get_by_role("button", name="Pause").click()
    moment = float(str(audio_state(page)["time"]))
    # Off, choosing another take leaves the paused take in the player ...
    take_tab(page, "supercollider").click()
    expect(page).to_have_url(re.compile(r"\?take=supercollider$"))
    expect(bar.get_by_role("link", name=re.compile(r"· renoise$"))).to_be_visible()
    # ... and on, playing another take starts it at the paused take's moment.
    bar.get_by_label("Keep the playhead").check()
    at = started_at(page, page.get_by_role("button", name="Play supercollider").click)
    assert at == pytest.approx(moment, abs=0.05)
    expect(bar.get_by_role("link", name=re.compile(r"· supercollider$"))).to_be_visible()


@pytest.mark.req("REQ-FBK-01")
@pytest.mark.req("REQ-UX-03")
def test_keep_the_playhead_holds_between_takes_and_their_parts(page: Page) -> None:
    """Dean, 2026-12-19: a part started from the top, though the switch was on."""
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    bar = player(page)
    bar.get_by_label("Keep the playhead").check()
    page.get_by_text("Sounds used (4)").click()
    sounds = page.get_by_role("region", name="Sounds used in renoise")
    # A part starts where its take is ...
    page.get_by_role("button", name="Play renoise").click()
    page.wait_for_function("() => document.querySelector('[data-audio]').currentTime > 1.5")
    at = started_at(page, sounds.get_by_role("button", name="Play the kick part of renoise").click)
    assert 1.5 <= at < 3
    # ... plays on when another take is chosen, and hands its moment, paused
    # too, to the same part of that take ...
    bar.get_by_role("button", name="Pause").click()
    moment = float(str(audio_state(page)["time"]))
    take_tab(page, "supercollider").click()
    expect(page).to_have_url(re.compile(r"\?take=supercollider$"))
    expect(bar.get_by_role("link", name=re.compile(r"kick part of renoise$"))).to_be_visible()
    sounds = page.get_by_role("region", name="Sounds used in supercollider")
    kick = sounds.get_by_role("button", name="Play the kick part of supercollider")
    assert started_at(page, kick.click) == pytest.approx(moment, abs=0.05)
    # ... and the whole take starts there again.
    take = page.get_by_role("button", name="Play supercollider")
    assert started_at(page, take.click) >= moment
    # A sound on its own isn't on the take's timeline: it starts from the top.
    take_tab(page, "renoise").click()
    sounds = page.get_by_role("region", name="Sounds used in renoise")
    alone = sounds.get_by_role("button", name="Play the kick sound on its own")
    assert started_at(page, alone.click) == pytest.approx(0, abs=0.05)


@pytest.mark.req("REQ-FBK-01")
@pytest.mark.req("REQ-UX-03")
def test_after_a_take_played_to_its_end_the_next_starts_from_the_top(page: Page) -> None:
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    bar = player(page)
    bar.get_by_label("Keep the playhead").check()
    page.get_by_role("button", name="Play renoise").click()
    page.wait_for_function("() => document.querySelector('[data-audio]').duration > 0")
    bar.get_by_role("slider", name="Position").press("End")
    page.wait_for_function("() => document.querySelector('[data-audio]').ended")
    take_tab(page, "supercollider").click()
    expect(bar.get_by_role("link", name=re.compile(r"· supercollider$"))).to_be_visible()
    expect(bar.locator("[data-time]")).to_have_text("0:00")
    assert started_at(page, lambda: page.keyboard.press(" ")) == pytest.approx(0, abs=0.05)


@pytest.mark.req("REQ-APP-10")
def test_slash_finds_and_question_mark_lists_the_shortcuts(page: Page) -> None:
    components(page)
    page.get_by_role("heading", level=1).click()
    page.keyboard.press("/")
    header = page.get_by_role("search").get_by_role("searchbox", name=re.compile("^Search"))
    expect(header).to_be_focused()  # the header's, not a sound search's words
    page.keyboard.type("?")  # typed, not a shortcut, in a box
    expect(header).to_have_value("?")
    page.get_by_role("heading", level=1).click()
    page.keyboard.press("?")
    shortcuts = page.get_by_role("dialog", name="Keyboard shortcuts")
    expect(shortcuts).to_be_visible()
    page.keyboard.press("Escape")
    expect(shortcuts).to_be_hidden()


@pytest.mark.req("REQ-APP-10")
def test_the_arrow_keys_move_between_take_tabs(page: Page) -> None:
    components(page)
    tabs = page.get_by_role("list", name="Takes").get_by_role("link")
    tabs.nth(0).focus()
    page.keyboard.press("ArrowRight")
    expect(tabs.nth(1)).to_be_focused()
    page.keyboard.press("End")
    expect(tabs.nth(3)).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(tabs.nth(0)).to_be_focused()
    page.keyboard.press("ArrowLeft")
    expect(tabs.nth(3)).to_be_focused()
    page.keyboard.press("Home")
    expect(tabs.nth(0)).to_be_focused()


@pytest.mark.req("REQ-APP-11")
@pytest.mark.req("REQ-UX-03")
def test_the_chosen_takes_tab_meets_its_panel(page: Page) -> None:
    """Also beside a taller tab: on a Mac, a tab's stars are taller than another's words."""
    page.goto("/benchmarks/BM-DEMO-01?take=fresh-take")
    take_tab(page, "renoise").evaluate("(tab) => { tab.style.minHeight = '6rem'; }")
    tab = take_tab(page, "fresh-take").bounding_box()
    panel = page.get_by_role("region", name=re.compile("^fresh-take")).bounding_box()
    assert tab and panel
    assert abs(tab["y"] + tab["height"] - panel["y"]) < 1


@pytest.mark.req("REQ-APP-14")
@pytest.mark.req("REQ-UX-03")
def test_takes_that_need_two_rows_are_boxes_of_their_own(page: Page) -> None:
    """Only the last row meets the panel, so there the chosen take's tab isn't left open below
    (Dean's Mac, 2026-12-31). The takes decide it, not the window's width alone."""
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    panel = page.locator("#take-panel")
    line = str(panel.evaluate("(panel) => getComputedStyle(panel).borderLeftColor"))

    def boxes(take: str, are: bool) -> None:
        closed = expect(take_tab(page, take))
        (closed.to_have_css if are else closed.not_to_have_css)("border-bottom-color", line)
        expect(panel).to_have_css("border-top-width", "1px" if are else "0px")

    boxes("renoise", False)
    page.set_viewport_size(browser.PHONE)
    boxes("renoise", True)
    take_tab(page, "synth-kit").click()  # the view changes around the tabs
    expect(panel).to_contain_text("Rate synth-kit")
    boxes("synth-kit", True)
    page.add_init_script(
        """document.addEventListener('DOMContentLoaded', () => {
             const tab = document.querySelector('.tab[aria-current]');
             window.first = getComputedStyle(tab).borderBottomColor; });"""
    )
    page.reload()
    assert page.evaluate("window.first") == line  # they aren't drawn open first
    page.set_viewport_size(browser.DESKTOP)
    boxes("synth-kit", False)
    page.locator(".tab").evaluate_all(
        "(tabs) => tabs.forEach((tab) => { tab.style.minWidth = '20rem'; })"
    )
    boxes("synth-kit", True)


SIZES = pytest.mark.parametrize("size", [browser.PHONE, browser.DESKTOP], ids=["phone", "desktop"])


def long_words(link: Locator) -> None:
    link.evaluate("(link) => { link.textContent = 'a name or a reason of many words '.repeat(9); }")


@SIZES
@pytest.mark.req("REQ-APP-14")
@pytest.mark.req("REQ-APP-26")
def test_a_long_line_of_work_begins_beside_its_mark(page: Page, size: ViewportSize) -> None:
    """Why a render failed may need two lines (Dean's Mac, 2026-12-31)."""
    page.set_viewport_size(size)
    components(page)
    for key, mark in (("work-going", ".spinner"), ("work-done", ".mark"), ("work-failed", ".mark")):
        line = page.locator(f"#{key}")
        long_words(line.get_by_role("link").first)
        beside: bool = line.evaluate(
            """(line, mark) => {
                 const sign = line.querySelector(mark).getBoundingClientRect();
                 const words = line.querySelector('a').getClientRects();
                 const middle = (sign.top + sign.bottom) / 2;
                 return words.length > 1 && words[0].left > sign.left
                   && words[0].top < middle && middle < words[0].bottom; }""",
            mark,
        )
        assert beside, key


@SIZES
@pytest.mark.req("REQ-APP-14")
@pytest.mark.req("REQ-UX-14")
def test_a_long_name_stays_beside_its_buttons(page: Page, size: ViewportSize) -> None:
    page.set_viewport_size(size)
    page.goto("/made")
    sound = page.get_by_role("list", name="Sounds mph made").get_by_role("listitem").first
    long_words(sound.locator(".name"))
    name = sound.locator(".name").bounding_box()
    add = sound.get_by_role("button", name=re.compile("in the selection$")).bounding_box()
    assert name and add
    assert name["x"] >= add["x"] + add["width"]
    assert name["y"] <= add["y"] + add["height"] / 2 <= name["y"] + name["height"]


@pytest.mark.req("REQ-APP-13")
@pytest.mark.req("REQ-APP-14")
def test_what_booth_says_is_in_line_with_the_page(page: Page) -> None:
    """In a wide window the page keeps to its middle, and the line above the player with it."""
    form = rating_form(components(page), "A take not rated yet")
    choose(form, "3 stars")
    form.get_by_role("button", name="Save rating for fresh").click()
    said = page.get_by_role("status")
    expect(said).to_contain_text("nothing was saved")
    for width in (360, 1280, 1800):
        page.set_viewport_size({"width": width, "height": 800})
        left = """(one) => { const words = document.createRange(); words.selectNodeContents(one);
                             return words.getBoundingClientRect().left; }"""
        assert said.evaluate(left) == page.get_by_role("heading", level=1).evaluate(left), width


@pytest.mark.req("REQ-APP-11")
def test_a_line_under_a_button_is_for_words(page: Page) -> None:
    """Under a sign, such as Stop's square, it would read as a part of the sign."""
    components(page).get_by_role("button", name="made-up kick.wav in the selection").click()
    expect(page.get_by_role("button", name=re.compile("out of the selection$"))).to_be_visible()
    underlined: list[str] = page.evaluate(
        """() => [...document.querySelectorAll('button')].filter((button) =>
             getComputedStyle(button).textDecorationLine === 'underline')
             .map((button) => button.textContent.trim())"""
    )
    assert "Clear" in underlined
    assert [words for words in underlined if not re.search(r"\w", words)] == []


@pytest.mark.req("REQ-UX-04")
@pytest.mark.req("REQ-APP-02")
def test_a_rating_form_says_what_each_choice_means(page: Page) -> None:
    form = rating_form(components(page), "A take not rated yet")
    save = form.get_by_role("button", name="Save rating for fresh")
    expect(form.locator(".meaning")).to_have_text(ratings.meaning(0, None))
    expect(save).to_have_attribute("aria-disabled", "true")
    choose(form, "4 stars")
    expect(form.get_by_label("4 stars")).to_be_checked()
    expect(form.locator(".meaning")).to_have_text(ratings.meaning(4, None))
    expect(save).not_to_have_attribute("aria-disabled", "true")
    choose(form, "Unresolved")
    expect(form.locator(".meaning")).to_have_text(ratings.meaning(4, ratings.UNRESOLVED))


@pytest.mark.req("REQ-APP-10")
@pytest.mark.req("REQ-UX-07")
def test_the_arrow_keys_move_between_stars_and_statuses(page: Page) -> None:
    form = rating_form(components(page), "A take with its own rating")
    form.get_by_label("4 stars").focus()
    page.keyboard.press("ArrowRight")
    expect(form.get_by_label("5 stars")).to_be_checked()
    expect(form.locator(".meaning")).to_have_text(ratings.meaning(5, ratings.RESOLVED))
    page.keyboard.press("Tab")
    expect(form.get_by_label("Resolved", exact=True)).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(form.get_by_label("Unresolved")).to_be_checked()


@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-APP-04")
def test_what_dean_types_is_kept_until_saved_or_discarded(page: Page) -> None:
    form = rating_form(components(page), "A take not rated yet")
    expect(form.get_by_role("button", name="Discard changes")).to_be_hidden()  # nothing to
    choose(form, "2 stars")
    form.get_by_label("What you heard").fill("0:42 the hats are too loud")
    expect(form.get_by_text("Not saved yet.")).to_be_visible()
    page.reload()
    form = rating_form(page, "A take not rated yet")
    expect(form.get_by_label("What you heard")).to_have_value("0:42 the hats are too loud")
    expect(form.get_by_label("2 stars")).to_be_checked()
    expect(form.get_by_text("Not saved yet.")).to_be_visible()
    form.get_by_role("button", name="Discard changes").click()
    expect(form.get_by_label("What you heard")).to_have_value("")
    expect(form.get_by_label("0 stars")).to_be_checked()
    expect(form.get_by_text("Not saved yet.")).to_be_hidden()
    expect(form.get_by_role("button", name="Discard changes")).to_be_hidden()
    expect(page.get_by_role("status")).to_have_text("Discarded what you hadn't saved.")
    page.reload()
    expect(rating_form(page, "A take not rated yet").get_by_label("What you heard")).to_have_value(
        ""
    )


@pytest.mark.req("REQ-UX-04")
def test_plus_time_adds_the_players_time_where_the_caret_was(page: Page) -> None:
    form = rating_form(components(page), "A take not rated yet")
    notes = form.get_by_label("What you heard")
    notes.fill("hats")
    form.get_by_role("button", name="+ time").click()
    expect(notes).to_have_value("hats 0:00 ")
    expect(notes).to_be_focused()


def test_copy_puts_a_command_on_the_clipboard(page: Page, served: Served) -> None:
    browser.may_copy(page, served.url)
    components(page)
    page.get_by_role("button", name="Copy").first.click()
    said = "Copied: mph bench render BM-DEMO-01 --variant renoise"
    expect(page.get_by_role("status")).to_have_text(said)
    assert browser.copied(page) == said.removeprefix("Copied: ")


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-APP-11")
def test_a_sound_that_isnt_on_disk_has_its_button_off_and_says_why(page: Page) -> None:
    components(page)
    off = page.get_by_role("button", name="A sound that isn't on disk now")
    said = (
        "A sound isn't on disk now. Render the take again to make it:"
        " mph bench render BM-DEMO-01 --variant renoise --stems --force-rerender"
    )
    expect(off).to_be_disabled()  # aria-disabled: it can still be found, and says why
    expect(off).to_have_accessible_description(said)
    off.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("status")).to_have_text(said)
    expect(player(page).get_by_text("Nothing playing")).to_be_visible()


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-APP-12")
def test_coming_back_to_booth_turns_a_sound_on_and_nothing_moves(
    page: Page, served: Served
) -> None:
    """The look again changes only what changed: the take plays on, the
    sounds stay open, and the notes keep their words and the caret."""
    hat = served.render_file("BM-DEMO-01", "renoise", "sounds/ohh.wav")
    made = hat.read_bytes()
    hat.unlink()
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    page.get_by_text("Sounds used (4)").click()
    sounds = page.get_by_role("region", name="Sounds used in renoise")
    expect(sounds.get_by_role("button", name="The ohh sound isn't on disk now")).to_be_disabled()
    page.get_by_role("button", name="Play renoise").click()
    notes = rating_form(page, "Rate renoise").get_by_label("What you heard")
    notes.fill("0:02 the hats")
    before = page.evaluate("window.scrollY")
    hat.write_bytes(made)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(sounds.get_by_role("button", name="Play the ohh sound on its own")).to_be_visible()
    expect(page.locator("details[data-section=sounds]")).to_have_attribute("open", "")
    expect(notes).to_be_focused()
    expect(notes).to_have_value("0:02 the hats")
    assert page.evaluate("window.scrollY") == before
    state = audio_state(page)
    assert not state["paused"] and str(state["src"]).endswith("/BM-DEMO-01.wav")


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-APP-13")
def test_what_cant_be_played_says_why(page: Page, served: Served, console: Console) -> None:
    console.allow(r"/audio/|status of 404|media resource|net::ERR_FAILED")  # logged of each
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    panel = page.get_by_role("region", name=re.compile("^renoise"))
    said, sounds = page.get_by_role("status"), re.compile("/audio/")
    # Its audio was pruned while its page was open, which says how to get it back, at once.
    served.render_file("BM-DEMO-01", "renoise", "BM-DEMO-01.wav").unlink()
    panel.get_by_role("button", name="Play renoise").click()
    expect(said).to_have_text(
        "Couldn't play BM-DEMO-01 Four on the floor · renoise: it isn't on disk now. "
        "Its page says how to get it back."
    )
    expect(panel.get_by_role("button", name="Render renoise")).to_be_visible()
    # Its Play renders it now, and then plays it: the same file, which wasn't there before.
    panel.get_by_role("button", name="Play renoise").click()
    expect(player(page).get_by_role("button", name="Pause")).to_be_visible(timeout=15_000)
    player(page).get_by_role("button", name="Stop").click()
    # Booth has stopped.
    take_tab(page, "synth-kit").click()
    page.route(sounds, lambda route: route.abort())
    page.get_by_role("button", name="Play synth-kit").click()
    expect(said).to_have_text(
        "Couldn't play BM-DEMO-01 Four on the floor · synth-kit: Booth isn't answering. "
        "Is `mph app` still running in the terminal?"
    )
    # It is there, and this browser can't read it.
    page.unroute(sounds)
    page.route(sounds, lambda route: route.fulfill(body="not a sound"))
    page.get_by_role("button", name="Play synth-kit").click()
    expect(said).to_have_text(
        "Couldn't play BM-DEMO-01 Four on the floor · synth-kit: this browser can't read it."
    )


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-APP-12")
def test_a_look_that_comes_back_after_dean_moved_on_is_dropped(page: Page, served: Served) -> None:
    served.render_file("BM-DEMO-01", "renoise", "sounds/ohh.wav").unlink()
    # Held from the start: Firefox gives a page a focus of its own as it opens. When
    # app.js listens by then, that look goes first, and while it is on its way the
    # test's own focus is ignored, one look at a time (CI, 2026-12-25). So whichever
    # look comes first is the one held.
    held: list[Route] = []
    page.route(
        re.compile(r"\?take=renoise$"),
        lambda route: (
            held.append(route)
            if route.request.headers.get("hx-booth-look-again")
            else route.continue_()
        ),
    )
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    for _ in range(250):
        if held:
            break
        page.wait_for_timeout(20)
    assert held, "coming back to Booth didn't look again"
    take_tab(page, "supercollider").click()
    expect(page).to_have_url(re.compile(r"\?take=supercollider$"))
    page.evaluate(
        """() => { window.looked = new Promise((done) => document.addEventListener(
                     'htmx:finally:request', (e) => {
                       const asked = e.detail.ctx?.request?.headers ?? {};
                       if (asked['HX-Booth-Look-Again']) done(); })); }"""
    )
    held[0].continue_()
    page.evaluate("window.looked")
    expect(page).to_have_url(re.compile(r"\?take=supercollider$"))
    expect(page.get_by_role("heading", level=3).first).to_contain_text("supercollider")


@pytest.mark.req("REQ-APP-24")
@pytest.mark.req("REQ-APP-26")
def test_leaving_a_page_calls_off_what_it_still_asks(page: Page) -> None:
    """Firefox and Safari break off what a page still asks as soon as another page is asked
    for, or the tab closes, and htmx logs that as an error (CI, 2026-12-25). Booth calls it
    off first, with the question that waits behind it, which htmx would send next (CI,
    2026-12-30). Both end quietly, and a page that stays asks on."""
    held: list[Route] = []

    def hold(route: Route) -> None:
        """What the first page asks is never answered."""
        if route.request.frame.url.endswith("/projects"):
            held.append(route)
        else:
            route.continue_()

    def comes_back() -> None:
        page.evaluate("window.dispatchEvent(new Event('focus'))")  # asks how long work goes

    def asks(count: int) -> None:
        for _ in range(250):
            comes_back()
            if len(held) >= count:
                return
            page.wait_for_timeout(20)
        raise AssertionError("coming back to Booth didn't ask about long work")

    page.route(re.compile(r"/work$"), hold)
    page.goto("/projects")
    asks(1)
    comes_back()  # one question is on its way now, and one waits for its answer
    # As when what was asked for turns out not to be a page, so the page stays.
    both_ended = page.evaluate(
        """() => new Promise((done) => {
             let going = 2;
             const ends = () => { going -= 1; if (going === 0) done(true); };
             document.addEventListener('htmx:finally:request', ends);
             setTimeout(() => done(false), 5000);
             window.dispatchEvent(new Event('beforeunload')); })"""
    )
    assert both_ended, "the question that waited was sent as the page was left"
    asks(2)
    expect(page.get_by_role("status")).to_have_text("")  # not "Booth isn't answering"
    comes_back()
    page.goto("/ideas")  # with one question on its way, and one that waits
    expect(page).to_have_title("Ideas · Booth")


@pytest.mark.req("REQ-APP-13")
def test_a_save_that_would_do_nothing_isnt_sent_and_says_why(page: Page) -> None:
    form = rating_form(components(page), "A take not rated yet")
    sent: list[str] = []
    page.on("request", lambda r: sent.append(r.method) if r.method == "POST" else None)
    save = form.get_by_role("button", name="Save rating for fresh")
    expect(save).to_be_disabled()  # aria-disabled: it can still be found, and says why
    save.click(force=True)
    expect(page.get_by_role("status")).to_have_text(ratings.meaning(0, None))
    assert sent == []


@pytest.mark.req("REQ-APP-13")
@pytest.mark.req("REQ-APP-12")
def test_a_save_says_how_it_went_and_nothing_moves(page: Page) -> None:
    components(page)
    page.locator("#main [data-play]").first.click()
    form = rating_form(page, "A take not rated yet")
    form.scroll_into_view_if_needed()
    choose(form, "3 stars")
    before = page.evaluate("window.scrollY")
    with page.expect_response(lambda r: r.request.method == "POST") as answer:
        form.get_by_role("button", name="Save rating for fresh").click()
    assert answer.value.status == 200
    expect(page.get_by_role("status")).to_have_text(
        "That form is a made-up one, so nothing was saved."
    )
    expect(form.get_by_label("What you heard")).to_be_visible()
    assert page.evaluate("window.scrollY") == before
    assert audio_state(page)["src"] == "/components/tone.wav"  # the player wasn't touched


def come_back(page: Page) -> None:
    """Leave Booth's window and come back, and wait until it has looked again. While a look is
    on its way Booth starts no other, and Firefox has a page look as it opens, by a focus of its
    own (CI, 2026-12-30). So one from before is waited for, and then this comes back again."""
    page.evaluate(
        """() => new Promise((done) => {
             let look = null;
             const comeBack = () => document.dispatchEvent(new Event('visibilitychange'));
             document.addEventListener('htmx:before:request', (e) => { look ??= e.detail.ctx; });
             document.addEventListener('htmx:finally:request', (e) => {
               if (e.detail.ctx === look) done();
               else if (!look) setTimeout(comeBack); });
             comeBack(); })"""
    )


@pytest.mark.req("REQ-APP-13")
@pytest.mark.req("REQ-APP-12")
def test_what_booth_says_moves_nothing(page: Page, served: Served) -> None:
    """The line opens with the press it answers. Were it emptied between two things said, the
    player bar would drop and come up again under Dean's pointer, which loses a click, and a
    page at its end would jump."""
    served.render_file("BM-DEMO-01", "renoise", "sounds/ohh.wav").unlink()
    page.goto("/benchmarks/BM-DEMO-01?take=renoise")
    page.get_by_text("Sounds used (4)").click()
    off = page.get_by_role("button", name="The ohh sound isn't on disk now")
    why = str(
        off.evaluate(
            "(one) => document.getElementById(one.getAttribute('aria-describedby')).textContent"
        )
    ).strip()
    said = browser.listen(page)

    def says_why(times: int) -> None:
        off.dispatch_event("click")  # with the page where it is
        for _ in range(250):
            if [one.announced for one in said()].count(why) == times:
                return
            page.wait_for_timeout(20)
        raise AssertionError(f"not said {times} times: {said()}")

    says_why(1)
    says_why(2)
    # To the eye the words are there at once and stay. A screen reader finds the line empty
    # first, so it reads the same words again.
    assert [one.announced for one in said()] == ["", why, "", why]
    assert {one.shown for one in said()} == {why}
    assert len({one.height for one in said()}) == 1
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    at_the_end = page.evaluate("window.scrollY")
    says_why(3)
    assert page.evaluate("window.scrollY") == at_the_end
    # Coming back to Booth looks again, with nothing to say: what was said stays.
    with page.expect_response(re.compile(r"\?take=renoise$")):
        come_back(page)
    expect(page.get_by_role("status")).to_have_text(why)
    assert page.evaluate("window.scrollY") == at_the_end


@pytest.mark.req("REQ-APP-13")
def test_an_answer_that_says_the_same_again_is_announced_again(page: Page) -> None:
    form = rating_form(components(page), "A take not rated yet")
    said = browser.listen(page)
    for stars in ("3 stars", "4 stars"):
        choose(form, stars)
        with page.expect_response(lambda r: r.request.method == "POST"):
            form.get_by_role("button", name="Save rating for fresh").click()
        expect(form).not_to_have_attribute("aria-busy", "true")
    made_up = "That form is a made-up one, so nothing was saved."
    expect(page.get_by_role("status").locator("[aria-hidden]")).to_have_count(0)
    assert [one.announced for one in said()] == ["", made_up, "", made_up]


@pytest.mark.req("REQ-APP-13")
@pytest.mark.req("REQ-APP-26")
@pytest.mark.parametrize("take", ["renoise", ""])
def test_booth_says_when_it_answers_again(
    take: str, page: Page, served: Served, console: Console
) -> None:
    """In a view that looks again as Dean comes back, for a sound that has gone, and in one
    that asks only about long work: "is it still running" doesn't stay on once it is."""
    console.allow(r"take=renoise: |/work: |net::ERR_FAILED")
    console.allow(r"Failed to fetch|NetworkError when attempting|Load failed")  # each browser's
    served.render_file("BM-DEMO-01", "renoise", "sounds/ohh.wav").unlink()
    page.goto(f"/benchmarks/BM-DEMO-01?take={take}" if take else "/projects")
    said, asked = page.get_by_role("status"), re.compile(r"\?take=renoise$" if take else "/work$")
    page.route(asked, lambda route: route.abort())
    come_back(page)
    expect(said).to_have_text("Booth isn't answering. Is `mph app` still running in the terminal?")
    page.unroute(asked)
    come_back(page)
    expect(said).to_have_text("Booth is answering again.")


# Late, as when a browser puts an event off until it next draws the page.
LATE_TOGGLES = """
  const listen = document.addEventListener.bind(document);
  document.addEventListener = (type, hear, options) => listen(
    type, type === "toggle" ? (event) => setTimeout(() => hear(event), 5000) : hear, options);
"""


@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-APP-04")
def test_a_section_stays_as_dean_left_it(page: Page) -> None:
    """However soon after the click the page is left (Dean's Mac, 2026-12-30)."""
    page.add_init_script(LATE_TOGGLES)
    components(page)
    ratings_so_far = page.locator("details[data-section=history]")
    expect(ratings_so_far).not_to_have_attribute("open", "")
    ratings_so_far.locator("summary").click()
    expect(ratings_so_far).to_have_attribute("open", "")
    page.reload()
    expect(ratings_so_far).to_have_attribute("open", "")
    ratings_so_far.locator("summary").click()
    expect(ratings_so_far).not_to_have_attribute("open", "")
    page.reload()
    expect(ratings_so_far).not_to_have_attribute("open", "")


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-APP-26")
def test_a_take_can_be_heard_and_rated_while_its_stems_are_rendered(
    page: Page, held: threading.Semaphore
) -> None:
    page.goto("/benchmarks/BM-DEMO-02?take=supercollider")
    page.get_by_text("Sounds used (3)").click()
    page.get_by_role("button", name="Render stems").click()
    going = "Rendering the stems of BM-DEMO-02, supercollider"
    expect(page.locator(".stems")).to_contain_text(f"Runs now: {going}")
    expect(page.get_by_role("status")).to_have_text(f"{going}.")
    page.get_by_role("button", name="Play supercollider").click()
    notes = rating_form(page, "Rate supercollider").get_by_label("What you heard")
    notes.fill("0:02 the hats")
    expect(page.get_by_text("rendering, never rendered")).to_be_visible()
    held.release()
    done = "The stems of BM-DEMO-02, supercollider are rendered"
    expect(page.get_by_role("status")).to_have_text(done)
    sounds = page.get_by_role("region", name="Sounds used in supercollider")
    expect(sounds.get_by_role("button", name="Play the kick part of supercollider")).to_be_visible()
    expect(notes).to_be_focused()
    expect(notes).to_have_value("0:02 the hats")
    state = audio_state(page)
    assert not state["paused"] and str(state["src"]).endswith("/BM-DEMO-02.wav")


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-UX-08")
@pytest.mark.req("REQ-APP-26")
def test_a_pruned_take_whose_stems_are_rendered_can_be_heard_whole_and_in_parts(
    page: Page, held: threading.Semaphore
) -> None:
    """It says how that goes where its own render would, and by its parts."""
    page.goto("/benchmarks/BM-DEMO-02?take=renoise")
    panel = page.get_by_role("region", name=re.compile(r"^renoise"))
    panel.get_by_text("Sounds used (3)").click()
    panel.get_by_role("button", name="Render stems again").click()
    going = panel.locator(".rendering")
    expect(going).to_have_count(2)
    for part in going.all():
        expect(part).to_contain_text("Runs now: Rendering the stems of BM-DEMO-02, renoise")
        expect(part).to_contain_text("asked to (--force-rerender)")  # as it goes on
    expect(panel.get_by_role("button", name=re.compile("^Render"))).to_have_count(0)
    held.release()
    expect(panel.get_by_role("button", name="Play renoise", exact=True)).to_be_enabled()
    sounds = panel.get_by_role("region", name="Sounds used in renoise")
    expect(sounds.get_by_role("button", name="Play the kick part of renoise")).to_be_visible()
    expect(going).to_have_count(0)
