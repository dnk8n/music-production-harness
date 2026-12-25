"""Long work beside the app (spec/components/companion-app.md, REQ-APP-26).

What takes longer than a page may, such as a release, six covers or a take's stems, runs
as an ``mph`` command of its own, the one that does the same in a terminal. One worker runs
them in turn, and a page asks how its job goes. What comes of a job is in the files its
command leaves, so nothing here has to outlive the app.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field

from mph.proc import Result, Runner

LOG = logging.getLogger("mph.app")
SHOWN = 6  # of a command's own words, the last lines are what a page shows
BROKE = "Something went wrong. The details are in data_dir/logs/app.log."
TRACE = "Traceback (most recent call last)"
Key = tuple[str, str]  # what a job is, and what it is for: a benchmark, or a take of one


@dataclass(frozen=True, slots=True)
class Step:
    """One ``mph`` command of a job."""

    words: tuple[str, ...]  # after ``mph``
    doing: str  # what it does, for the page
    needed: bool = True  # whether the job has failed when this can't be done
    fine: tuple[int, ...] = (0,)  # the exit codes that say it was done


@dataclass(frozen=True, slots=True)
class Progress:
    """How a job stands."""

    doing: str  # what it does now; "" while it waits, and when it has ended
    said: tuple[str, ...]  # the last of its command's own words
    before: int  # jobs that go first
    ended: bool
    failed: bool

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


def work(kind: str, how: Progress, address: str) -> Work:
    ahead = f"Waiting for {how.before} other job{'s' if how.before > 1 else ''} to end"
    return Work(kind, how.doing or (ahead if how.before else "Starting"), how.last, address)


@dataclass(slots=True)
class _Job:
    steps: tuple[Step, ...]
    doing: str = ""
    said: deque[str] = field(default_factory=lambda: deque(maxlen=SHOWN))
    ended: bool = False
    failed: bool = False


class Jobs:
    """The long work there is, one job at a time."""

    def __init__(self, runner: Runner, mph: Sequence[str]) -> None:
        """``mph`` starts this very mph, with the config the app has."""
        self._runner = runner
        self._mph = tuple(mph)
        self._lock = threading.Lock()
        self._line: queue.SimpleQueue[_Job] = queue.SimpleQueue()
        self._jobs: dict[Key, _Job] = {}  # each key's last one, in the order they were asked for
        self._worker: threading.Thread | None = None

    def start(self, key: Key, steps: Sequence[Step]) -> bool:
        """Puts a job in the line, unless its key has one there already."""
        with self._lock:
            before = self._jobs.get(key)
            if before is not None and not before.ended:
                return False
            job = _Job(tuple(steps))
            self._jobs.pop(key, None)  # it goes last
            self._jobs[key] = job
            if self._worker is None:
                self._worker = threading.Thread(target=self._work, name="booth-jobs", daemon=True)
                self._worker.start()
        self._line.put(job)
        return True

    def look(self, key: Key) -> Progress | None:
        """How a key's last job stands, or None when it hasn't had one."""
        with self._lock:
            job = self._jobs.get(key)
            return None if job is None else self._stands(job)

    def every(self, kind: str) -> dict[str, Progress]:
        """How the last jobs of a kind stand, by what each is for."""
        with self._lock:
            return {what: self._stands(job) for (k, what), job in self._jobs.items() if k == kind}

    def _stands(self, job: _Job) -> Progress:
        waiting = [other for other in self._jobs.values() if not other.ended]
        before = 0 if job.ended else waiting.index(job)
        return Progress(job.doing, tuple(job.said), before, job.ended, job.failed)

    def _work(self) -> None:
        while True:
            job = self._line.get()
            failed = True
            try:
                failed = not all(self._did(job, step) for step in job.steps)
            except Exception:  # a page waits for its end, whatever happened
                LOG.exception("a job broke")
                self._hear(job, BROKE)
            with self._lock:
                job.doing, job.ended, job.failed = "", True, failed

    def _did(self, job: _Job, step: Step) -> bool:
        """Runs a step; False when the job can't go on."""
        with self._lock:
            job.doing = step.doing
        done = self._runner.follow([*self._mph, *step.words], lambda line: self._hear(job, line))
        if done.code in step.fine:
            return True
        LOG.error("mph %s ended with %s:\n%s", " ".join(step.words), done.code, _all_of(done))
        for line in done.stderr.splitlines():  # it couldn't start, or took too long
            self._hear(job, line)
        return not step.needed

    def _hear(self, job: _Job, line: str) -> None:
        """Keeps a line of a command's words. Of a stack trace the page has only the end,
        which says what went wrong (REQ-APP-18); all of it is in the log."""
        with self._lock:
            if not line.strip():
                return
            if job.said and job.said[-1].startswith(TRACE) and line[0] != " ":
                job.said.pop()
            if not (job.said and job.said[-1].startswith(TRACE)):
                job.said.append(line.strip())


def _all_of(done: Result) -> str:
    return f"{done.stdout}\n{done.stderr}".strip()
