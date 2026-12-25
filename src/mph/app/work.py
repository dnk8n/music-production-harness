"""Long work as the views show it (spec/components/companion-app.md, REQ-APP-20, REQ-APP-26,
REQ-UX-01, REQ-UX-08; issue #112): the line of jobs, what ended, the header's line, and a
render asked for from a take's page.

``Now`` is how it all stands at one moment, made once for each answer, so that a view
never says two different things of the same job.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from mph.app.ended import Ended, Log
from mph.app.jobs import About, Jobs, Key, Step, Waiting

RENDER = "render"  # the kind of job that renders a take (REQ-APP-20)
WORK = "/work"  # the header's line, asked for again while work goes on
ASK_S = 1  # how often a view asks while work goes on (REQ-APP-26)


@dataclass(frozen=True, slots=True)
class Now:
    """The long work there is, at one moment."""

    line: tuple[Waiting, ...] = ()  # the job that runs, then those that wait
    unseen: tuple[Ended, ...] = ()  # what ended and hasn't been opened, newest first
    newest: tuple[Ended, ...] = ()  # each key's last ended job, seen or not

    def waiting(self, key: Key) -> Waiting | None:
        return next((job for job in self.line if job.key == key), None)

    def failed(self, key: Key) -> Ended | None:
        """The key's last job, when it failed and nothing has been asked for since."""
        if self.waiting(key) is not None:
            return None
        last = next((ended for ended in self.newest if ended.key == key), None)
        return last if last is not None and last.failed else None


class Work:
    """Booth's long work: the jobs, and what is kept of those that ended."""

    def __init__(self, jobs: Jobs, log: Log) -> None:
        self.jobs = jobs
        self.log = log

    def now(self) -> Now:
        """How it stands. The line is read before what ended, so a job that ends in
        between shows as ended, never as gone (REQ-APP-26)."""
        line = self.jobs.line()
        unseen = self.log.unseen()
        return Now(line, unseen, self.log.newest())

    def again(self, n: int) -> bool:
        """Tries a job that failed again: the same commands join the line once more. Only
        its key's last job can be, while nothing has been asked of that key since."""
        ended = self.log.get(n)
        last = self.now().failed(ended.key) if ended is not None else None
        if ended is None or last is None or last.n != n:
            return False
        started = self.jobs.start(ended.key, ended.steps, ended.about)
        if started:
            self.log.seen(n)
        return started


# --- a take's render (REQ-APP-20, REQ-UX-08) --------------------------------------------------


def render_key(benchmark_id: str, take: str) -> Key:
    return (RENDER, f"{benchmark_id}?take={take}")


def render_about(benchmark_id: str, take: str, href: str) -> About:
    named = f"{benchmark_id}, {take}"
    return About(f"Rendering {named}", f"{named} is rendered", f"Couldn't render {named}", href)


def render_step(words: Sequence[str]) -> Step:
    """``mph bench render``, as the take's page shows it for the terminal: its master
    alone (REQ-BEN-26), forced when it was rendered before (REQ-BEN-14)."""
    return Step(tuple(words), "Rendering")


# --- the header's line (REQ-APP-26) -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Line:
    """What the header says of long work: what runs, or the newest that ended."""

    said: str  # "" when there is nothing to say
    href: str = ""
    more: str = ""  # "2 more wait"
    going: bool = False  # it asks again every second while work goes on
    failed: bool = False
    seen: int = 0  # the ended job that opening the link marks as seen
    ended: int = 0  # how many jobs have ended, so that a view can look again when one does

    @property
    def seen_address(self) -> str:
        return notice_href(self.seen, "seen") if self.seen else ""


def line_of(now: Now) -> Line:
    """The header's line: the job that runs, else the newest one that ended unseen."""
    ended = max((e.n for e in now.newest), default=0)
    if now.line:
        first, rest = now.line[0], len(now.line) - 1
        more = f"{rest} more wait{'s' if rest == 1 else ''}" if rest else ""
        said = first.about.doing if first.doing else f"Waiting to start: {first.about.doing}"
        return Line(said, first.about.href, more, going=True, ended=ended)
    if not now.unseen:
        return Line("", ended=ended)
    newest = now.unseen[0]
    others = len(now.unseen) - 1
    more = f"{others} more in the Inbox" if others else ""
    return Line(
        newest.said, newest.about.href, more, failed=newest.failed, seen=newest.n, ended=ended
    )


# --- the Inbox's part (REQ-UX-01) -------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Queued:
    """A job in the line, as the Inbox lists it."""

    said: str  # what it does: "Rendering BM-DEMO-02, renoise"
    href: str
    doing: str  # what it does now, in its command's words; "" while it waits
    place: str  # "Runs now", "Next", "3rd in the line"
    kind: str  # with ``subject``, what Take off sends, while it waits
    subject: str
    running: bool
    off: str = "/work/off"  # where Take off posts


@dataclass(frozen=True, slots=True)
class Notice:
    """Work that ended, as the Inbox lists it, until it is opened or taken off."""

    n: int
    said: str
    href: str
    at: str  # when it ended, in words
    at_iso: str
    failed: bool
    show: str = ""  # the address that shows a release in the Finder
    again: str = ""  # the address that tries it again
    seen: str = ""  # the address that takes it off


def place_of(before: int) -> str:
    if before == 0:
        return "Runs now"
    if before == 1:
        return "Next"
    return f"{_ordinal(before + 1)} in the line"


def _ordinal(n: int) -> str:
    tens = n % 100
    end = "th" if 10 <= tens <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")  # noqa: PLR2004
    return f"{n}{end}"


def queued(line: Sequence[Waiting]) -> tuple[Queued, ...]:
    return tuple(
        Queued(
            job.about.doing,
            job.about.href,
            job.last if job.doing else "",
            place_of(job.before),
            *job.key,
            running=job.before == 0,
        )
        for job in line
    )


TAKE_OFF = "/work/off"  # takes a job that waits off the line: its kind and subject, posted


def notice_href(n: int, what: str) -> str:
    """Where a notice's buttons post: ``seen``, ``again`` or ``show``."""
    return f"/work/ended/{n}/{what}"
