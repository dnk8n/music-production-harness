"""Long work as the views show it (spec/components/companion-app.md, REQ-APP-20, REQ-APP-26,
REQ-UX-01; issue #112): what ended is kept in data_dir/booth/ended.jsonl, the header's line,
the Inbox's line of jobs, and trying a failed job again."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mph.app import ended, renders
from mph.app import work as long_work
from mph.app.ended import Log
from mph.app.jobs import NOT_SAID, About, Ending, Jobs, Step, Waiting
from mph.proc import Result
from tests.fakes import FakeRunner

TAKE = (renders.RENDER, "BM-DEMO-02", "renoise")
RENDER = renders.key(*TAKE)
RELEASE = ("release", "BM-DEMOT-05")
STEP = Step(("bench", "render", "BM-DEMO-02", "--variant", "renoise"), "Rendering")
ABOUT = renders.about(*TAKE)
FINALIZING = About("Finalizing Demo track", "Demo track is finalized", "Couldn't finalize it", "/f")


def clock() -> datetime:
    return datetime(2026, 12, 25, 16, 5, tzinfo=UTC)


def ending(key: tuple[str, str] = RENDER, *, failed: bool = False, last: str = "") -> Ending:
    about = ABOUT if key == RENDER else FINALIZING
    return Ending(key, about, (STEP,), failed, last)


class Held(FakeRunner):
    """Goes on when told to, and says what it was told to say."""

    def __init__(self, code: int = 0) -> None:
        super().__init__()
        self.code = code
        self.go = threading.Semaphore(0)
        self.ran: list[tuple[str, ...]] = []

    def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        self.ran.append(tuple(argv))
        assert self.go.acquire(timeout=10)
        return Result(self.code, stderr="Renoise isn't open" if self.code else "")


def until_ended(log: Log, count: int) -> None:
    deadline = time.monotonic() + 10
    while len(log.newest()) < count:
        assert time.monotonic() < deadline
        time.sleep(0.005)


@pytest.fixture
def log(tmp_path: Path) -> Log:
    return Log(tmp_path, clock)


# --- what ended, kept (REQ-APP-26) ----------------------------------------------------------------


@pytest.mark.req("REQ-APP-26")
def test_what_ended_is_kept_until_it_is_seen_and_after_a_restart(tmp_path: Path, log: Log) -> None:
    done = log.add(ending())
    failed = log.add(ending(RELEASE, failed=True, last="error: the disk is full"))
    assert (done.n, done.said, done.at) == (
        1,
        "BM-DEMO-02, renoise is rendered",
        "2026-12-25T16:05:00Z",
    )
    assert failed.said == "Couldn't finalize it: error: the disk is full"
    assert [e.n for e in log.unseen()] == [2, 1]  # newest first
    assert log.seen(2) and log.seen(2)  # twice is no harm
    assert not log.seen(9)
    assert [e.n for e in log.unseen()] == [1]
    again = Log(tmp_path, clock)  # Booth started again
    assert [e.n for e in again.unseen()] == [1]
    assert again.get(2) == failed
    assert again.add(ending()).n == 3  # numbers go on
    lines = (tmp_path / ended.FILE).read_text("utf-8").splitlines()
    assert [sorted(json.loads(line)) for line in lines][2] == ["at", "seen"]


@pytest.mark.req("REQ-APP-26")
def test_a_job_that_failed_without_a_word_still_says_so(log: Log) -> None:
    assert log.add(ending(failed=True)).why == NOT_SAID
    assert log.add(ending(failed=False, last="ignored")).why == ""


@pytest.mark.req("REQ-APP-26")
def test_each_jobs_last_end_is_what_its_view_shows(log: Log) -> None:
    log.add(ending(failed=True, last="Renoise isn't open"))
    log.add(ending(RELEASE))
    log.add(ending())
    assert [(e.key, e.failed) for e in log.newest()] == [(RENDER, False), (RELEASE, False)]


@pytest.mark.req("REQ-APP-26")
def test_a_line_cut_short_or_from_elsewhere_is_skipped(tmp_path: Path, log: Log) -> None:
    log.add(ending())
    with (tmp_path / ended.FILE).open("ab") as out:
        out.write(b'{"n": 2, "key": ["render"\n')
        out.write(b'{"seen": "x"}\n')
        out.write(b"[]\n")
        out.write('{"n": 2, "why": "é'.encode()[:-1])  # the Mac stopped within a letter
    again = Log(tmp_path, clock)
    assert [e.n for e in again.unseen()] == [1]


@pytest.mark.req("REQ-APP-26")
def test_what_ended_is_kept_whatever_its_words_are(tmp_path: Path, log: Log) -> None:
    why = "“Café”\u2028is\x85odd"  # with two signs that end a line in some places
    failed = log.add(ending(failed=True, last=why))
    assert Log(tmp_path, clock).get(1) == failed and failed.why == why


@pytest.mark.req("REQ-APP-26")
def test_what_ended_is_still_shown_when_it_cant_be_kept(tmp_path: Path) -> None:
    (tmp_path / "booth").write_text("a file where the folder would go")
    log = Log(tmp_path, clock)
    assert log.add(ending()).n == 1
    assert [e.n for e in log.unseen()] == [1]


# --- the header's line (REQ-APP-26) --------------------------------------------------------------


def waiting(key: tuple[str, str], about: About, before: int, doing: str = "") -> Waiting:
    return Waiting(key, about, doing, "a line it said" if doing else "", before)


@pytest.mark.req("REQ-APP-26")
def test_the_header_says_what_runs_and_how_many_more_wait(log: Log) -> None:
    line = (waiting(RENDER, ABOUT, 0, "Rendering"), waiting(RELEASE, FINALIZING, 1))
    said = long_work.line_of(long_work.Now(line))
    assert (said.said, said.href, said.more, said.going) == (
        "Rendering BM-DEMO-02, renoise",
        "/benchmarks/BM-DEMO-02?take=renoise",
        "1 more waits",
        True,
    )
    first = long_work.line_of(long_work.Now(line[1:]))  # asked for, and not started yet
    assert (first.said, first.more) == ("Waiting to start: Finalizing Demo track", "")
    three = long_work.line_of(long_work.Now((*line, waiting(("covers", "X"), FINALIZING, 2))))
    assert three.more == "2 more wait"


@pytest.mark.req("REQ-APP-26")
def test_the_header_says_what_ended_until_it_is_opened(log: Log) -> None:
    assert long_work.line_of(long_work.Now()) == long_work.Line("")
    log.add(ending(RELEASE))
    log.add(ending(failed=True, last="Renoise isn't open"))
    now = long_work.Now((), log.unseen(), log.newest())
    said = long_work.line_of(now)
    assert (said.said, said.failed, said.seen, said.more, said.going) == (
        "Couldn't render BM-DEMO-02, renoise: Renoise isn't open",
        True,
        2,
        "1 more in the Inbox",
        False,
    )
    assert said.seen_address == "/work/ended/2/seen" and said.ended == 2
    log.seen(2)
    log.seen(1)
    assert long_work.line_of(long_work.Now((), log.unseen(), log.newest())) == long_work.Line(
        "", ended=2
    )


# --- the Inbox's line of jobs (REQ-UX-01, REQ-APP-20) ---------------------------------------------


@pytest.mark.req("REQ-APP-20")
@pytest.mark.parametrize(
    ("before", "said"),
    [
        (0, "Runs now"),
        (1, "Next"),
        (2, "3rd in the line"),
        (3, "4th in the line"),
        (10, "11th in the line"),
        (11, "12th in the line"),
        (12, "13th in the line"),
        (20, "21st in the line"),
        (21, "22nd in the line"),
        (110, "111th in the line"),
    ],
)
def test_a_job_says_its_place_in_the_line(before: int, said: str) -> None:
    assert long_work.place_of(before) == said


@pytest.mark.req("REQ-APP-20")
def test_the_inbox_lists_the_line_with_take_off_for_those_that_wait() -> None:
    line = (waiting(RENDER, ABOUT, 0, "Rendering"), waiting(RELEASE, FINALIZING, 1))
    running, next_one = long_work.queued(line)
    assert (running.place, running.running, running.doing) == ("Runs now", True, "a line it said")
    assert (next_one.place, next_one.running, next_one.doing) == ("Next", False, "")
    assert (next_one.kind, next_one.subject, next_one.off) == (*RELEASE, long_work.TAKE_OFF)


@pytest.mark.req("REQ-APP-20")
def test_a_take_asked_for_twice_waits_once(log: Log) -> None:
    jobs = Jobs(Held(), ("mph",))
    assert long_work.put(jobs, RENDER, [STEP], ABOUT) == "Rendering BM-DEMO-02, renoise."
    again = long_work.put(jobs, RENDER, [STEP], ABOUT)
    assert again == "Rendering BM-DEMO-02, renoise is in the line already."
    now = long_work.LongWork(jobs, log).now()
    assert now.waiting(RENDER) is not None and len(now.line) == 1
    second = long_work.put(jobs, RELEASE, [STEP], FINALIZING)
    assert second == "Finalizing Demo track waits: 1 job goes first."
    third = long_work.put(jobs, ("covers", "X"), [STEP], FINALIZING)
    assert third == "Finalizing Demo track waits: 2 jobs go first."


# --- trying again (REQ-UX-01, step 4) ------------------------------------------------------------


@pytest.mark.req("REQ-UX-01")
def test_a_job_that_failed_can_be_tried_again_with_the_same_commands(tmp_path: Path) -> None:
    log = Log(tmp_path, clock)
    runner = Held(code=1)
    jobs = Jobs(runner, ("mph",), on_end=log.add)
    labour = long_work.LongWork(jobs, log)
    jobs.start(RENDER, [STEP], ABOUT)
    runner.go.release()
    until_ended(log, 1)
    failed = log.unseen()[0]
    assert failed.failed and failed.why == "Renoise isn't open"
    assert labour.now().failed(RENDER) == failed  # the take's page says why
    runner.code = 0
    assert labour.again(failed.n)
    assert not labour.again(failed.n)  # it waits in the line already
    assert log.unseen() == ()  # trying again is opening it
    assert labour.now().failed(RENDER) is None  # and it waits now, so nothing failed yet
    runner.go.release()
    deadline = time.monotonic() + 10
    while not log.get(2):
        assert time.monotonic() < deadline
        time.sleep(0.005)
    assert runner.ran == [("mph", *STEP.words)] * 2
    assert not labour.again(2)  # it was done, so there is nothing to try again
    assert not labour.again(99)
