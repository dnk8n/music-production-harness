"""A take rendered from its page (spec/components/companion-app.md, REQ-UX-08): when the page
has the button, and what came of a render, which the take's own files say (REQ-APP-20,
REQ-APP-26). How it waits and goes on is in ``test_long_work``."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from mph.app import demo, renders, server, views
from mph.app.views import TakePanel
from mph.bench import feedback
from tests.app.test_long_work import HTMX, NOT_OPEN, settled, status, tools

pytestmark = pytest.mark.req("REQ-UX-08")

PRUNED = ("BM-DEMO-02", "renoise")  # rendered in full, and then its audio was pruned
FAILS = ("BM-DEMO-01", "synth-kit")  # it fails a check
ELSEWHERE = ("BM-DEMOX-01", "renoise")  # only another branch has its score


def panel(booth: server.Booth, benchmark_id: str, take: str) -> TakePanel:
    """The take as its page shows it."""
    page = views.benchmark_view(booth.lib, benchmark_id, take)
    assert page is not None
    found = renders.on_page(page, booth.work.now()).chosen
    assert found is not None and found.name == take
    return found


def button(booth: server.Booth, benchmark_id: str, take: str) -> str:
    found = panel(booth, benchmark_id, take).rendering
    return found.button if found else ""


def folder_of(library: demo.Demo, benchmark_id: str, take: str) -> Path:
    made = feedback.latest(library.lib.renders, benchmark_id, take)
    assert made is not None
    return library.lib.renders / benchmark_id / str(made["score_hash"])


def prune(library: demo.Demo, benchmark_id: str, take: str) -> None:
    """Has the take's audio pruned: its report stays (REQ-RET-02)."""
    (folder_of(library, benchmark_id, take) / f"{benchmark_id}.wav").unlink()


def report(library: demo.Demo, benchmark_id: str, take: str) -> str:
    return (folder_of(library, benchmark_id, take) / "report.json").read_text("utf-8")


def ask(client: TestClient, benchmark_id: str, take: str) -> str:
    """Presses the take's Render, and returns the page it leaves."""
    address = renders.address(benchmark_id)
    return client.post(address, data={"take": take}, headers=HTMX).text


def ran(library: demo.Demo) -> list[tuple[str, ...]]:
    """The words of each render's command, after ``mph bench render``."""
    asked = [call for call in library.runner.calls if "bench" in call]
    return [call[call.index("bench") + 2 :] for call in asked]


# --- the button ------------------------------------------------------------------------------


def test_a_take_has_the_button_only_while_its_audio_is_missing(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    assert button(booth, *PRUNED) == "Render renoise"
    assert button(booth, "BM-DEMO-03", "supercollider") == "Render supercollider"  # never made
    assert panel(booth, "BM-DEMO-01", "renoise").rendering is None  # it plays
    prune(library, *ELSEWHERE)
    found = panel(booth, *ELSEWHERE)
    assert found.missing is not None and found.rendering is None  # it can't be rendered here
    ask(client, *PRUNED)
    settled(booth)
    done = panel(booth, *PRUNED)
    assert done.play is not None and done.missing is None and done.rendering is None
    assert ran(library) == [(PRUNED[0], "--variant", PRUNED[1], "--force-rerender")]


@pytest.mark.req("REQ-APP-20")
def test_nothing_is_rendered_for_a_take_that_is_there_or_for_none(
    client: TestClient, library: demo.Demo
) -> None:
    prune(library, *ELSEWHERE)
    for benchmark_id, take in (
        ("BM-DEMO-01", "renoise"),  # it plays
        ELSEWHERE,
        ("BM-DEMO-03", "--all"),
        ("BM-NOPE", "renoise"),
    ):
        said = "" if benchmark_id == "BM-NOPE" else f"for {benchmark_id}, {take} now."
        page = ask(client, benchmark_id, take)
        assert status(page) == (said and f"There is nothing to render {said}")
    assert ran(library) == []


# --- what came of it -------------------------------------------------------------------------


@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-APP-13")
def test_a_render_that_fails_says_why_until_the_take_is_rendered(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    """In the words of the header and the Inbox, with the button still there."""
    tools(library).breaks = NOT_OPEN
    ask(client, *PRUNED)
    settled(booth)
    failed = panel(booth, *PRUNED).rendering
    assert failed is not None and (failed.failed, failed.button) == (
        f"Couldn't render BM-DEMO-02, renoise: {NOT_OPEN}",
        "Try again",
    )
    tools(library).breaks = ""
    assert tools(library).render(*PRUNED)  # in the terminal
    prune(library, *PRUNED)
    again = panel(booth, *PRUNED).rendering
    assert again is not None and (again.failed, again.button) == ("", "Render renoise")


@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-CLI-03")
def test_a_take_that_renders_and_fails_a_check_is_rendered(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    """The command ends with 1 for it, as it does for one that it can't render."""
    prune(library, *FAILS)
    before = report(library, *FAILS)
    ask(client, *FAILS)
    settled(booth)
    ended = booth.work.now().newest[0]
    assert (ended.said, ended.failed) == ("BM-DEMO-01, synth-kit is rendered", False)
    found = panel(booth, *FAILS)
    assert found.play is not None and found.rendering is None
    assert "measurements fail" in [badge.label for badge in found.badges]
    assert report(library, *FAILS) != before


@pytest.mark.req("REQ-APP-20")
@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-RET-08")
@pytest.mark.req("REQ-UX-01")
def test_a_take_that_is_there_when_its_turn_comes_isnt_rendered_once_more(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    """Its master alone would take its stems away and, of a take that plays by chance, the
    performance it kept."""
    tools(library).breaks = NOT_OPEN
    ask(client, *PRUNED)
    settled(booth)
    failed = booth.work.now().unseen[0]
    assert failed.said == f"Couldn't render BM-DEMO-02, renoise: {NOT_OPEN}"
    tools(library).breaks = ""
    assert tools(library).render(*PRUNED)  # in the terminal, meanwhile
    kept = report(library, *PRUNED)
    client.post(f"/work/ended/{failed.n}/again", data={"back": "/"}, headers=HTMX)
    settled(booth)
    assert booth.work.now().newest[0].said == "BM-DEMO-02, renoise is rendered"
    assert len(ran(library)) == 1  # only the one that failed
    assert report(library, *PRUNED) == kept


@pytest.mark.req("REQ-APP-26")
def test_a_command_that_made_nothing_has_failed_whatever_it_says(library: demo.Demo) -> None:
    """As a plain render skips a take that hasn't changed since it was pruned (REQ-BEN-14)."""
    there = library.lib.renders
    key = renders.key(*PRUNED)
    assert not renders.made(there, key, done=True)
    assert tools(library).render(*PRUNED)
    assert renders.made(there, key, done=False)
    assert not renders.made(there, renders.key("BM-DEMO-03", "renoise"), done=True)
    assert renders.made(there, ("release", "BM-DEMOT-05"), done=True)  # not a take's
    assert not renders.made(there, ("release", "BM-DEMOT-05"), done=False)


@pytest.mark.req("REQ-APP-26")
def test_a_render_that_booth_forgot_says_nothing(client: TestClient, booth: server.Booth) -> None:
    """It was called off when Booth was started again, and the page still asks."""
    ask(client, *PRUNED)
    settled(booth)
    fresh = server.Booth(booth.lib, booth.runner, booth.port, booth.cfg, home=booth.home)
    assert fresh.work.now().newest == booth.work.log.newest() != ()  # what ended is kept
    assert renders.ended(fresh.work.jobs, *PRUNED, fresh.work.now()) == ""
    assert renders.ended(booth.work.jobs, *PRUNED, booth.work.now()) != ""
