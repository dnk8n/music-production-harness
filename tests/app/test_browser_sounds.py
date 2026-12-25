"""Booth's sound views in a real browser (REQ-APP-23): the selection beside a list of
sounds, played in order or together (REQ-UX-12), and the keys of a list (REQ-UX-11,
REQ-APP-10), through the roles and names a screen reader would use."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Locator, Page, expect

pytestmark = [pytest.mark.browser, pytest.mark.req("REQ-APP-23")]

# What the browser is asked to play together: each sound's start, and each level.
LISTEN = """
window.started = [];
window.gains = [];
const start = AudioBufferSourceNode.prototype.start;
AudioBufferSourceNode.prototype.start = function (when, ...rest) {
  window.started.push({ when, now: this.context.currentTime, loop: this.loop });
  return start.call(this, when, ...rest);
};
const createGain = BaseAudioContext.prototype.createGain;
BaseAudioContext.prototype.createGain = function () {
  const gain = createGain.call(this);
  window.gains.push(gain);
  return gain;
};
"""
# Audio that starts suspended and runs a moment later, as Firefox's does.
LATE = """
const Real = window.AudioContext;
window.AudioContext = class extends Real {
  constructor(...args) {
    super(...args);
    this.suspend();
    setTimeout(() => this.resume(), 1500);
  }
};
"""
STEM = "0 to 0.484 s of the drums of The Made-Ups - Demo song.wav"


def player(page: Page) -> Locator:
    return page.get_by_role("region", name="Player")


def selection(page: Page) -> Locator:
    return page.get_by_role("region", name="Selection")


def chosen(page: Page) -> Locator:
    return page.get_by_role("list", name="Sounds in the selection").get_by_role("link")


def pick(page: Page, name: str) -> Locator:
    return page.locator("#main .found").get_by_role("button", name=f"{name} in the selection")


def status(page: Page) -> Locator:
    return page.locator("#status")


@pytest.mark.req("REQ-UX-12")
@pytest.mark.req("REQ-APP-04")
def test_plus_adds_a_sound_to_the_selection_which_outlasts_a_reload(page: Page) -> None:
    page.goto("/sounds")
    kick = pick(page, "demo kick.wav")
    kick.click()
    expect(kick).to_have_attribute("aria-pressed", "true")
    expect(chosen(page)).to_have_text(["demo kick.wav"])
    expect(status(page)).to_have_text(
        "Added demo kick.wav to the selection. 1 sound in the selection."
    )
    page.reload()
    expect(chosen(page)).to_have_text(["demo kick.wav"])
    expect(pick(page, "demo kick.wav")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("link", name="Made by mph").first.click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Made by mph")
    expect(chosen(page)).to_have_text(["demo kick.wav"])  # beside every sound view
    pick(page, STEM).click()
    expect(chosen(page)).to_have_text(["demo kick.wav", STEM])
    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_have_text("Sounds")
    expect(chosen(page)).to_have_text(["demo kick.wav", STEM])
    pick(page, "demo kick.wav").click()  # pressed again: taken out
    expect(chosen(page)).to_have_text([STEM])
    expect(status(page)).to_have_text(
        "Took demo kick.wav out of the selection. 1 sound in the selection."
    )
    selection(page).get_by_role("button", name="Clear").click()
    expect(chosen(page)).to_have_count(0)
    expect(selection(page).get_by_text("Nothing in it yet")).to_be_visible()
    expect(selection(page).get_by_role("heading", name="Selection")).to_be_focused()


@pytest.mark.req("REQ-UX-12")
def test_the_selection_plays_together_from_one_start_each_at_its_level(page: Page) -> None:
    page.add_init_script(LISTEN)
    page.goto("/sounds")
    for name in ("demo kick.wav", "demo clap.wav"):
        pick(page, name).click()
    clap = selection(page).get_by_role("slider", name="Level of demo clap.wav")
    clap.focus()
    page.keyboard.press("ArrowLeft")  # a slider keeps its own arrows
    expect(clap).to_have_value("0.95")
    selection(page).get_by_role("checkbox", name="Loop").check()
    selection(page).get_by_role("button", name="Play together").click()
    expect(player(page)).to_contain_text("2 sounds together, looping")
    page.wait_for_function("() => window.started.length === 2")
    starts = page.evaluate("() => window.started")
    assert starts[0]["when"] == starts[1]["when"] > starts[0]["now"]  # a common start, ahead
    assert all(one["loop"] for one in starts)
    levels = page.evaluate("() => window.gains.map((g) => g.gain.value)")
    assert levels == pytest.approx([1, 0.95], abs=1e-6)  # an AudioParam holds 32 bits
    clap.fill("0.5")  # heard at once, while they play
    page.wait_for_function("() => window.gains[1].gain.value === 0.5")
    page.get_by_role("heading", level=1).click()
    page.keyboard.press("Escape")  # stops the selection too
    expect(player(page).get_by_text("Nothing playing")).to_be_visible()
    page.reload()
    expect(selection(page).get_by_role("slider", name="Level of demo clap.wav")).to_have_value(
        "0.5"
    )
    expect(selection(page).get_by_role("checkbox", name="Loop")).to_be_checked()


@pytest.mark.req("REQ-UX-12")
def test_the_bar_says_the_sounds_play_together_once_the_browser_lets_them(page: Page) -> None:
    # Firefox's audio starts suspended, and the bar said "Play" all the while it played.
    page.add_init_script(LATE)
    page.goto("/sounds")
    for name in ("demo kick.wav", "demo clap.wav"):
        pick(page, name).click()
    selection(page).get_by_role("checkbox", name="Loop").check()
    selection(page).get_by_role("button", name="Play together").click()
    expect(player(page)).to_contain_text("2 sounds together, looping")
    expect(player(page).get_by_role("button", name="Play")).to_be_enabled()  # not yet
    expect(player(page).get_by_role("button", name="Pause")).to_be_enabled()  # it runs now
    player(page).get_by_role("button", name="Pause").click()
    expect(player(page).get_by_role("button", name="Play")).to_be_enabled()
    selection(page).get_by_role("button", name="Stop").click()


@pytest.mark.req("REQ-UX-12")
def test_the_selection_plays_in_order_one_after_another(page: Page) -> None:
    page.goto("/sounds")
    for name in ("demo kick.wav", "demo clap.wav"):
        pick(page, name).click()
    selection(page).get_by_role("button", name="Play in order").click()
    expect(player(page)).to_contain_text("demo kick.wav (1 of 2)")
    expect(player(page)).to_contain_text("demo clap.wav (2 of 2)")  # once the kick ends
    selection(page).get_by_role("button", name="Stop").click()
    expect(player(page).get_by_text("Nothing playing")).to_be_visible()


@pytest.mark.req("REQ-UX-12")
def test_a_sound_that_isnt_on_disk_cant_be_added_and_says_why(page: Page) -> None:
    page.goto("/sounds")
    off = pick(page, "demo shaker.wav")
    expect(off).to_have_attribute("aria-disabled", "true")
    off.click(force=True)
    expect(status(page)).to_contain_text("isn't where the catalogue last saw it")
    expect(chosen(page)).to_have_count(0)


@pytest.mark.req("REQ-APP-10")
@pytest.mark.req("REQ-UX-11")
def test_the_arrows_mark_a_sound_space_plays_it_a_adds_it_and_l_opens_its_lineage(
    page: Page,
) -> None:
    page.goto("/made")
    page.get_by_role("heading", level=1).click()
    rows = page.get_by_role("list", name="Sounds mph made").get_by_role("listitem")
    page.keyboard.press("ArrowDown")
    expect(rows.nth(0)).to_have_attribute("data-marked", "")
    expect(rows.nth(0).get_by_role("button", name=re.compile("^Play "))).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(rows.nth(1)).to_have_attribute("data-marked", "")
    expect(rows.nth(0)).not_to_have_attribute("data-marked", "")
    page.keyboard.press(" ")
    expect(player(page).get_by_role("link", name=STEM)).to_be_visible()
    page.keyboard.press("a")
    expect(pick(page, STEM)).to_have_attribute("aria-pressed", "true")
    expect(chosen(page)).to_have_text([STEM])
    page.keyboard.press("l")
    expect(page).to_have_url(re.compile(r"/sounds/[0-9a-f]{64}#lineage$"))
    expect(page.get_by_role("heading", level=1)).to_have_text(STEM)
    expect(page.locator("#lineage")).to_be_focused()


@pytest.mark.req("REQ-UX-13")
def test_every_step_of_a_lineage_plays(page: Page) -> None:
    page.goto("/made")
    page.get_by_role("link", name=STEM).first.click()
    tree = page.locator("#lineage .tree")
    plays = tree.get_by_role("button", name=re.compile("^Play "))
    expect(plays).to_have_count(3)  # this sound, the stem it was cut from, the song
    plays.nth(2).click()
    expect(player(page).get_by_role("link", name="The Made-Ups - Demo song.wav")).to_be_visible()
    tree.get_by_role("link", name="The drums of The Made-Ups - Demo song.wav").click()
    expect(page.get_by_role("heading", level=1)).to_have_text(
        "The drums of The Made-Ups - Demo song.wav"
    )
    made = page.get_by_role("list", name="Sounds mph made from it")
    expect(made.get_by_role("link", name=STEM)).to_be_visible()


@pytest.mark.req("REQ-APP-11")
def test_the_components_selection_is_made_up_and_keeps_nothing(page: Page) -> None:
    page.goto("/components")
    made_up = page.locator("#c-selection")
    expect(made_up.get_by_role("link")).to_have_text(["made-up kick.wav", "made-up loop.wav"])
    kick = page.get_by_role("button", name="made-up kick.wav in the selection")
    expect(kick).to_have_attribute("aria-pressed", "true")
    kick.click()
    expect(made_up.get_by_role("link")).to_have_text(["made-up loop.wav"])
    assert page.evaluate("() => localStorage.getItem('booth.selection')") is None
    page.goto("/sounds")
    expect(chosen(page)).to_have_count(0)
