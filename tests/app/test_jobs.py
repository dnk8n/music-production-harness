"""Long work beside the app (spec/components/companion-app.md, REQ-APP-26)."""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

import pytest

from mph.app.jobs import BROKE, SHOWN, Jobs, Progress, Step, Work, work
from mph.proc import Result, SubprocessRunner
from tests.fakes import FakeRunner

MPH = ("python", "-m", "mph.cli")
A, B = ("release", "BM-A"), ("release", "BM-B")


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
def test_a_kind_of_job_can_be_looked_at_as_a_whole() -> None:
    """So a page reads how its jobs stand before it reads what they leave."""
    runner = Held()
    jobs = Jobs(runner, MPH)
    stems = ("stems", "BM-A renoise")
    for key in (A, B, stems):
        jobs.start(key, [step("bench")])
    until(jobs, A, lambda found: bool(found.doing))
    assert jobs.every("stems") == {"BM-A renoise": jobs.look(stems)}
    assert set(jobs.every("release")) == {"BM-A", "BM-B"} and jobs.every("covers") == {}
    runner.go.release(3)
    ended(jobs, stems)
    assert all(found.ended for found in jobs.every("release").values())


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
    assert failed.failed and failed.last == "not delivered: no room"
    assert runner.started == ["deliver"]
    assert "no room" in caplog.text  # the log has all of it
    jobs.start(B, [step("cover", needed=False), step("bench")])
    assert not ended(jobs, B).failed
    assert runner.started[1:] == ["cover", "bench"]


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
    trace = "Traceback (most recent call last):\n  File x, line 1\n    boom()\nValueError: boom\n"
    runner = Held(says={"deliver": Result(1, f"rendering\n{trace}")})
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
        assert ended(jobs, A) == Progress("", (BROKE,), 0, ended=True, failed=True)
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
