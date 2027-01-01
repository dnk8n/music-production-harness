"""Booth's journeys, end to end (spec/components/companion-app.md, REQ-APP-22):
each test follows its journey's steps in order, in a real browser, against
Booth serving the demo library. A journey changes in the spec first, and
its test changes with it."""

from __future__ import annotations

import re
import threading
import zipfile
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from mph import m3u
from mph.app.demo_release import PULL
from mph.bench import ratings
from tests.app import browser
from tests.app.browser import Console
from tests.app.conftest import Served

pytestmark = [pytest.mark.browser, pytest.mark.e2e]


def address(page: Page) -> str:
    """The view's address, as Booth's own links write it."""
    return re.sub(r"^https?://[^/]+", "", page.url)


def tab(page: Page, take: str) -> Locator:
    return page.get_by_role("list", name="Takes").get_by_role(
        "link", name=re.compile(rf"^{take}\b")
    )


def playing(page: Page) -> dict[str, object]:
    state: dict[str, object] = page.evaluate(
        """() => { const a = document.querySelector('[data-audio]');
                   return {paused: a.paused, src: a.getAttribute('src') || '',
                           time: a.currentTime, volume: a.volume}; }"""
    )
    return state


def choose(form: Locator, label: str) -> None:
    form.locator("label").filter(has_text=re.compile(rf"^\s*{re.escape(label)}\s*$")).click()


@pytest.mark.req("REQ-UX-02")
@pytest.mark.req("REQ-APP-05")
@pytest.mark.req("REQ-APP-06")
def test_find_a_benchmark(page: Page) -> None:
    # 1. Projects lists every project with how its takes stand; benchmarks
    #    only another branch rendered come last.
    page.goto("/projects")
    expect(page).to_have_title("Projects · Booth")
    cards = page.locator("#main .card")
    expect(cards.get_by_role("heading")).to_have_text(["Demo drums", "Demo track"])
    expect(cards.first).to_contain_text("3 benchmarks · 1 benchmark idea")
    expect(cards.first).to_contain_text("1 resolved, 1 unresolved, 3 to rate")
    last = page.get_by_role("heading", level=2).last
    expect(last).to_have_text("Not in this checkout")
    expect(page.get_by_role("region", name="Project ideas")).to_contain_text("Demo breaks")
    # 2. A project shows its benchmarks with badges; a track's blocks in bar order.
    page.get_by_role("link", name="Demo track").click()
    expect(page).to_have_title("Demo track · Booth")
    expect(page.locator("#main .row h2")).to_have_text(
        [
            "BM-DEMOT-05 Demo track, the whole track",
            "BM-DEMOT-01 Demo track, bars 1-8: the intro",
            "BM-DEMOT-02 Demo track, bars 9-16: the drop",
        ]
    )
    expect(page.locator("#main .row .meta")).to_have_text(["Bars 1 to 8", "Bars 9 to 16"])
    page.go_back()
    expect(page).to_have_title("Projects · Booth")
    page.get_by_role("link", name="Demo drums").click()
    row = page.locator("#main .row").filter(has_text="BM-DEMO-01")
    expect(row).to_contain_text("3 of 4 takes rendered")
    expect(row).to_contain_text("1 take fail measurements")
    # 3. Choosing a benchmark opens it, and the breadcrumbs lead back.
    row.get_by_role("link").click()
    expect(page).to_have_title("BM-DEMO-01 Four on the floor · Booth")
    expect(page.get_by_role("main")).to_be_focused()
    crumbs = page.get_by_role("navigation", name="Breadcrumbs")
    expect(crumbs.get_by_role("link")).to_have_text(["Projects", "Demo drums"])
    crumbs.get_by_role("link", name="Demo drums").click()
    expect(page).to_have_title("Demo drums · Booth")
    # 4. Typing an id into the search box and pressing Enter opens it.
    page.keyboard.press("/")
    page.keyboard.type("bm-demo-02")
    page.keyboard.press("Enter")
    expect(page).to_have_title("BM-DEMO-02 Shuffled garage hats · Booth")
    assert address(page) == "/benchmarks/BM-DEMO-02"
    page.go_back()
    expect(page).to_have_title("Demo drums · Booth")
    page.go_forward()
    expect(page).to_have_title("BM-DEMO-02 Shuffled garage hats · Booth")


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-FBK-01")
@pytest.mark.req("REQ-APP-08")
def test_compare_takes(page: Page, served: Served) -> None:
    # 1. Title, id, what to hear; a tab per take with its stars and standing;
    #    every take's measurements side by side.
    page.goto("/benchmarks/BM-DEMO-01")
    expect(page.get_by_role("heading", level=1)).to_have_text("BM-DEMO-01 Four on the floor")
    expect(page.get_by_text("Hear:")).to_be_visible()
    expect(page.get_by_role("list", name="Takes").get_by_role("link")).to_have_count(4)
    expect(tab(page, "renoise").get_by_role("img")).to_have_accessible_name("4 stars of 5")
    expect(tab(page, "fresh-take")).to_contain_text("not rendered")
    table = page.get_by_role("table")
    expect(table.get_by_role("columnheader")).to_have_text(
        ["Measurement", "Limit", "renoise", "supercollider", "synth-kit"]
    )
    timing = table.get_by_role("row").filter(has_text="timing")
    expect(timing).to_contain_text("7.9 fail")
    # 2. Playing a take plays it from the top, at matched loudness.
    page.get_by_role("button", name="Play renoise").click()
    expect(page.get_by_role("button", name="Pause")).to_be_visible()
    renoise = playing(page)
    assert renoise["src"] == tab(page, "renoise").get_attribute("data-src")
    matched = float(tab(page, "renoise").get_attribute("data-matched") or 0)
    assert 0 < matched < 1 and renoise["volume"] == pytest.approx(matched, abs=0.001)
    # 3. Choosing another take while one plays switches to it from the top,
    #    and the address names the take.
    tab(page, "supercollider").click()
    expect(page).to_have_url(re.compile(r"/benchmarks/BM-DEMO-01\?take=supercollider$"))
    expect(page.get_by_role("heading", level=3).first).to_contain_text("supercollider")
    switched = playing(page)
    assert switched["src"] == tab(page, "supercollider").get_attribute("data-src")
    assert not switched["paused"]
    # ... or at the same moment when "Keep the playhead" is on.
    page.get_by_label("Keep the playhead").check()
    page.wait_for_function("() => document.querySelector('[data-audio]').currentTime > 1")
    tab(page, "renoise").click()
    expect(page).to_have_url(re.compile(r"\?take=renoise$"))
    page.wait_for_function(
        "src => { const a = document.querySelector('[data-audio]');"
        " return a.getAttribute('src') === src && a.currentTime > 1; }",
        arg=renoise["src"],
    )
    # Paused, the chosen take waits at the moment, and Space on its tab plays
    # it from there.
    bar = page.get_by_role("region", name="Player")
    bar.get_by_role("button", name="Pause").click()
    moment = float(str(playing(page)["time"]))
    tab(page, "supercollider").click()
    expect(page).to_have_url(re.compile(r"\?take=supercollider$"))
    expect(bar.get_by_role("link", name=re.compile(r"· supercollider$"))).to_be_visible()
    expect(bar.get_by_role("button", name="Play")).to_be_visible()
    expect(bar.locator("[data-time]")).to_have_text(f"{int(moment) // 60}:{int(moment) % 60:02d}")
    expect(tab(page, "supercollider")).to_be_focused()
    page.keyboard.press(" ")
    page.wait_for_function(
        "([src, at]) => { const a = document.querySelector('[data-audio]');"
        " return a.getAttribute('src') === src && !a.paused && a.currentTime >= at; }",
        arg=[switched["src"], moment],
    )
    tab(page, "renoise").click()
    expect(page).to_have_url(re.compile(r"\?take=renoise$"))
    # 4. The chosen take shows its sounds, where it was made, its buttons, its
    #    rating form and its ratings so far.
    panel = page.get_by_role("region", name=re.compile(r"^renoise"))
    expect(panel).to_contain_text("from 5eed0dd on main")
    expect(panel.get_by_role("button", name="Open renoise in Renoise")).to_be_visible()
    expect(panel.get_by_role("form", name="Rate renoise")).to_be_visible()
    expect(panel.get_by_text("Your ratings so far (1)")).to_be_visible()
    hear_its_sounds(page, served, panel)
    render_its_stems(page)


def hear_its_sounds(page: Page, served: Served, panel: Locator) -> None:
    """REQ-UX-03's steps 4 and 5 for the renoise take's sounds: each plays alone
    and as its part, and one that isn't on disk is off and says so."""
    panel.get_by_text("Sounds used (4)").click()
    sounds = panel.get_by_role("region", name="Sounds used in renoise")
    expect(sounds.get_by_role("rowheader")).to_have_text(["kick", "clap", "chh", "ohh"])
    sounds.get_by_role("button", name="Play the kick part of renoise").click()
    assert "/stems/kick.wav" in str(playing(page)["src"])
    # A sound on its own is the one the take played: a plug-in's hit, as its
    # render kept it.
    sounds.get_by_role("button", name="Play the ohh sound on its own").click()
    assert str(playing(page)["src"]).endswith("/sounds/ohh.wav")
    # A part that isn't on disk is off, tied to the note that says so, and
    # coming back to Booth turns it on once it is there.
    clap = served.render_file("BM-DEMO-01", "renoise", "stems/clap.wav")
    made = clap.read_bytes()
    clap.unlink()
    page.reload()
    off = sounds.get_by_role("button", name="The clap part of renoise isn't on disk now")
    said = "A part isn't on disk now."
    expect(off).to_have_attribute("aria-disabled", "true")
    expect(off).to_have_accessible_description(said)
    off.evaluate("button => button.scrollIntoView({block: 'center'})")  # clear of the player
    off.click(force=True)  # aria-disabled, so it can still be found, and says why
    expect(page.get_by_role("status")).to_have_text(said)
    assert playing(page)["src"] == ""  # it played nothing
    expect(panel.get_by_role("button", name="Render stems again")).to_be_visible()
    clap.write_bytes(made)
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(sounds.get_by_role("button", name="Play the clap part of renoise")).to_be_visible()
    expect(panel.get_by_text("isn't on disk now")).to_have_count(0)


def render_its_stems(page: Page) -> None:
    """REQ-UX-03's step 6: a trial is its master alone until its stems are rendered."""
    page.goto("/benchmarks/BM-DEMO-02?take=supercollider")
    panel = page.get_by_role("region", name=re.compile(r"^supercollider"))
    sounds = panel.get_by_role("region", name="Sounds used in supercollider")  # still open
    expect(sounds.get_by_role("button", name="Play the kick sound on its own")).to_be_visible()
    expect(sounds.get_by_role("button", name=re.compile("part"))).to_have_count(0)
    expect(panel.get_by_text("This is a trial: its master alone.")).to_be_visible()
    panel.get_by_role("button", name="Render stems").click()
    done = "The stems of BM-DEMO-02, supercollider are rendered"
    expect(page.get_by_role("status")).to_have_text(done)
    sounds.get_by_role("button", name="Play the kick part of supercollider").click()
    assert "/stems/kick.wav" in str(playing(page)["src"])
    expect(panel.get_by_role("button", name=re.compile("Render stems"))).to_have_count(0)


@pytest.mark.req("REQ-UX-04")
@pytest.mark.req("REQ-APP-12")
@pytest.mark.req("REQ-APP-13")
def test_rate_a_take(page: Page, console: Console) -> None:
    page.goto("/benchmarks/BM-DEMO-01?take=synth-kit")
    page.get_by_role("button", name="Play synth-kit").click()
    form = page.get_by_role("form", name="Rate synth-kit")
    # 1. Stars and a status, and the form says what the choice means.
    choose(form, "2 stars")
    choose(form, "Unresolved")
    expect(form.locator(".meaning")).to_have_text(ratings.meaning(2, ratings.UNRESOLVED))
    # 2. Notes take free text, and "+ time" adds the playhead's time.
    notes = form.get_by_label("What you heard")
    notes.fill("The clap drags.")
    form.get_by_role("button", name="+ time").click()
    expect(notes).to_have_value(re.compile(r"^The clap drags\. 0:0\d $"))
    # 3. Saving shows the new rating on the tab and at the top of the ratings,
    #    with a message; the page stays where it was and the take keeps playing.
    form.scroll_into_view_if_needed()
    before = page.evaluate("window.scrollY")
    with page.expect_response(re.compile(r"/ratings$")) as answer:
        form.get_by_role("button", name="Save rating for synth-kit").click()
    assert answer.value.status == 200
    expect(page.get_by_role("status")).to_have_text(
        "Saved your rating for BM-DEMO-01 synth-kit: 2 stars, unresolved."
    )
    expect(tab(page, "synth-kit").get_by_role("img")).to_have_accessible_name("2 stars of 5")
    history = page.get_by_text("Your ratings so far (1)")
    history.click()
    expect(page.locator("details.history li").first).to_contain_text("The clap drags.")
    expect(form.get_by_text("Saved.")).to_be_visible()
    assert page.evaluate("window.scrollY") == pytest.approx(before, abs=1)
    state = playing(page)
    assert not state["paused"] and "BM-DEMO-01" in str(state["src"])
    # A save that fails says why, next to the form, and keeps what was entered:
    # here the take was rendered again in another window since the page was shown.
    console.allow(r"^422 for .*/ratings$")
    console.allow(r"status of 422 \(Unprocessable (Content|Entity)\)$")
    choose(form, "4 stars")
    notes.fill("Better now.")
    form.locator("input[name=score_hash]").evaluate("box => { box.value = '0000000000000000'; }")
    with page.expect_response(re.compile(r"/ratings$")) as failed:
        form.get_by_role("button", name="Save rating for synth-kit").click()
    assert failed.value.status == 422
    expect(form.get_by_role("alert")).to_contain_text("render it again")
    expect(page.get_by_role("status")).to_contain_text("Not saved:")
    expect(notes).to_have_value("Better now.")
    expect(form.get_by_label("4 stars")).to_be_checked()
    page.goto("/benchmarks/BM-DEMO-01?take=supercollider")
    form = page.get_by_role("form", name="Rate supercollider")
    choose(form, "0 stars")
    expect(form.locator(".meaning")).to_have_text(ratings.CLEARS)
    # 4. 0 stars and no status clears the take's own rating.
    with page.expect_response(re.compile(r"/ratings$")):
        form.get_by_role("button", name="Save rating for supercollider").click()
    expect(page.get_by_role("status")).to_have_text(
        "Cleared your own rating for BM-DEMO-01 supercollider."
    )
    # ... and with nothing to clear, the form says there's nothing to save.
    expect(form.locator(".meaning")).to_have_text(ratings.meaning(0, None))
    expect(form.get_by_role("button", name="Save rating for supercollider")).to_have_attribute(
        "aria-disabled", "true"
    )


@pytest.mark.req("REQ-UX-05")
def test_rate_every_take_at_once(page: Page) -> None:
    page.goto("/benchmarks/BM-DEMO-01")
    whole = page.get_by_role("form", name="Rate every take")
    # 1. One rating for every take rendered now.
    choose(whole, "3 stars")
    with page.expect_response(re.compile(r"/ratings$")):
        whole.get_by_role("button", name="Save rating for every take (3)").click()
    expect(page.get_by_role("status")).to_have_text(
        "Saved your rating for every take of BM-DEMO-01: 3 stars, resolved."
    )
    # 2. A take rated on its own keeps its own rating, and the page says
    #    which takes each rating covers.
    expect(tab(page, "renoise").get_by_role("img")).to_have_accessible_name("4 stars of 5")
    expect(tab(page, "synth-kit").get_by_role("img")).to_have_accessible_name("3 stars of 5")
    page.get_by_text("Ratings for every take (1)").click()
    expect(page.locator("section.whole details li")).to_contain_text(
        "for renoise, supercollider and synth-kit"
    )


@pytest.mark.req("REQ-UX-06")
def test_follow_a_link_to_a_take(page: Page, console: Console) -> None:
    # 1. A link to a take opens it, with its rating form ready.
    page.goto("/benchmarks/BM-DEMO-01?take=supercollider")
    expect(tab(page, "supercollider")).to_have_attribute("aria-current", "page")
    form = page.get_by_role("form", name="Rate supercollider")
    expect(form).to_be_visible()
    form.get_by_label("2 stars").focus()
    expect(form.get_by_label("2 stars")).to_be_checked()
    # 2. A benchmark or take that doesn't exist gets a page that says so and
    #    links where it can; a take only another branch rendered shows as the
    #    query channel lists it.
    page.goto("/benchmarks/BM-DEMO-01?take=gone")
    expect(page.get_by_role("alert")).to_have_text(
        "BM-DEMO-01 has no take called gone, so this shows renoise."
    )
    console.allow(r"^404 for .*/benchmarks/BM-DEMO-99$")
    console.allow(r"status of 404 \(Not Found\)$")
    page.goto("/benchmarks/BM-DEMO-99")
    expect(page.get_by_role("heading", level=1)).to_have_text("No such benchmark")
    page.get_by_role("main").get_by_role("link", name="Projects").click()
    expect(page).to_have_title("Projects · Booth")
    page.goto("/benchmarks/BM-DEMOX-01")
    expect(page.get_by_text("isn't in this checkout")).to_be_visible()


@pytest.mark.req("REQ-UX-09")
@pytest.mark.req("REQ-APP-13")
def test_open_a_take_in_renoise(page: Page, served: Served) -> None:
    # 1. A take whose render saved a Renoise song shows "Open in Renoise".
    page.goto("/benchmarks/BM-DEMO-01")
    expect(tab(page, "supercollider")).to_be_visible()
    button = page.get_by_role("button", name="Open renoise in Renoise")
    # 2. Pressing it opens that song in Renoise and says so.
    with page.expect_response(re.compile(r"/renoise$")):
        button.click()
    expect(page.get_by_role("status")).to_have_text("Opening BM-DEMO-01.xrns in Renoise.")
    opened = served.library.runner.calls
    assert len(opened) == 1 and opened[0][:2] == ("open", "-a")
    assert opened[0][2].endswith("Renoise.app") and opened[0][3].endswith("BM-DEMO-01.xrns")
    page.goto("/benchmarks/BM-DEMO-01?take=supercollider")
    expect(page.get_by_role("button", name=re.compile("in Renoise"))).to_have_count(0)


# --- finalize a track, a step at a time ---------------------------------------------------

SOON = 15_000  # ms: long work answers once a second


def field(page: Page, name: str) -> Locator:
    return page.get_by_label(name, exact=True)


def beside(page: Page, name: str) -> Locator:
    """A field with what is said beside it."""
    return page.locator(".field").filter(has=field(page, name))


def press(where: Page | Locator, name: str) -> None:
    where.get_by_role("button", name=name, exact=True).click()


def looked_over(page: Page) -> None:
    """Steps 1 to 3."""
    # 1. "Finalize" is beside "Save a copy" on a mastered take; a block of a track has it
    #    for its whole track.
    page.goto("/benchmarks/BM-DEMOT-01?take=renoise")
    page.get_by_role("link", name="Finalize", exact=True).click()
    expect(page).to_have_title("Finalize Demo track, the whole track · Booth")
    # 2. It opens a form at an address of its own, filled in, and each field says where its
    #    value comes from.
    assert address(page) == "/benchmarks/BM-DEMOT-05/finalize?take=renoise"
    expect(field(page, "Title")).to_have_value("Demo track, the whole track")
    page.get_by_text("More", exact=True).click()
    expect(field(page, "Label")).to_have_value("Demo Records")
    for name, where in (
        ("Title", "from its score"),
        ("Genre", "in its project"),
        ("Artist", "in your config"),
        ("Label", "as in your last release"),
    ):
        expect(beside(page, name)).to_contain_text(where)
    # 3. "On a DJ's player" holds what a CDJ shows.
    player = page.get_by_role("region", name=re.compile("^On a DJ.s player$"))
    for name in ("Title", "Mix", "Artist", "Genre", "Key", "Tempo (BPM)", "Year"):
        expect(player.get_by_label(name, exact=True)).to_be_visible()
    field(page, "Title").fill("Night rain")
    field(page, "Key").select_option("A minor")


def covered(page: Page) -> None:
    """Step 4: "Cover" asks for one of three. Covers are drawn six at a time and shown as
    they are done, and one is picked."""
    status = page.get_by_role("status")
    kinds = page.get_by_role("radiogroup", name="Where it comes from").get_by_role("radio")
    expect(kinds).to_have_count(3)
    page.get_by_label("Draw one from the track, with Setart").check()
    expect(page.get_by_text("The first time, this fetches Setart from")).to_be_visible()
    press(page, "Draw six covers")
    expect(status).to_have_text("The covers are drawn.", timeout=SOON)
    small = page.get_by_role("radiogroup", name="Pick a cover").get_by_role("radio")
    expect(small).to_have_count(6)
    press(page, "Draw six more")
    expect(small).to_have_count(12, timeout=SOON)
    expect(status).to_have_text("The covers are drawn.", timeout=SOON)
    field(page, "Cover 7").check()


def written(page: Page) -> str:
    """Steps 5 to 7. Returns the text for its page as it is left."""
    # 5. "On Bandcamp" holds mph's text, to change or to go back to, its tags and credits.
    page.get_by_label("Tags").fill("house, demo")
    page.get_by_label("Credits").fill("Mastered by nobody")
    text = field(page, "Description")
    expect(text).to_have_value(re.compile('Kick: "demo kick" from Demo Kit'))
    mine = text.input_value() + "\nThank you for listening."
    text.fill(mine)
    press(page, "Save for later")
    expect(page.get_by_role("status")).to_have_text("Saved.")
    page.get_by_role("button", name="Go back to mph").click()
    expect(text).not_to_have_value(re.compile("Thank you"))
    text.fill(mine)
    # 6. "What to export" says which version.
    expect(page.get_by_role("radio", name=re.compile("^mph.s own render"))).to_be_checked()
    # 7. "What goes into the bundle" has a row for everything that the release can hold. What
    #    is private starts excluded, and so do the stems.
    table = page.get_by_role("table", name="What goes into the bundle")
    for group, count in (
        ("The track", "4 of 4"),
        ("What made it", "4 of 5"),
        ("Stems", "0 of 4"),
        ("Recordings", "0 of 4"),
    ):
        summary = table.locator("summary").filter(has_text=re.compile(f"^{group}"))
        expect(summary).to_contain_text(f"{count} in the bundle")
    row = table.get_by_role("row", name=re.compile("^demo hat open, 0 to 0.2 s from Demo Kit"))
    expect(row).to_contain_text("plays Open hats (ohh) · own recording")
    press(page, "All but private: Stems")
    expect(page.get_by_role("status")).to_have_text(re.compile("^Stems 1 of 4 in the bundle"))
    page.get_by_role("radio", name="In the bundle: the stem of Open hats (ohh)").check()
    #    Something private goes in on the user's word alone.
    allow = page.locator("[data-allow]")
    expect(allow).to_contain_text("These are private, and you are putting them in:")
    expect(allow.get_by_role("listitem").filter(visible=True)).to_have_text(
        ["the stem of Open hats (ohh)"]
    )
    # 8. "Save it in" says into which folder.
    press(page, "Choose: Save it in")
    expect(field(page, "Save it in")).to_have_value("~/Music")
    return mine


def finalized(page: Page, served: Served) -> None:
    """Step 8: a field that can't be used is named beside it, and nothing starts. While it
    runs the page says what mph is doing, also after it is closed and opened again."""
    field(page, "Save it in").fill("Music")
    press(page, "Finalize")
    expect(field(page, "Save it in")).to_be_focused()
    expect(beside(page, "Save it in")).to_contain_text("Write a whole path")
    field(page, "Save it in").fill("~/Music")
    allowed = page.get_by_role("checkbox", name=re.compile("^I am allowed to pass on"))
    press(page, "Finalize")
    expect(allowed).to_be_focused()
    expect(page.get_by_role("alert")).to_contain_text("Say that you may pass on what is private")
    allowed.check()
    tools, go = served.library.runner.tools, threading.Semaphore(0)
    assert tools is not None
    tools.pace = lambda: go.acquire(timeout=20)
    press(page, "Finalize")
    expect(page.get_by_text("Making the release…")).to_be_visible()
    page.goto("/projects")
    page.go_back()
    expect(page.get_by_role("link", name="It is being finalized now")).to_be_visible()
    go.release(100)
    expect(page.get_by_role("status")).to_have_text(
        "Finalized: Night rain (Club master).zip", timeout=SOON
    )


@pytest.mark.req("REQ-UX-18")
@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-REL-01")
@pytest.mark.req("REQ-REL-05")
@pytest.mark.req("REQ-REL-07")
@pytest.mark.req("REQ-REL-11")
@pytest.mark.req("REQ-REL-12")
@pytest.mark.req("REQ-REL-13")
def test_finalize_a_track(page: Page, served: Served) -> None:
    looked_over(page)
    covered(page)
    mine = written(page)
    finalized(page, served)
    # 9. It says where the zip is and what a player would refuse, has the texts to copy and the
    #    pull request to Setart, and lists what isn't in the bundle with where that is.
    done, status = page.get_by_role("region", name="The finished track"), page.get_by_role("status")
    expect(done).to_contain_text("Night rain (Club master).zip is in ~/Music")
    expect(done).to_contain_text(re.compile("In it because you said, on .*: the stem of Open hats"))
    expect(done).to_contain_text("4 recordings, 2 stems and 1 song. This list is for you alone")
    expect(done).to_contain_text("Every CDJ since the first CDJ-2000 can play it.")
    expect(done.get_by_role("link", name=PULL)).to_be_visible()
    browser.may_copy(page, served.url)
    for name, words in (
        ("Description", mine),
        ("Tags", "house, demo"),
        ("Credits", "Mastered by nobody"),
    ):
        done.get_by_role("button", name=f"Copy: {name}").click()
        expect(status).to_have_text(f"Copied: {name}")
        assert browser.copied(page) == words
    press(page, "Show in Finder")
    expect(status).to_have_text("Showing Night rain (Club master).zip in the Finder.")
    left_out = done.get_by_role("table", name="Excluded from the bundle")
    expect(left_out.get_by_role("row")).to_have_count(1 + 3 + 7)  # with its heads and its groups
    for name in ("Copy: where demo clap from Demo Kit is", "Show in Finder: Kick"):
        expect(left_out.get_by_role("button", name=name)).to_be_visible()
    playlist = done.get_by_role("link", name="Download the playlist").get_attribute("href") or ""
    listed = m3u.files(page.request.get(playlist).text())
    assert len(listed) == 6 and all(Path(file).is_file() for file in listed)
    made = served.library.home / "Music" / "Night rain (Club master).zip"
    with zipfile.ZipFile(made) as packed:
        inside = {name.partition("/")[2] for name in packed.namelist()}
        assert packed.read("Night rain (Club master)/Bandcamp.md").decode().strip() == mine
    assert {"Night rain (Club master).aiff", "Bandcamp.md", "Cover.jpg", "README.md"} <= inside
    assert {name for name in inside if name.startswith("stems/")} == {
        "stems/chh.wav",
        "stems/ohh.wav",
    }
    assert not {name for name in inside if name.startswith("samples/")}


# --- the sound views (REQ-UX-11 to REQ-UX-14) -------------------------------------------

STEM = "0 to 0.484 s of the drums of The Made-Ups - Demo song.wav"
CUT = "0 to 0.2 s of demo hat open.wav"


def found_list(page: Page, name: str = "Sounds found") -> Locator:
    return page.get_by_role("list", name=name).get_by_role("listitem")


def more_sounds(served: Served, count: int) -> None:
    """Sounds the catalogue lists with no file behind them, as a big library has."""
    with served.library.lib.connect() as conn, conn:
        for n in range(count):
            digest = f"{n + 1:064x}"
            conn.execute(
                "INSERT INTO asset (hash, bytes, origin) VALUES (?, 1, 'source')", (digest,)
            )
            conn.execute(
                "INSERT INTO source_file (source_id, rel_path, size, mtime_ns, asset_hash, scan_id)"
                " VALUES ('demo', ?, 1, 0, ?, 1)",
                (f"Extras/extra {n:02d}.wav", digest),
            )


@pytest.mark.req("REQ-UX-11")
@pytest.mark.req("REQ-APP-13")
def test_search_the_catalogue(page: Page, served: Served) -> None:
    # 1. On Sounds, Dean searches by words and filters, and the address holds the
    #    search. With nothing asked, it lists every sound by its folder and name. A
    #    filter that can't be read is named beside its field, which keeps what was
    #    typed, and nothing is searched.
    page.goto("/projects")
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Sounds").click()
    expect(page).to_have_title("Sounds · Booth")
    expect(page.locator("#sounds-count")).to_have_text(
        "10 sounds in the catalogue. Every sound, by its folder and name."
    )
    expect(found_list(page).first).to_contain_text("rain on a tin roof.wav")
    form = page.get_by_role("search", name="Sounds")
    form.get_by_role("searchbox", name="Words").fill("demo")
    form.get_by_role("combobox", name="Role").select_option("bass")
    form.get_by_role("textbox", name="Tempo (BPM)").fill("124")
    form.get_by_role("button", name="Search").click()
    expect(page.locator("#sounds-count")).to_have_text("1 sound matches.")
    assert address(page) == "/sounds?q=demo&role=bass&bpm=124"
    expect(found_list(page)).to_have_count(1)
    key = form.get_by_role("textbox", name="Key")
    key.fill("purple")
    form.get_by_role("button", name="Search").click()
    expect(page.locator("#main .problem")).to_have_text("Not searched: check Key.")
    expect(key).to_have_value("purple")
    expect(key).to_have_accessible_description(re.compile("“purple” isn't a key."))
    expect(page.get_by_role("list", name="Sounds found")).to_have_count(0)
    # 2. Each hit shows its name, pack, labels, why it matched and a play button; ↑
    #    and ↓ move through the hits, and Space plays the one marked. A hit whose
    #    file isn't where the catalogue last saw it says so, its play button off,
    #    with the scan that finds it again.
    page.get_by_role("link", name="Show every sound").click()
    expect(page.locator("#sounds-count")).to_contain_text("10 sounds in the catalogue.")
    form.get_by_role("searchbox", name="Words").fill("demo 124")
    form.get_by_role("button", name="Search").click()
    groove = found_list(page).filter(has_text="demo groove 124.wav")
    expect(groove).to_contain_text("Demo Loops / Drums")
    expect(groove.locator(".label")).to_have_text(
        ["drums", "124 BPM", "loop", "1.94 s", "-15.8 LUFS"]
    )
    expect(groove).to_contain_text("Why: “demo” and “124” in its name")
    page.get_by_role("heading", level=1).click()
    page.keyboard.press("ArrowDown")
    page.keyboard.press(" ")
    first = found_list(page).first.get_by_role("link").first
    expect(page.get_by_role("region", name="Player").get_by_role("link")).to_have_text(
        first.inner_text()
    )
    page.get_by_role("link", name="Show every sound").click()
    shaker = found_list(page).filter(has_text="demo shaker.wav")
    off = shaker.get_by_role("button", name="Play demo shaker.wav")
    expect(off).to_have_attribute("aria-disabled", "true")
    expect(shaker).to_contain_text("If it moved, scan the library again: mph catalogue scan")
    # 3. Long results come in pages.
    more_sounds(served, 45)
    page.reload()
    pages = page.get_by_role("navigation", name="Pages").first
    expect(pages).to_contain_text("Page 1 of 2: 1 to 50 of 55")
    pages.get_by_role("link", name="Next page").click()
    expect(found_list(page)).to_have_count(5)
    assert address(page) == "/sounds?page=2"
    # 4. With no catalogue yet, Sounds says to run `mph catalogue scan`.
    with served.library.lib.connect() as conn, conn:
        conn.execute("DELETE FROM source_file")
    page.goto("/sounds")
    expect(page.locator("#main .empty").first).to_contain_text(
        "The catalogue has no sounds yet. Scan your sample folders to fill it: mph catalogue scan"
    )


@pytest.mark.req("REQ-UX-12")
def test_layer_a_selection(page: Page) -> None:
    # 1. Dean adds hits to the selection, with + or `a`. It shows beside the list on
    #    Sounds, on a sound's page and on Made by mph, and outlasts a reload. A
    #    sound's + is pressed while it is in the selection, and pressing it again
    #    takes it out.
    page.goto("/sounds")
    chosen = page.get_by_role("list", name="Sounds in the selection").get_by_role("link")
    kick = page.get_by_role("button", name="demo kick.wav in the selection")
    kick.click()
    expect(kick).to_have_attribute("aria-pressed", "true")
    clap = found_list(page).filter(has_text="demo clap.wav")
    clap.get_by_role("button", name="Play demo clap.wav").focus()
    page.keyboard.press("a")
    expect(chosen).to_have_text(["demo kick.wav", "demo clap.wav"])
    page.reload()
    expect(chosen).to_have_text(["demo kick.wav", "demo clap.wav"])
    page.get_by_role("link", name="demo kick.wav").first.click()
    expect(page.get_by_role("heading", level=1)).to_have_text("demo kick.wav")
    expect(chosen).to_have_text(["demo kick.wav", "demo clap.wav"])
    crumbs = page.get_by_role("navigation", name="Breadcrumbs")
    crumbs.get_by_role("link", name="Sounds").click()
    page.get_by_role("link", name="Made by mph").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Made by mph")
    expect(chosen).to_have_text(["demo kick.wav", "demo clap.wav"])
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Sounds").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Sounds")
    page.get_by_role("button", name="demo clap.wav in the selection").click()
    expect(chosen).to_have_text(["demo kick.wav"])
    page.get_by_role("button", name="demo bass 124 Am.wav in the selection").click()
    expect(chosen).to_have_text(["demo kick.wav", "demo bass 124 Am.wav"])
    # 2. "Play in order" plays them one after another. "Play together" starts them
    #    at once from a common start, each at its own level, looping if asked. The
    #    player bar says what plays, and its button pauses and plays them all.
    chosen_region = page.get_by_role("region", name="Selection")
    bar = page.get_by_role("region", name="Player")
    chosen_region.get_by_role("button", name="Play in order").click()
    expect(bar).to_contain_text("demo kick.wav (1 of 2)")
    expect(bar).to_contain_text("demo bass 124 Am.wav (2 of 2)")
    chosen_region.get_by_role("slider", name="Level of demo bass 124 Am.wav").fill("0.6")
    chosen_region.get_by_role("checkbox", name="Loop").check()
    chosen_region.get_by_role("button", name="Play together").click()
    expect(bar).to_contain_text("2 sounds together, looping")
    expect(bar.get_by_role("button", name="Pause")).to_be_enabled()
    bar.get_by_role("button", name="Pause").click()
    expect(bar.get_by_role("button", name="Play")).to_be_visible()
    bar.get_by_role("button", name="Play").click()
    expect(bar.get_by_role("button", name="Pause")).to_be_visible()
    # 3. Stop stops them all, and Clear empties the selection.
    chosen_region.get_by_role("button", name="Stop").click()
    expect(bar.get_by_text("Nothing playing")).to_be_visible()
    chosen_region.get_by_role("button", name="Clear").click()
    expect(chosen).to_have_count(0)
    expect(page.get_by_role("button", name="demo kick.wav in the selection")).to_have_attribute(
        "aria-pressed", "false"
    )


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-CAT-09")
def test_trace_a_sound(page: Page) -> None:
    # 1. A sound's page shows its files, its labels and where each came from, its
    #    analysis, what the file says about itself, licence and stashes, and the
    #    renders that used it, linking to their takes: a row for each take, newest
    #    first, with how many of its renders used the sound.
    page.goto("/sounds?q=kick")
    page.get_by_role("link", name="demo kick.wav").click()
    expect(page).to_have_title("demo kick.wav · Booth")
    files = page.get_by_role("region", name="Files", exact=True)
    expect(files).to_contain_text("Demo Kit/demo kick.wav")
    labels = page.get_by_role("region", name="Labels", exact=True)
    expect(labels.get_by_role("row", name=re.compile("^Role kick its folders"))).to_be_visible()
    expect(page.get_by_role("region", name="Licence", exact=True)).to_contain_text(
        "free to share your own recording"
    )
    takes = page.get_by_role("region", name="Takes that played it", exact=True)
    expect(takes).to_contain_text("4 renders of 4 takes played it.")
    expect(takes.get_by_role("row").nth(1)).to_contain_text("BM-DEMOX-01 renoise")
    takes.get_by_role("link", name="BM-DEMO-01 renoise").click()
    expect(page).to_have_title("BM-DEMO-01 Four on the floor · Booth")
    page.go_back()
    expect(page).to_have_title("demo kick.wav · Booth")
    page.goto("/sounds?q=bass")
    page.get_by_role("link", name="demo bass 124 Am.wav").click()
    inside = page.get_by_role("region", name="What the file says about itself", exact=True)
    expect(inside).to_contain_text("ACID: loop, 4 beats in 4/4 at 124 BPM")
    expect(page.get_by_role("region", name="Analysis", exact=True)).to_contain_text("-12.7 LUFS")
    # 2. Its lineage tree has a play button on every step back to the source, and
    #    the sounds mph made from it are listed below it.
    page.goto("/made")
    page.get_by_role("link", name=STEM).first.click()
    expect(page.locator("#main .meta")).to_contain_text("kept in demo-picks")
    tree = page.locator("#lineage .tree")
    expect(tree.get_by_role("button", name=re.compile("^Play "))).to_have_count(3)
    expect(tree).to_contain_text("trim(start=0, end=0.484)")
    expect(tree).to_contain_text("stems(model=htdemucs_ft, part=drums)")
    tree.get_by_role("button", name="Play The Made-Ups - Demo song.wav").click()
    expect(page.get_by_role("region", name="Player").get_by_role("link")).to_have_text(
        "The Made-Ups - Demo song.wav"
    )
    tree.get_by_role("link", name="The drums of The Made-Ups - Demo song.wav").click()
    made = page.get_by_role("list", name="Sounds mph made from it")
    expect(made.get_by_role("link", name=STEM)).to_be_visible()
    # 3. A sound that isn't on disk says so, its play button off, with the command
    #    that makes it again: a scan for a sample that moved, a refresh for a sound
    #    mph downloaded or made.
    page.goto("/made")
    page.get_by_role("link", name="The vocals of The Made-Ups - Demo song.wav").click()
    off = page.locator("#main .found > .actions").get_by_role("button", name=re.compile("^Play "))
    expect(off).to_have_attribute("aria-disabled", "true")
    expect(page.locator("#main .found > .gone")).to_contain_text(
        "The cache was emptied and no stash keeps it, so make it again: mph catalogue refresh"
    )
    page.goto("/sounds?q=shaker")
    page.get_by_role("link", name="demo shaker.wav").click()
    expect(page.locator("#main .found > .gone")).to_contain_text("mph catalogue scan")
    shared(page)


def shared(page: Page) -> None:
    """Step 4: one that was edited in mph can be marked there as the user's to share, once
    they agree to the terms, or have its mark taken back."""
    page.goto("/made")
    page.get_by_role("link", name=CUT).click()
    licence = page.get_by_role("region", name="Licence", exact=True)
    expect(licence).to_contain_text("the licence of what mph made it from: demo hat open.wav")
    licence.get_by_text("Mine to share").click()
    expect(licence).to_contain_text("passing it on by itself breaks no copyright and no licence")
    press(page, "I agree")
    expect(licence).to_contain_text("Yours to share since")
    expect(page.get_by_role("status")).to_have_text(f"Yours to share: {CUT}.")
    page.goto("/benchmarks/BM-DEMOT-05/finalize?take=renoise")  # the track that plays it
    row = page.get_by_role("table", name="What goes into the bundle").get_by_role("row")
    cut = row.filter(has=page.get_by_role("radio", name="In the bundle: demo hat open, 0 to 0.2 s"))
    expect(cut.get_by_role("radio", name=re.compile("^In the bundle"))).to_be_checked()
    expect(cut).not_to_contain_text("private")
    page.go_back()
    press(page, f"Take it back: {CUT}")
    expect(licence).to_contain_text("Mine to share")
    expect(page.get_by_role("status")).to_have_text(f"Not yours to share any more: {CUT}.")


@pytest.mark.req("REQ-UX-14")
def test_see_what_mph_made(page: Page) -> None:
    # 1. Made by mph lists every derivative, newest first, with its recipe, what it
    #    was made from, its length, when it was made and the stashes keeping it,
    #    each playable and linking to its sound page. A recipe's settings show as
    #    they were given: a number as a number, and a word as a word.
    page.goto("/sounds")
    page.get_by_role("link", name="Made by mph").click()
    expect(page).to_have_title("Made by mph · Booth")
    rows = found_list(page, "Sounds mph made")
    expect(rows).to_have_count(7)
    expect(rows.locator(".name")).to_have_text(
        [
            CUT,
            "0 to 0.968 s of demo groove 124.wav",
            STEM,
            "The vocals of The Made-Ups - Demo song.wav",
            "The other instruments of The Made-Ups - Demo song.wav",
            "The bass of The Made-Ups - Demo song.wav",
            "The drums of The Made-Ups - Demo song.wav",
        ]
    )
    beat = rows.nth(2)
    expect(beat.locator("code")).to_have_text("trim(start=0, end=0.484)")
    expect(beat).to_contain_text("Made from The drums of The Made-Ups - Demo song.wav")
    expect(beat).to_contain_text("0.48 s · made 17 Dec 2026, 16:05 · kept in demo-picks")
    expect(rows.nth(6).locator("code")).to_have_text("stems(model=htdemucs_ft, part=drums)")
    beat.get_by_role("button", name=f"Play {STEM}").click()
    expect(page.get_by_role("region", name="Player").get_by_role("link")).to_have_text(STEM)
    beat.get_by_role("link", name=STEM).click()
    expect(page.get_by_role("heading", level=1)).to_have_text(STEM)
    page.go_back()
    # 2. One that isn't on disk, because the cache was emptied and no stash keeps it,
    #    says so, its play button off, with `mph catalogue refresh`.
    vocals = rows.nth(3)
    expect(vocals.get_by_role("button", name=re.compile("^Play "))).to_have_attribute(
        "aria-disabled", "true"
    )
    expect(vocals).to_contain_text("so make it again: mph catalogue refresh")
