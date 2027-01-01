"""Long work beside the app (spec/components/companion-app.md, REQ-APP-26, REQ-APP-20).

What takes longer than a page may, such as a release, six covers, a take or its stems, runs
as an ``mph`` command of its own, the one that does the same in a terminal. One worker runs
them in turn, a job that hasn't started can be taken off, and a page asks how its job goes.
What comes of a job is in the files its command leaves; that it ended, and how, goes to
``on_end``, which keeps it for the Inbox (``mph.app.ended``).
"""

from __future__ import annotations

import logging
import queue
import re
import threading
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from mph.proc import Result, Runner

LOG = logging.getLogger("mph.app")
SHOWN = 6  # of a command's own words, the last lines are what a page shows
LONGEST_WHY = 700  # characters of a reason, which can have a program's last words in it
BROKE = "Something went wrong. The details are in data_dir/logs/app.log."
STOPPED = "something stopped it before it was done"
TRACE = "Traceback (most recent call last)"
# What a command's words begin with to say whom they are about, or that it wasn't done: what
# a page says itself beside them ("BM-DRUM-01 [renoise]: Renoise isn't open").
WHOSE = re.compile(r"^(?:\S+ \[[^\]]*\]|not delivered|not offered): ")
NOT_SAID = "it stopped without saying why"
Key = tuple[str, str]  # what a job is, and what it is for: a benchmark, or a take of one


@dataclass(frozen=True, slots=True)
class Step:
    """One ``mph`` command of a job."""

    words: tuple[str, ...]  # after ``mph``
    doing: str  # what it does, for the page
    needed: bool = True  # whether the job has failed when this can't be done
    fine: tuple[int, ...] = (0,)  # the exit codes that say it was done


@dataclass(frozen=True, slots=True)
class About:
    """What a job is, in words, and where it is shown: for the header and the Inbox."""

    doing: str  # while it goes on or waits: "Finalizing Acid clave"
    done: str  # once it is done: "Acid clave is finalized"
    failed: str  # once it has failed: "Couldn't finalize Acid clave"
    href: str  # the view it is shown on


@dataclass(frozen=True, slots=True)
class Waiting:
    """A job in the line: the one that runs, or one that waits its turn."""

    key: Key
    about: About
    doing: str  # what it does now; "" while it waits
    last: str  # the last of its command's own words
    before: int  # jobs that go first


@dataclass(frozen=True, slots=True)
class Progress:
    """How a job stands."""

    doing: str  # what it does now; "" while it waits, and when it has ended
    said: tuple[str, ...]  # the last of its command's own words
    before: int  # jobs that go first
    ended: bool
    failed: bool
    why: str = ""  # it failed, in its command's own words

    @property
    def last(self) -> str:
        return self.said[-1] if self.said else ""


@dataclass(frozen=True, slots=True)
class Work:
    """A job that goes on, as its page shows it."""

    kind: str
    doing: str
    last: str  # of its command's own words
    address: str  # to ask how it goes


def work(kind: str, how: Progress | Waiting, address: str) -> Work:
    ahead = f"Waiting for {how.before} other job{'s' if how.before > 1 else ''} to end"
    return Work(kind, how.doing or (ahead if how.before else "Starting"), how.last, address)


@dataclass(slots=True)
class _Job:
    key: Key
    steps: tuple[Step, ...]
    about: About
    doing: str = ""
    said: deque[str] = field(default_factory=lambda: deque(maxlen=SHOWN))
    last: str = ""  # what its command said last
    matter: str = ""  # and last of whom it is about, or of what went wrong
    on_it: bool = False  # and its next line goes on with that
    started: bool = False
    off: bool = False  # taken off the line before it started
    ended: bool = False
    failed: bool = False

    @property
    def why(self) -> str:
        """Why it failed, if it did: not simply its command's last words, which can be about
        something else, as ``mph bench render`` ends with where to listen."""
        return self.matter or self.last or NOT_SAID


@dataclass(frozen=True, slots=True)
class Ending:
    """A job that has ended, as ``on_end`` hears of it."""

    key: Key
    about: About
    steps: tuple[Step, ...]
    failed: bool
    why: str  # it failed, in its command's own words; "" when it didn't


def _nowhere(_: Ending) -> None:
    return None


def _as_said(_: Key, done: bool) -> bool:
    return done


class Jobs:
    """The long work there is, one job at a time."""

    def __init__(
        self,
        runner: Runner,
        mph: Sequence[str],
        on_end: Callable[[Ending], object] = _nowhere,
        made: Callable[[Key, bool], bool] = _as_said,
    ) -> None:
        """``mph`` starts this very mph, with the config the app has. ``made`` says whether
        what a job makes is there, by its key and whether its command has done it."""
        self._runner = runner
        self._mph = tuple(mph)
        self._on_end = on_end
        self._made = made
        self._lock = threading.Lock()
        self._line: queue.SimpleQueue[_Job] = queue.SimpleQueue()
        self._jobs: dict[Key, _Job] = {}  # each key's last one, in the order they were asked for
        self._worker: threading.Thread | None = None

    def start(self, key: Key, steps: Sequence[Step], about: About | None = None) -> bool:
        """Puts a job in the line, unless its key has one there already."""
        said = about or About(steps[0].doing, f"{key[1]}: done", f"{key[1]}: failed", "")
        with self._lock:
            before = self._jobs.get(key)
            if before is not None and not before.ended:
                return False
            job = _Job(key, tuple(steps), said)
            self._jobs.pop(key, None)  # it goes last
            self._jobs[key] = job
            if self._worker is None:
                self._worker = threading.Thread(target=self._work, name="booth-jobs", daemon=True)
                self._worker.start()
        self._line.put(job)
        return True

    def take_off(self, key: Key) -> bool:
        """Takes a job that hasn't started off the line (REQ-APP-20); False when there is
        none, or it has started."""
        with self._lock:
            job = self._jobs.get(key)
            if job is None or job.started or job.ended:
                return False
            job.off = True
            del self._jobs[key]
            return True

    def line(self) -> tuple[Waiting, ...]:
        """The job that runs, then those that wait, in turn."""
        with self._lock:
            waiting = [job for job in self._jobs.values() if not job.ended]
            return tuple(
                Waiting(job.key, job.about, job.doing, job.said[-1] if job.said else "", n)
                for n, job in enumerate(waiting)
            )

    def look(self, key: Key) -> Progress | None:
        """How a key's last job stands, or None when it hasn't had one."""
        with self._lock:
            job = self._jobs.get(key)
            if job is None:
                return None
            waiting = [other for other in self._jobs.values() if not other.ended]
            before = 0 if job.ended else waiting.index(job)
            why = job.why if job.failed else ""
            return Progress(job.doing, tuple(job.said), before, job.ended, job.failed, why)

    def _work(self) -> None:
        while True:
            job = self._line.get()
            with self._lock:
                if job.off:
                    continue
                job.started = True
            failed = True
            try:
                failed = not self._ran(job)
            except Exception:  # a page waits for its end, whatever happened
                LOG.exception("a job broke")
                self._hear(job, BROKE, new=True)
            why = job.why if failed else ""
            try:  # noted before it leaves the line, so that it is always in one of the two
                self._on_end(Ending(job.key, job.about, job.steps, failed, why))
            except Exception:  # what ended stays shown where it is; only the note is lost
                LOG.exception("couldn't note that a job ended")
            with self._lock:
                job.doing, job.ended, job.failed = "", True, failed

    def _ran(self, job: _Job) -> bool:
        """Runs a job; False when it failed. What it makes may be there when its turn comes,
        and then nothing runs."""
        if self._made(job.key, False):
            return True
        done = all(self._did(job, step) for step in job.steps)
        return self._made(job.key, done)

    def _did(self, job: _Job, step: Step) -> bool:
        """Runs a step; False when the job can't go on."""
        with self._lock:
            job.doing, job.last, job.matter, job.on_it = step.doing, "", "", False
        done = self._runner.follow([*self._mph, *step.words], lambda line: self._hear(job, line))
        if done.code in step.fine:
            return True
        LOG.error("mph %s ended with %s:\n%s", " ".join(step.words), done.code, _all_of(done))
        if ended := done.stderr or (STOPPED if done.code < 0 else ""):
            self._hear(job, ended, new=True)  # it couldn't start, took too long, or was stopped
        return not step.needed

    def _hear(self, job: _Job, line: str, *, new: bool = False) -> None:
        """Keeps a line of a command's words, and what matters if it fails: what it said last
        of whom it is about, up to an empty line, or what is ``new`` to its words. Of a stack
        trace that is the end, which says what went wrong, and a page has no more of it
        (REQ-APP-18); all of it is in the log."""
        with self._lock:
            words = line.strip()
            if not words:
                job.on_it = False
                return
            if job.said and job.said[-1].startswith(TRACE):
                if line[0] == " ":
                    return
                job.said.pop()
                new = True
            job.last = said = WHOSE.sub("", words)
            job.said.append(said)
            if new or said != words:
                job.matter, job.on_it = said, True
            elif job.on_it and not said.startswith(TRACE):
                job.matter = f"{job.matter} {said}"[:LONGEST_WHY]


def _all_of(done: Result) -> str:
    return f"{done.stdout}\n{done.stderr}".strip()
