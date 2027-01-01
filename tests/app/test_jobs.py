"""Long work beside the app (spec/components/companion-app.md, REQ-APP-26)."""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

import pytest

from mph.app.jobs import (
    BROKE,
    LONGEST_WHY,
    NOT_SAID,
    SHOWN,
    STOPPED,
    About,
    Ending,
    Jobs,
    Key,
    Progress,
    Step,
    Work,
    work,
)
from mph.proc import Result, SubprocessRunner
from tests.fakes import FakeRunner

MPH = ("python", "-m", "mph.cli")
A, B = ("release", "BM-A"), ("release", "BM-B")
TRACED = "Traceback (most recent call last):\n  File x, line 1\n    boom()\nValueError: boom\n"


@dataclass
class Held(FakeRunner):
    """Says what each command would, but goes on only when it is told to."""

    says: dict[str, Result] = field(default_factory=dict)
    started: list[str] = field(default_factory=list)
    go: threading.Semaphore = field(default_factory=lambda: threading.Semaphore(0))

    def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        self.started.append(" ".join(argv[len(MPH) :]))
        assert tuple(argv[: len(MPH)]) == MPH
        found = self.says.get(argv[len(MPH)], Result(0))
        for line in found.stdout.splitlines():
            said(line)
        assert self.go.acquire(timeout=10)
        return found


def step(*words: str, needed: bool = True) -> Step:
    return Step(words, f"doing {words[0]}", needed)


def until(jobs: Jobs, key: tuple[str, str], when: Callable[[Progress], bool]) -> Progress:
    """The job once it is as asked."""
    deadline = time.monotonic() + 10
    while (found := jobs.look(key)) is None or not when(found):
        assert time.monotonic() < deadline, found
        time.sleep(0.005)
    return found


def ended(jobs: Jobs, key: tuple[str, str]) -> Progress:
    return until(jobs, key, lambda found: found.ended)


@pytest.mark.req("REQ-APP-26")
def test_one_job_runs_at_a_time_and_the_next_one_waits() -> None:
    runner = Held(says={"deliver": Result(0, "rendering\n\n  half of it\n")})
    jobs = Jobs(runner, MPH)
    assert jobs.look(A) is None
    assert jobs.start(A, [step("deliver", "BM-A"), step("cover", "BM-A")])
    assert jobs.start(B, [step("deliver", "BM-B")])
    assert not jobs.start(A, [step("deliver", "BM-A")])  # never the same twice at once
    first = until(jobs, A, lambda found: found.last == "half of it")
    assert (first.doing, first.said, first.before) == (
        "doing deliver",
        ("rendering", "half of it"),
        0,
    )
    waiting = jobs.look(B)
    assert waiting is not None and (waiting.doing, waiting.before) == ("", 1)
    runner.go.release()
    until(jobs, A, lambda found: found.doing == "doing cover")
    runner.go.release()
    assert ended(jobs, A) == Progress("", ("rendering", "half of it"), 0, ended=True, failed=False)
    until(jobs, B, lambda found: found.doing == "doing deliver" and found.before == 0)
    assert jobs.start(A, [step("cover", "BM-A")])  # it has ended, so it can be asked for again
    again = jobs.look(A)
    assert again is not None and again.before == 1 and not again.ended
    runner.go.release(2)
    ended(jobs, A)
    assert runner.started == ["deliver BM-A", "cover BM-A", "deliver BM-B", "cover BM-A"]


@pytest.mark.req("REQ-APP-26")
def test_what_a_page_shows_of_a_job() -> None:
    """What it does, or how many go first: "" says neither to somebody who waits."""
    waits = Progress("", (), 2, ended=False, failed=False)
    assert work("stems", waits, "/x") == Work("stems", "Waiting for 2 other jobs to end", "", "/x")
    first = work("stems", replace(waits, before=1), "/x")
    assert first.doing == "Waiting for 1 other job to end"
    assert work("stems", replace(waits, before=0), "/x").doing == "Starting"
    goes = Progress("Rendering", ("a", "b"), 0, ended=False, failed=False)
    assert work("stems", goes, "/x") == Work("stems", "Rendering", "b", "/x")


@pytest.mark.req("REQ-APP-26")
def test_a_job_ends_at_the_first_step_it_cant_do_without(caplog: pytest.LogCaptureFixture) -> None:
    runner = Held(
        says={
            "deliver": Result(1, "rendering\nnot delivered: no room\n"),
            "cover": Result(1, "not offered: gh isn't signed in\n"),
        }
    )
    runner.go.release(9)
    jobs = Jobs(runner, MPH)
    jobs.start(A, [step("deliver"), step("cover")])
    failed = ended(jobs, A)
    assert failed.failed and failed.why == failed.last == "no room"  # the page says of what
    assert runner.started == ["deliver"]
    assert "not delivered: no room" in caplog.text  # the log has all of it
    jobs.start(B, [step("cover", needed=False), step("bench")])
    assert not ended(jobs, B).failed
    assert runner.started[1:] == ["cover", "bench"]


@pytest.mark.req("REQ-APP-26")
def test_a_commands_words_are_kept_without_whom_they_are_about() -> None:
    """The page says that beside them."""
    said = "BM-A [synth-kit]: rendering, never rendered\nBM-A [synth-kit]: no synth: kick\n"
    runner = Held(says={"bench": Result(1, said), "cover": Result(1)})
    runner.go.release(9)
    jobs = Jobs(runner, MPH)
    jobs.start(A, [step("bench")])
    found = ended(jobs, A)
    assert found.said == ("rendering, never rendered", "no synth: kick")
    assert found.why == "no synth: kick"
    jobs.start(B, [step("cover")])
    assert ended(jobs, B).why == NOT_SAID
    assert Progress("", ("made",), 0, ended=True, failed=False).why == ""


RENDERING = "BM-A [kit]: rendering, never rendered\n"
LISTEN = "\nlisten and rate them: mph bench serve\n"


@pytest.mark.req("REQ-APP-26")
@pytest.mark.parametrize(
    ("done", "why"),
    [
        # `mph bench render` ends with where to listen, whatever came of it
        (Result(1, f"{RENDERING}BM-A [kit]: Renoise is open\n{LISTEN}"), "Renoise is open"),
        # a program's last words, over more lines than one
        (
            Result(1, f"{RENDERING}BM-A [kit]: sclang failed: ERROR: x\n  line 3\n{LISTEN}"),
            "sclang failed: ERROR: x line 3",
        ),
        (Result(1, f"{RENDERING}{TRACED}\nRenoise is still open\n"), "ValueError: boom"),
        (Result(1, "one.jpg\nno network\n"), "no network"),  # nothing of whom it is about
        (Result(124, RENDERING, "timed out after 9s: mph"), "timed out after 9s: mph"),
        (Result(-9, RENDERING), STOPPED),
        (Result(1), NOT_SAID),
    ],
)
def test_why_a_job_failed_is_what_it_said_of_that(done: Result, why: str) -> None:
    heard: list[Ending] = []
    runner = Held(says={"cover": Result(0, "BM-A [kit]: drawn\n"), "bench": done})
    runner.go.release(9)
    jobs = Jobs(runner, MPH, on_end=heard.append)
    jobs.start(A, [step("cover"), step("bench")])
    assert ended(jobs, A).why == why and [ending.why for ending in heard] == [why]


@pytest.mark.req("REQ-APP-26")
def test_a_long_reason_is_cut() -> None:
    runner = Held(says={"bench": Result(1, "BM-A [kit]: no\n" + "and on\n" * 500)})
    runner.go.release(9)
    jobs = Jobs(runner, MPH)
    jobs.start(A, [step("bench")])
    assert len(ended(jobs, A).why) == LONGEST_WHY


@pytest.mark.req("REQ-APP-26")
def test_a_step_can_be_done_and_say_so_with_another_code() -> None:
    """``mph deliver`` ends with 3 when it made the file and a player may not read its tags."""
    runner = Held(says={"deliver": Result(3, "delivered x.zip\n")})
    runner.go.release(9)
    jobs = Jobs(runner, MPH)
    jobs.start(A, [replace(step("deliver"), fine=(0, 3)), step("cover")])
    assert not ended(jobs, A).failed and runner.started == ["deliver", "cover"]
    jobs.start(B, [step("deliver"), step("cover")])
    assert ended(jobs, B).failed and runner.started[2:] == ["deliver"]


@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-APP-18")
def test_a_page_never_shows_a_stack_trace(caplog: pytest.LogCaptureFixture) -> None:
    runner = Held(says={"deliver": Result(1, f"rendering\n{TRACED}")})
    runner.go.release(9)
    jobs = Jobs(runner, MPH)
    jobs.start(A, [step("deliver")])
    assert ended(jobs, A).said == ("rendering", "ValueError: boom")
    assert "File x, line 1" in caplog.text


@pytest.mark.req("REQ-APP-26")
def test_a_job_that_breaks_says_so_and_the_next_one_runs(caplog: pytest.LogCaptureFixture) -> None:
    class Broken(Held):
        def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
            if "BM-A" in argv:
                raise OSError("no more processes")
            return super().follow(argv, said)

    runner = Broken()
    runner.go.release(9)
    jobs = Jobs(runner, MPH)
    with caplog.at_level(logging.ERROR, "mph.app"):
        jobs.start(A, [step("deliver", "BM-A")])
        assert ended(jobs, A) == Progress("", (BROKE,), 0, ended=True, failed=True, why=BROKE)
    assert "no more processes" in caplog.text
    jobs.start(B, [step("deliver", "BM-B")])
    assert not ended(jobs, B).failed


@pytest.mark.req("REQ-APP-26")
def test_the_command_is_a_real_one_that_says_what_it_does() -> None:
    talks = "for n in range(20): print('line', n)\nraise SystemExit('why')"
    jobs = Jobs(SubprocessRunner(20), (sys.executable, "-u", "-c", talks))  # as Booth runs mph
    jobs.start(A, [step("deliver")])
    found = ended(jobs, A)
    assert found.failed and len(found.said) == SHOWN and found.last == "why"
    gone = Jobs(SubprocessRunner(20), ("/no/such/program",))
    gone.start(A, [step("deliver")])
    assert ended(gone, A).last == "not found: /no/such/program"


@pytest.mark.req("REQ-APP-26")
def test_what_a_job_makes_says_whether_it_was_made() -> None:
    """Its command can end with a failed check and have made it, or say that it made it when
    nothing is there. What is there when its turn comes isn't made once more."""
    there: set[Key] = set()
    heard: list[bool] = []

    def made(key: Key, done: bool) -> bool:
        heard.append(done)
        return key in there

    class Makes(Held):
        def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
            found = super().follow(argv, said)
            if "BM-A" in argv:
                there.add(A)
            return found

    runner = Makes(says={"bench": Result(1, "FAIL\n"), "cover": Result(0)})
    runner.go.release(9)
    jobs = Jobs(runner, MPH, made=made)
    jobs.start(A, [step("bench", "BM-A")])
    assert not ended(jobs, A).failed and heard == [False, False]
    jobs.start(A, [step("bench", "BM-A")])
    assert not ended(jobs, A).failed and runner.started == ["bench BM-A"]
    jobs.start(B, [step("cover", "BM-B")])
    assert ended(jobs, B).failed and heard == [False, False, False, False, True]


# --- the line: taking a job off, and hearing that one ended (REQ-APP-20, #112) ------------------


@pytest.mark.req("REQ-APP-20")
def test_a_job_that_waits_can_be_taken_off_but_one_that_runs_cant() -> None:
    runner = Held()
    jobs = Jobs(runner, MPH)
    jobs.start(A, [step("deliver", "BM-A")])
    jobs.start(B, [step("deliver", "BM-B")])
    until(jobs, A, lambda found: found.doing != "")
    assert [(w.key, w.before, bool(w.doing)) for w in jobs.line()] == [(A, 0, True), (B, 1, False)]
    assert not jobs.take_off(A)  # it runs
    assert jobs.take_off(B)
    assert not jobs.take_off(B)  # it is gone
    assert jobs.look(B) is None and [w.key for w in jobs.line()] == [A]
    runner.go.release()
    ended(jobs, A)
    time.sleep(0.05)
    assert runner.started == ["deliver BM-A"]  # what was taken off never ran
    assert jobs.line() == ()
    assert jobs.start(B, [step("deliver", "BM-B")])  # and it can be asked for again
    runner.go.release()
    ended(jobs, B)


@pytest.mark.req("REQ-APP-26")
def test_the_end_of_each_job_is_heard_with_what_it_was() -> None:
    heard: list[Ending] = []
    runner = Held(says={"cover": Result(1, "drawing\nno network\n")})
    jobs = Jobs(runner, MPH, on_end=heard.append)
    about = About("Drawing covers for X", "The covers for X are drawn", "Couldn't draw", "/x")
    jobs.start(A, [step("cover", "BM-A")], about)
    jobs.start(B, [step("deliver", "BM-B")])
    assert [w.about for w in jobs.line()] == [
        about,
        About("doing deliver", "BM-B: done", "BM-B: failed", ""),  # said for it
    ]
    runner.go.release(2)
    ended(jobs, B)
    deadline = time.monotonic() + 10
    while len(heard) < 2:
        assert time.monotonic() < deadline
        time.sleep(0.005)
    first, second = heard
    assert (first.key, first.about, first.failed, first.why) == (A, about, True, "no network")
    assert first.steps == (step("cover", "BM-A"),)  # what trying it again runs
    assert (second.key, second.failed, second.why) == (B, False, "")


@pytest.mark.req("REQ-APP-26")
def test_a_job_still_ends_when_its_end_cant_be_kept(caplog: pytest.LogCaptureFixture) -> None:
    def broken(_: Ending) -> None:
        raise OSError("the disk is full")

    runner = Held()
    jobs = Jobs(runner, MPH, on_end=broken)
    jobs.start(A, [step("deliver", "BM-A")])
    jobs.start(B, [step("deliver", "BM-B")])
    runner.go.release(2)
    assert not ended(jobs, B).failed  # the next one ran
    assert ended(jobs, A).ended
    assert "couldn't note that a job ended" in caplog.text
