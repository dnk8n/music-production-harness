"""The Inbox (spec/components/companion-app.md, REQ-UX-01, REQ-UX-07; issue #112): what
needs Dean now.

Takes waiting for Dean's ear come first, so that Tab reaches the first of them: those
rendered again since they were rated (REQ-FBK-06), then those never rated, newest first.
Then the line of long work, what of it ended, the open ideas and the doctor's problems,
and the takes that wait for an agent (REQ-QRY-12).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Protocol

from mph.app import health, views, work
from mph.app.ended import Ended
from mph.app.views import Badge, Frame, Library, Paging
from mph.app.work import Notice, Now, Queued
from mph.bench import feedback, ideas, projects, ratings

SECTION = "inbox"
INBOX = "/"
PROGRESS = "/inbox/progress"  # the line, asked for every second while work goes on
NOTES_SHOWN = 160  # characters of Dean's note on a take waiting for an agent
RELEASE = "release"  # Finalize's kinds of work (mph.app.finalize)
PRUNED = Badge("none", "audio pruned", "Playing it renders it first")


class Looks(Protocol):
    """How the doctor's last check stands (``health.Checkup``)."""

    def look(self) -> tuple[health.Checked | None, bool, str]: ...


@dataclass(frozen=True, slots=True)
class TakeLine:
    """A take, as the Inbox lists it: where it is, why it is here, and a link to it."""

    project: str
    benchmark: str  # its id
    title: str  # the benchmark's
    take: str
    href: str  # the benchmark, with this take chosen
    badges: tuple[Badge, ...]  # why it is here, and whether its audio was pruned
    when: str  # when it was rendered, in words
    when_iso: str
    notes: str = ""  # Dean's note on it, for a take that waits for an agent


@dataclass(frozen=True, slots=True)
class InboxWork:
    """The Inbox's part for long work: the line, and what ended (REQ-UX-01, steps 3 and 4).
    While work goes on it asks every second how it goes, and once the line is empty it
    shows the whole Inbox again, since what ended may have made a take to hear."""

    queue: tuple[Queued, ...]
    ended: tuple[Notice, ...]
    progress: str = PROGRESS
    back: str = INBOX  # what its buttons show again
    kind: str = "inbox"

    @property
    def going(self) -> bool:
        return bool(self.queue)

    @property
    def address(self) -> str:
        return self.progress


@dataclass(frozen=True, slots=True)
class InboxView:
    frame: Frame
    to_hear: tuple[TakeLine, ...]
    hear_count: str  # "3 takes wait for your ear."
    paging: Paging | None
    work: InboxWork
    ideas: str  # "2 open ideas"
    health: str  # "No problems", "3 problems", "Checking…"
    for_agents: tuple[TakeLine, ...]
    agents_cut: str  # "The newest 50 of 61", or "" when they are all there

    @property
    def nothing(self) -> bool:
        """Nothing waits for Dean: every take is heard, and no work goes on or ended."""
        return not (self.to_hear or self.work.queue or self.work.ended)


def inbox_view(
    lib: Library,
    now: Now,
    checkup: Looks,
    *,
    page: int = 1,
    can_show: bool = False,
) -> InboxView:
    with lib.connect() as conn:
        listed = feedback.listing(lib.renders, conn)
        found = ideas.every(conn)
    known = ideas.known(listed, projects.current().specced())
    again, unrated, waiting = _takes(listed, lib)
    hear = [*again, *unrated]
    rows, paging = views.paged(hear, page, lambda n: views.with_page(INBOX, n))
    for_agents, agents_cut = views.newest(waiting)
    opened = len(ideas.open_ideas(found, known))
    return InboxView(
        Frame("Inbox", SECTION),
        rows,
        _hear_count(len(hear)),
        paging,
        work_part(lib, now, page=paging.number if paging else 1, can_show=can_show),
        f"{opened} open idea{'' if opened == 1 else 's'}",
        _health(checkup),
        for_agents,
        agents_cut,
    )


def work_part(lib: Library, now: Now, *, page: int = 1, can_show: bool = False) -> InboxWork:
    """The line and what ended, without the rest: what the part asks for every second.
    ``page`` is the Inbox's page that is open, which it and its buttons come back to."""
    ended = tuple(notice(e, lib, can_show=can_show) for e in now.unseen)
    asks, back = (views.with_page(address, page) for address in (PROGRESS, INBOX))
    return InboxWork(work.queued(now.line), ended, asks, back)


def _takes(
    listed: Sequence[Mapping[str, Any]], lib: Library
) -> tuple[list[TakeLine], list[TakeLine], list[TakeLine]]:
    """The takes rendered again since they were rated, those never rated, and those that
    wait for an agent, each newest first."""
    again: list[TakeLine] = []
    unrated: list[TakeLine] = []
    waiting: list[TakeLine] = []
    for bench in listed:
        for take in bench["takes"]:
            report, rating = take["report"], take["rating"]
            if not report or not take.get("in_checkout", True):
                continue
            if rating and rating["rendered_again"]:
                said = f"Rendered again since you rated it {views.star_words(rating['stars'])}"
                again.append(_line(bench, take, lib, Badge("mid", said)))
            elif take["state"] == ratings.UNRATED:
                unrated.append(_line(bench, take, lib, Badge("none", "Not rated yet")))
            elif take["state"] == ratings.UNRESOLVED:
                stars = views.star_words(rating["stars"]) if rating else "no stars"
                notes = " ".join(str(rating.get("notes") or "").split()) if rating else ""
                line = _line(bench, take, lib, Badge("mid", f"Unresolved, {stars}"))
                waiting.append(_with_notes(line, notes))
    return (
        sorted(again, key=_rendered, reverse=True),
        sorted(unrated, key=_rendered, reverse=True),
        sorted(waiting, key=_rendered, reverse=True),
    )


def _line(bench: Mapping[str, Any], take: Mapping[str, Any], lib: Library, why: Badge) -> TakeLine:
    report = take["report"]
    rendered = str(report.get("rendered_at", ""))
    pruned = (PRUNED,) if not report.get("on_disk", True) else ()
    return TakeLine(
        str(bench["project"]),
        str(bench["id"]),
        str(bench["title"]),
        str(take["name"]),
        views.benchmark_href(str(bench["id"]), str(take["name"])),
        (why, *pruned),
        views.when(rendered, lib.tz),
        rendered,
    )


def _with_notes(line: TakeLine, notes: str) -> TakeLine:
    clipped = notes if len(notes) <= NOTES_SHOWN else f"{notes[: NOTES_SHOWN - 1].rstrip()}…"
    return replace(line, notes=clipped)


def _rendered(line: TakeLine) -> str:
    return line.when_iso


def _hear_count(n: int) -> str:
    if not n:
        return ""
    return f"{n} take{' waits' if n == 1 else 's wait'} for your ear."


def _health(checkup: Looks) -> str:
    last, going, broke = checkup.look()
    if broke and last is None:
        return "The check broke"
    if last is None:
        return "Checking…" if going else "Not checked yet"
    n = health.problems(last.report)
    return "No problems" if not n else f"{n} problem{'' if n == 1 else 's'}"


def notice(ended: Ended, lib: Library, *, can_show: bool) -> Notice:
    """Work that ended, with what can be done with it from the Inbox."""
    shows = can_show and ended.key[0] == RELEASE and not ended.failed
    return Notice(
        ended.n,
        ended.said,
        ended.about.href,
        views.when(ended.at, lib.tz),
        ended.at,
        ended.failed,
        show=work.notice_href(ended.n, "show") if shows else "",
        again=work.notice_href(ended.n, "again") if ended.failed else "",
        seen=work.notice_href(ended.n, "seen"),
    )
