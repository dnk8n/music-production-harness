"""The Inbox (spec/components/companion-app.md, REQ-UX-01): what needs Dean now, in the order
Dean hears it, then long work, the ideas and health, and what an agent works on."""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from mph import doctor
from mph.app import demo, health, inbox, views
from mph.app.ended import Log
from mph.app.jobs import About, Ending, Step, Waiting
from mph.app.views import Badge
from mph.app.work import Now
from mph.bench import feedback

RENDER = ("render", "BM-DEMO-02?take=renoise")
RELEASE = ("release", "BM-DEMOT-05")
ABOUT = About("Rendering BM-DEMO-02, renoise", "BM-DEMO-02, renoise is rendered", "Couldn't", "/b")
FINALIZING = About("Finalizing Demo track", "Demo track is finalized", "Couldn't finalize", "/f")


class Quiet:
    """A Checkup that has the answer it is given."""

    def __init__(self, last: health.Checked | None, going: bool = False, broke: str = "") -> None:
        self.found = (last, going, broke)

    def look(self) -> tuple[health.Checked | None, bool, str]:
        return self.found


def checked(*statuses: doctor.Status) -> health.Checked:
    findings = tuple(doctor.Finding(f"check {n}", s, "said") for n, s in enumerate(statuses))
    return health.Checked(doctor.Report(findings), 0, 0, "2026-12-25T16:05:00Z")


def ended_log(tmp_path: Path) -> Log:
    log = Log(tmp_path, lambda: datetime(2026, 12, 25, 16, 5, tzinfo=UTC))
    step = Step(("deliver", "BM-DEMOT-05"), "Finalizing")
    log.add(Ending(RELEASE, FINALIZING, (step,), False, ""))
    log.add(Ending(RENDER, ABOUT, (step,), True, "Renoise isn't open"))
    return log


@pytest.mark.req("REQ-UX-01")
def test_takes_to_hear_come_first_rendered_again_then_never_rated(library: demo.Demo) -> None:
    view = inbox.inbox_view(library.lib, Now(), Quiet(checked()))
    assert [(t.benchmark, t.take) for t in view.to_hear] == [
        ("BM-DEMO-01", "supercollider"),  # rendered again since it was rated
        ("BM-DEMO-02", "supercollider"),  # then never rated, newest first
        ("BM-DEMO-02", "renoise"),
        ("BM-DEMO-01", "synth-kit"),
    ]
    first = view.to_hear[0]
    assert (first.project, first.title, first.href) == (
        "Demo drums",
        "Four on the floor",
        "/benchmarks/BM-DEMO-01?take=supercollider",
    )
    assert first.badges == (Badge("mid", "Rendered again since you rated it 2 stars"),)
    assert view.to_hear[2].badges == (Badge("none", "Not rated yet"), inbox.PRUNED)
    assert view.hear_count == "4 takes wait for your ear."
    assert view.ideas == "3 open ideas"
    assert not view.nothing and not view.work.going


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-QRY-12")
def test_the_takes_an_agent_works_on_have_a_heading_of_their_own(library: demo.Demo) -> None:
    view = inbox.inbox_view(library.lib, Now(), Quiet(None))
    (track,) = view.for_agents
    assert (track.benchmark, track.take, track.badges) == (
        "BM-DEMOT-05",
        "renoise",
        (Badge("mid", "Unresolved, 3 stars"),),
    )
    assert track.notes == "The drop needs more lift: the claps come in too politely."


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-APP-15")
def test_a_long_list_for_agents_shows_the_newest_and_how_many_there_are(
    library: demo.Demo, monkeypatch: pytest.MonkeyPatch
) -> None:
    listing = feedback.listing

    def many(renders: Path, conn: sqlite3.Connection) -> list[dict[str, Any]]:
        listed = listing(renders, conn)
        (track,) = [bench for bench in listed if bench["id"] == "BM-DEMOT-05"]
        return [*listed, *(dict(track, id=f"BM-MANY-{n:02d}") for n in range(60))]

    assert inbox.inbox_view(library.lib, Now(), Quiet(None)).agents_cut == ""
    monkeypatch.setattr(feedback, "listing", many)
    view = inbox.inbox_view(library.lib, Now(), Quiet(None))
    assert len(view.for_agents) == views.PAGE_SIZE == 50
    assert view.agents_cut == "The newest 50 of 61"


@pytest.mark.req("REQ-UX-01")
def test_a_long_note_is_cut_where_a_word_ends() -> None:
    line = inbox.TakeLine("p", "BM-X-01", "t", "a", "/x", (), "", "")
    long = "word " * 60
    assert inbox._with_notes(line, long.strip()).notes.endswith("word…")
    assert len(inbox._with_notes(line, long.strip()).notes) <= inbox.NOTES_SHOWN


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-APP-26")
def test_the_inbox_shows_the_line_and_what_ended_until_it_is_taken_off(
    library: demo.Demo, tmp_path: Path
) -> None:
    log = ended_log(tmp_path)
    line = (
        Waiting(RENDER, ABOUT, "Rendering", "measuring", 0),
        Waiting(RELEASE, FINALIZING, "", "", 1),
    )
    now = Now(line, log.unseen(), log.newest())
    view = inbox.inbox_view(library.lib, now, Quiet(None), can_show=True)
    running, waiting = view.work.queue
    assert (running.place, running.doing, running.running) == ("Runs now", "measuring", True)
    assert (waiting.place, waiting.running, waiting.kind) == ("Next", False, "release")
    failed, done = view.work.ended  # newest first
    assert (failed.said, failed.again, failed.show) == (
        "Couldn't: Renoise isn't open",
        "/work/ended/2/again",
        "",
    )
    assert (done.said, done.show, done.again, done.seen) == (
        "Demo track is finalized",
        "/work/ended/1/show",  # a release shows in the Finder
        "",
        "/work/ended/1/seen",
    )
    assert view.work.going and view.work.address == inbox.PROGRESS
    hidden = inbox.inbox_view(library.lib, now, Quiet(None), can_show=False)
    assert hidden.work.ended[1].show == ""  # where there is no Finder
    log.seen(1)
    log.seen(2)
    part = inbox.work_part(library.lib, Now((), log.unseen(), log.newest()))
    assert part.queue == () and part.ended == ()


@pytest.mark.req("REQ-UX-01")
def test_with_nothing_waiting_it_says_so(library: demo.Demo) -> None:
    with library.lib.connect() as conn:
        for bench in feedback.listing(library.lib.renders, conn):
            for take in bench["takes"]:
                if take["report"]:
                    feedback.rate(
                        conn,
                        library.lib.renders,
                        {
                            "id": bench["id"],
                            "scope": "take",
                            "score_hash": take["report"]["score_hash"],
                            "stars": 5,
                            "status": "resolved",
                            "notes": "",
                        },
                    )
    view = inbox.inbox_view(library.lib, Now(), Quiet(checked()))
    assert view.to_hear == () and view.hear_count == "" and view.nothing


@pytest.mark.req("REQ-UX-01")
@pytest.mark.req("REQ-UX-15")
@pytest.mark.parametrize(
    ("checkup", "said"),
    [
        (Quiet(None), "Not checked yet"),
        (Quiet(None, going=True), "Checking…"),
        (Quiet(None, broke="The check broke"), "The check broke"),
        (Quiet(checked(doctor.Status.OK, doctor.Status.SKIP)), "No problems"),
        (Quiet(checked(doctor.Status.WARN)), "1 problem"),
        (Quiet(checked(doctor.Status.FAIL, doctor.Status.WARN), going=True), "2 problems"),
    ],
)
def test_it_counts_the_doctors_problems(library: demo.Demo, checkup: Quiet, said: str) -> None:
    view = inbox.inbox_view(library.lib, Now(), checkup)
    assert view.health == said


@pytest.mark.req("REQ-UX-15")
def test_the_inbox_waits_for_no_check(library: demo.Demo) -> None:
    go = threading.Semaphore(0)

    def slow() -> tuple[doctor.Report, int, int]:
        assert go.acquire(timeout=10)
        return doctor.Report(()), 0, 0

    checkup = health.Checkup(slow)
    checkup.start()
    try:
        assert inbox.inbox_view(library.lib, Now(), checkup).health == "Checking…"
    finally:
        go.release()
