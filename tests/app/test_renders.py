"""A take rendered from its page (spec/components/companion-app.md): what the page says while
its parts can't all be heard and the button that renders them (REQ-UX-03, step 6), and how a
take's render, alone (REQ-UX-08) or with its stems, goes and what came of it (REQ-APP-26)."""

from __future__ import annotations

import json
import re
import shutil
import threading
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from mph.app import demo, renders, server, views, work
from mph.app.views import Rendering, Stems, TakePanel
from mph.bench import feedback
from mph.renoise import bridge
from tests.app.conftest import FROM_A_PAGE
from tests.app.test_finalize import words
from tests.app.test_long_work import HTMX, line, settled, status, tools

pytestmark = pytest.mark.req("REQ-UX-03")

TRIAL = ("BM-DEMO-02", "supercollider")
PRUNED = ("BM-DEMO-02", "renoise")  # rendered in full, and then its audio was pruned
FAILS = ("BM-DEMO-01", "synth-kit")  # it fails a check, and has changed since it was rendered
TRIAL_SAID = "This is a trial: its master alone."
ANEW = (
    "Its score, engine, audio settings or render code changed, so its master is rendered anew too."
)


def panel(booth: server.Booth, benchmark_id: str, take: str) -> TakePanel:
    """The take as its page shows it."""
    page = views.benchmark_view(booth.lib, benchmark_id, take)
    assert page is not None
    found = renders.on_page(booth.desk, page, booth.work.now()).chosen
    assert found is not None and found.name == take
    return found


def button(found: Stems | None) -> str:
    assert found is not None
    return found.rendering.button if found.rendering else ""


def folder_of(library: demo.Demo, benchmark_id: str, take: str) -> Path:
    made = feedback.latest(library.lib.renders, benchmark_id, take)
    assert made is not None
    return library.lib.renders / benchmark_id / str(made["score_hash"])


def say(folder: Path, **more: Any) -> None:
    """Has the render's report say something else."""
    path = folder / "report.json"
    path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | more), "utf-8")


# --- what the page says of the stems ---------------------------------------------------------


@pytest.mark.req("REQ-BEN-14")
@pytest.mark.req("REQ-BEN-26")
def test_a_take_has_the_button_only_when_its_stems_arent_there(booth: server.Booth) -> None:
    trial = panel(booth, *TRIAL)
    assert trial.stems is not None and trial.stems.said == TRIAL_SAID and trial.gone == ()
    asked = trial.stems.rendering
    assert asked is not None and (asked.button, asked.place, asked.failed) == (
        "Render stems",
        "",
        "",
    )
    assert "trial" in [badge.label for badge in trial.badges]
    assert not any(row.stem or row.stem_gone for row in trial.sounds)
    whole = panel(booth, "BM-DEMO-01", "renoise")
    assert whole.stems is None and all(row.stem for row in whole.sounds)
    changed = panel(booth, *FAILS)  # they are an older render's
    assert changed.stems is not None and changed.stems.said == ANEW
    assert button(changed.stems) == "Render stems again"
    assert all(row.stem for row in changed.sounds)  # and can be heard
    assert panel(booth, "BM-DEMO-03", "renoise").stems is None  # never rendered


@pytest.mark.req("REQ-BEN-26")
def test_what_the_render_made_and_isnt_there_is_made_by_the_one_button(
    booth: server.Booth, library: demo.Demo
) -> None:
    folder = folder_of(library, "BM-DEMO-01", "renoise")
    (folder / "sounds" / "ohh.wav").unlink()
    sounds_only = panel(booth, "BM-DEMO-01", "renoise")  # nothing is to be said of its stems
    assert sounds_only.stems is None and sounds_only.gone == (
        views.Gone(
            views.RENDER,
            "A sound isn't on disk now. Render the take again to make it:",
            "mph bench render BM-DEMO-01 --variant renoise --stems --force-rerender",
        ),
    )
    (folder / "stems" / "clap.wav").unlink()
    (folder / "stems" / "kick.wav").unlink()
    found = panel(booth, "BM-DEMO-01", "renoise")
    assert found.play is not None and found.missing is None and found.gone == ()
    assert found.stems is not None
    assert found.stems.said == "A sound and 2 parts aren't on disk now."
    assert button(found.stems) == "Render stems again"
    rows = {row.voice: row for row in found.sounds}
    assert rows["ohh"].alone is None and rows["ohh"].alone_gone == views.STEMS
    assert rows["kick"].stem is None and rows["kick"].stem_gone
    assert rows["chh"].stem is not None and not rows["chh"].stem_gone
    pruned = panel(booth, *PRUNED)
    assert pruned.missing is not None and pruned.stems is not None
    assert pruned.stems.said == "3 parts aren't on disk now."


@pytest.mark.req("REQ-RET-08")
def test_a_take_that_plays_by_chance_says_to_save_a_copy_first(
    booth: server.Booth, library: demo.Demo
) -> None:
    """Rendering it again makes another performance, in place of the one kept."""
    folder = folder_of(library, "BM-DEMO-01", "renoise")
    kit = json.loads((folder / "report.json").read_text("utf-8"))["kit"]
    say(folder, kit=[one | {"chance": one["voice"] == "ohh"} for one in kit])
    shutil.rmtree(folder / "stems")  # pruned, keeping its delivered file
    shutil.rmtree(folder / "sounds")
    chance = (
        "The ohh voice plays by chance, so a new render is a new performance, in place of this"
        " one: save a copy first to keep it."
    )
    found = panel(booth, "BM-DEMO-01", "renoise")
    assert found.stems is not None
    assert found.stems.said == f"A sound and 4 parts aren't on disk now. {chance}"
    (folder / "BM-DEMO-01.wav").unlink()  # nothing is left to save
    found = panel(booth, "BM-DEMO-01", "renoise")
    assert found.stems is not None and "by chance" not in found.stems.said


def test_a_take_that_cant_render_here_says_why_and_has_no_button(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    elsewhere = folder_of(library, "BM-DEMOX-01", "renoise")
    assert panel(booth, "BM-DEMOX-01", "renoise").stems is None  # all there
    shutil.rmtree(elsewhere / "stems")
    say(elsewhere, trial=True, files={"stems": [], "delivery": "BM-DEMOX-01.wav"})
    found = panel(booth, "BM-DEMOX-01", "renoise")
    assert found.stems == Stems(f"{TRIAL_SAID} This checkout can't render it.")
    tool = bridge.tools_folder(library.home)
    assert tool is not None
    shutil.rmtree(tool)
    found = panel(booth, *PRUNED)
    assert found.stems is not None and not button(found.stems)
    assert "Renoise can't render yet: run `mph renoise install`" in found.stems.said
    said = status(ask(client, renders.STEMS, *PRUNED))  # as a page from before could
    assert said.startswith("Couldn't render the stems of BM-DEMO-02, renoise: Renoise can't")
    assert booth.work.jobs.line() == ()


# --- the buttons -----------------------------------------------------------------------------


def ask(client: TestClient, kind: str, benchmark_id: str, take: str) -> str:
    """Presses a render's button, and returns the page it leaves."""
    address = renders.address(kind, benchmark_id)
    return client.post(address, data={"take": take}, headers=HTMX).text


def ran(library: demo.Demo) -> list[tuple[str, ...]]:
    """The words of each render's command, after ``mph bench render``."""
    asked = [call for call in library.runner.calls if "bench" in call]
    return [call[call.index("bench") + 2 :] for call in asked]


ADDRESS = f"/benchmarks/{TRIAL[0]}"
ASKS = f"{ADDRESS}/stems?take={TRIAL[1]}"
OF_TRIAL = "the stems of BM-DEMO-02, supercollider"


@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-BEN-26")
def test_the_button_renders_the_stems_beside_the_page_which_says_how_it_goes(
    client: TestClient, booth: server.Booth, library: demo.Demo, held: threading.Semaphore
) -> None:
    page = client.get(f"{ADDRESS}?take={TRIAL[1]}").text
    assert f'action="{ADDRESS}/stems"' in page and "Render stems" in page
    asked = ask(client, renders.STEMS, *TRIAL)
    assert status(asked) == f"Rendering {OF_TRIAL}."
    assert f'hx-get="{ASKS}"' in asked and f'action="{ADDRESS}/stems"' not in asked
    part = client.get(ASKS).text
    assert f"Runs now: Rendering {OF_TRIAL}" in words(part) and "<html" not in part
    again = ask(client, renders.STEMS, *TRIAL)  # never twice
    assert status(again) == f"Rendering {OF_TRIAL} is in the line already."
    page = client.get(f"{ADDRESS}?take={TRIAL[1]}").text  # and come back to
    assert f'hx-get="{ASKS}"' in page and line(page) == f"Rendering {OF_TRIAL}"
    held.release(10)
    settled(booth)
    whole = client.get(ASKS)
    assert whole.headers["HX-Reswap"] == "outerMorph" and "<html" in whole.text
    said = f"The stems of BM-DEMO-02, {TRIAL[1]} are rendered"
    assert status(whole.text) == said and line(whole.text) == f"✓ {said}"
    assert "Play the kick part of supercollider" in whole.text
    assert "Render stems" not in whole.text and "trial" not in words(whole.text)
    assert ran(library) == [(TRIAL[0], f"--variant={TRIAL[1]}", "--stems")]


@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-APP-13")
def test_a_render_that_fails_says_why_until_the_take_is_rendered(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    """In the words of the header and the Inbox, with the button still there."""
    tools(library).breaks = "SuperCollider isn't installed"
    ask(client, renders.STEMS, *TRIAL)
    settled(booth)
    whole = client.get(ASKS).text
    why = f"Couldn't render {OF_TRIAL}: SuperCollider isn't installed"
    alert = re.search(r'role="alert">([^<]+)', whole)
    assert status(whole) == why and alert is not None and unescape(alert[1]) == why
    assert f'action="{ADDRESS}/stems"' in whole and "Try again" in whole
    tools(library).breaks = ""
    assert tools(library).render(*TRIAL, True)  # in the terminal
    shutil.rmtree(folder_of(library, *TRIAL) / "stems")  # and then pruned
    stems = panel(booth, *TRIAL).stems
    assert stems is not None and stems.rendering is not None
    assert (stems.rendering.failed, stems.rendering.button) == ("", "Render stems again")


@pytest.mark.req("REQ-APP-20")
def test_nothing_is_rendered_for_a_take_that_is_there_or_for_none(
    client: TestClient, library: demo.Demo
) -> None:
    for kind, benchmark_id, take in (
        (renders.STEMS, "BM-DEMO-01", "renoise"),  # they are all there
        (renders.RENDER, "BM-DEMO-01", "renoise"),  # it plays
        (renders.STEMS, "BM-DEMO-03", "renoise"),  # never rendered
        (renders.STEMS, "BM-DEMO-01", "--all"),
        (renders.RENDER, "BM-DEMO-03", "--all"),
        (renders.STEMS, "BM-NOPE", "renoise"),
    ):
        said = "" if benchmark_id == "BM-NOPE" else f"for {benchmark_id}, {take} now."
        page = ask(client, kind, benchmark_id, take)
        assert status(page) == (said and f"There is nothing to render {said}")
    assert ran(library) == []


def test_without_scripts_the_button_leads_back_to_the_take(
    client: TestClient, booth: server.Booth
) -> None:
    answer = client.post(f"{ADDRESS}/stems", data={"take": TRIAL[1]}, headers=FROM_A_PAGE)
    assert answer.status_code == 303
    assert answer.headers["location"] == f"{ADDRESS}?take={TRIAL[1]}"
    settled(booth)


# --- a take's render, and its stems ----------------------------------------------------------


@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-CLI-03")
def test_a_take_that_renders_and_fails_a_check_is_rendered(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    """The command ends with 1 for it, as it does for one that it can't render."""
    before = folder_of(library, *FAILS).joinpath("report.json").read_text("utf-8")
    ask(client, renders.STEMS, *FAILS)
    settled(booth)
    ended = booth.work.now().newest[0]
    assert ended.said == "The stems of BM-DEMO-01, synth-kit are rendered"
    found = panel(booth, *FAILS)
    assert found.stems is None and "measurements fail" in [badge.label for badge in found.badges]
    assert folder_of(library, *FAILS).joinpath("report.json").read_text("utf-8") != before


@pytest.mark.req("REQ-UX-08")
@pytest.mark.req("REQ-APP-20")
def test_stems_asked_for_while_the_take_waits_are_rendered_in_place_of_it(
    client: TestClient, booth: server.Booth, library: demo.Demo, held: threading.Semaphore
) -> None:
    """Rendering them renders the take, so its page waits for that, and never asks for its
    master alone beside it."""
    ask(client, renders.RENDER, "BM-DEMO-03", "renoise")  # it runs, and holds the others up
    ask(client, renders.RENDER, *PRUNED)
    asked = ask(client, renders.STEMS, *PRUNED)
    of_pruned = "Rendering the stems of BM-DEMO-02, renoise"
    assert status(asked) == f"{of_pruned} waits: 1 job goes first."
    keys = [job.key for job in booth.work.jobs.line()]
    assert keys == [
        renders.key(renders.RENDER, "BM-DEMO-03", "renoise"),
        renders.key(renders.STEMS, *PRUNED),
    ]
    found = panel(booth, *PRUNED)
    assert found.rendering is not None and found.stems is not None
    for part in (found.rendering, found.stems.rendering):  # above, and by its parts
        assert part is not None and (part.place, part.said, part.off, part.job) == (
            "Next",
            of_pruned,
            work.TAKE_OFF,
            keys[1],
        )
    again = ask(client, renders.RENDER, *PRUNED)
    assert status(again) == f"{of_pruned} is in the line already."
    assert len(booth.work.jobs.line()) == 2
    held.release(100)
    settled(booth)
    whole = client.get(f"{ADDRESS}/renders?take=renoise").text
    assert status(whole) == "The stems of BM-DEMO-02, renoise are rendered"
    done = panel(booth, *PRUNED)
    assert done.play is not None and done.stems is None and done.rendering is None


@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-RET-08")
@pytest.mark.req("REQ-UX-01")
def test_a_take_that_is_there_when_its_turn_comes_isnt_rendered_once_more(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    """Its master alone would take its stems away and, of a take that plays by chance, the
    performance it kept."""
    tools(library).breaks = "Renoise isn't open"
    ask(client, renders.RENDER, *PRUNED)
    settled(booth)
    failed = booth.work.now().unseen[0]
    assert failed.said == "Couldn't render BM-DEMO-02, renoise: Renoise isn't open"
    tools(library).breaks = ""
    assert tools(library).render(*PRUNED, True)  # in the terminal, meanwhile
    kept = folder_of(library, *PRUNED).joinpath("report.json").read_text("utf-8")
    client.post(f"/work/ended/{failed.n}/again", data={"back": "/"}, headers=HTMX)
    settled(booth)
    assert booth.work.now().newest[0].said == "BM-DEMO-02, renoise is rendered"
    assert len(ran(library)) == 1  # only the one that failed
    assert folder_of(library, *PRUNED).joinpath("report.json").read_text("utf-8") == kept


@pytest.mark.req("REQ-APP-26")
def test_a_command_that_made_nothing_has_failed_whatever_it_says(
    booth: server.Booth, library: demo.Demo
) -> None:
    """As a plain render skips a take that hasn't changed since it was pruned (REQ-BEN-14)."""
    key = renders.key(renders.RENDER, *PRUNED)
    assert not renders.made(booth.desk, key, done=True)
    assert tools(library).render(*PRUNED, False)
    assert renders.made(booth.desk, key, done=False)
    stems = renders.key(renders.STEMS, *PRUNED)
    assert not renders.made(booth.desk, stems, done=False)  # it is a trial now
    assert renders.made(booth.desk, stems, done=True)  # and what shapes it may have changed since
    assert renders.made(booth.desk, ("release", "BM-DEMOT-05"), done=True)  # not a take's
    assert not renders.made(booth.desk, ("release", "BM-DEMOT-05"), done=False)


@pytest.mark.req("REQ-APP-26")
def test_a_render_that_booth_forgot_says_nothing(client: TestClient, booth: server.Booth) -> None:
    """It was called off when Booth was started again, and the page still asks."""
    ask(client, renders.STEMS, *TRIAL)
    settled(booth)
    log = booth.work.log
    fresh = server.Booth(booth.lib, booth.runner, booth.port, booth.cfg, home=booth.home)
    assert fresh.work.now().newest == log.newest() != ()  # what ended is kept
    assert renders.ended(fresh.desk, *TRIAL, fresh.work.now()) == ""
    assert renders.ended(booth.desk, *TRIAL, booth.work.now()) != ""


def test_a_part_of_the_page_is_its_own(booth: server.Booth) -> None:
    """The take's part above and the one by its sounds never share an id."""
    found = panel(booth, *PRUNED)
    assert found.rendering is not None and found.stems is not None
    below = found.stems.rendering
    assert isinstance(below, Rendering)
    assert (found.rendering.kind, below.kind) == (renders.RENDER, renders.STEMS)
    assert (found.rendering.button, below.button) == ("Render renoise", "Render stems again")
