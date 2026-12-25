"""View models: what each of Booth's views shows, as plain data
(spec/components/companion-app.md, REQ-APP-02).

Each function here turns domain data into one view: no HTTP and no HTML.
Every fact comes from the function the CLI and the query channel use
(REQ-QRY-03): takes, standings and ratings from ``mph.bench.feedback`` and
``mph.bench.ratings``, how loud a take plays from ``mph.bench.listening``,
ideas from ``mph.bench.ideas``. What is left here is choosing, counting and
wording for a page, so the templates compute nothing and the browser's
scripts compute no domain fact.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any
from urllib.parse import quote, quote_plus, urlencode

from mph import retention
from mph.app import work
from mph.app.work import Now
from mph.bench import feedback, ideas, listening, projects, ratings, releases, score
from mph.catalogue import db, provenance

APP = "Booth"
HISTORY_SHOWN = 5  # ratings shown per take; agents see them all
ENGINES = {"renoise": "Renoise", "supercollider": "SuperCollider"}
LICENCES = {  # a take's licence marker (mph.bench.kit), in words
    "licence:clear": "every sound free to share",
    "licence:private": "has sounds that aren't free to share",
}


@dataclass(frozen=True, slots=True)
class Library:
    """Where Booth's views read from: the catalogue and the data folder."""

    db_file: Path
    data_dir: Path
    tz: tzinfo | None = None  # times are shown in this zone; None: the Mac's own

    @property
    def renders(self) -> Path:
        return self.data_dir / retention.RENDERS

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """The catalogue, made if this is the first use (ratings and ideas live there)."""
        with closing(db.connect(self.db_file)) as conn:
            yield conn


# --- the frame (REQ-APP-06) ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Crumb:
    label: str
    href: str


@dataclass(frozen=True, slots=True)
class Frame:
    """What every view's frame shows: its title, its section and the way back."""

    title: str
    section: str = ""  # the navigation entry to mark as current
    crumbs: tuple[Crumb, ...] = ()

    @property
    def page_title(self) -> str:
        return f"{self.title} · {APP}"


@dataclass(frozen=True, slots=True)
class NavItem:
    key: str
    label: str
    href: str


NAV = (
    NavItem("inbox", "Inbox", "/"),
    NavItem("projects", "Projects", "/projects"),
    NavItem("ideas", "Ideas", "/ideas"),
    NavItem("health", "Health", "/health"),
)  # Briefs arrive with #79


# --- long lists (REQ-APP-15) -------------------------------------------------------------

PAGE_SIZE = 50  # items on one page of a long list


@dataclass(frozen=True, slots=True)
class Paging:
    """Where a long list is: page ``number`` of ``count``, each with its address."""

    number: int
    count: int
    shown: str  # "51 to 100 of 120"
    previous: str = ""
    following: str = ""


def paged[T](
    items: Sequence[T], number: int, href: Callable[[int], str]
) -> tuple[tuple[T, ...], Paging | None]:
    """Page ``number`` of ``items``, or all of them when they fit on one."""
    if len(items) <= PAGE_SIZE:
        return tuple(items), None
    count = -(-len(items) // PAGE_SIZE)
    number = min(max(number, 1), count)
    start = (number - 1) * PAGE_SIZE
    chunk = tuple(items[start : start + PAGE_SIZE])
    return chunk, Paging(
        number,
        count,
        f"{start + 1} to {start + len(chunk)} of {len(items)}",
        href(number - 1) if number > 1 else "",
        href(number + 1) if number < count else "",
    )


def with_page(address: str, number: int) -> str:
    """``address`` at page ``number``: the first page needs no number."""
    if number <= 1:
        return address
    return f"{address}{'&' if '?' in address else '?'}page={number}"


# --- small pieces ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Playable:
    """Something the player bar can play, with the volume to play it at."""

    src: str
    label: str  # what the player says is playing
    href: str = ""  # where it is shown
    matched: float = listening.LOUDEST  # with "Match loudness" on
    plain: float = listening.LOUDEST  # with it off
    group: str = ""  # a benchmark's takes and their parts, which keep the playhead
    key: str = ""  # which take or part of the group


@dataclass(frozen=True, slots=True)
class Badge:
    """A short status with its words: colour is never the only sign (REQ-APP-09)."""

    kind: str  # "ok", "bad", "mid" or "none": how it is coloured
    label: str
    title: str = ""  # what it means, in more words


@dataclass(frozen=True, slots=True)
class Standing:
    """How a set of takes stands (REQ-FBK-06)."""

    declared: int = 0  # takes the scores declare, rendered or not
    rendered: int = 0
    resolved: int = 0
    unresolved: int = 0
    unrated: int = 0
    again: int = 0  # rendered again since they were rated
    failing: int = 0  # rendered takes whose measurements fail

    def __add__(self, other: Standing) -> Standing:
        return Standing(*(a + b for a, b in zip(_counts(self), _counts(other), strict=True)))

    @property
    def words(self) -> str:
        parts = [
            f"{self.resolved} resolved" if self.resolved else "",
            f"{self.unresolved} unresolved" if self.unresolved else "",
            f"{self.unrated} to rate" if self.unrated else "",
            f"{self.again} rendered again since rated" if self.again else "",
        ]
        return ", ".join(p for p in parts if p) or "nothing rendered yet"

    @property
    def badges(self) -> tuple[Badge, ...]:
        found = [Badge("none", f"{self.rendered} of {_takes(self.declared)} rendered")]
        if self.rendered:
            kind = "mid" if self.unresolved or self.again else "ok" if not self.unrated else "none"
            found.append(Badge(kind, self.words))
            found.append(
                Badge("bad", f"{_takes(self.failing)} fail measurements")
                if self.failing
                else Badge("ok", "measurements pass")
            )
        return tuple(found)


def _counts(found: Standing) -> tuple[int, ...]:
    return (
        found.declared,
        found.rendered,
        found.resolved,
        found.unresolved,
        found.unrated,
        found.again,
        found.failing,
    )


def _takes(n: int) -> str:
    return f"{n} take{'' if n == 1 else 's'}"


def standing_of(benchmark: Mapping[str, Any]) -> Standing:
    """How a benchmark's takes stand: the takes its score declares, or, for one
    only another branch rendered, every take that branch rendered."""
    here = bool(benchmark.get("in_checkout", True))
    takes = [t for t in benchmark["takes"] if t.get("in_checkout", True) or not here]
    made = [t for t in takes if t["report"]]
    return Standing(
        declared=len(takes),
        rendered=len(made),
        resolved=sum(t["state"] == ratings.RESOLVED for t in made),
        unresolved=sum(t["state"] == ratings.UNRESOLVED for t in made),
        unrated=sum(t["state"] == ratings.UNRATED for t in made),
        again=sum(bool(t["rating"] and t["rating"]["rendered_again"]) for t in made),
        failing=sum(not t["report"].get("passed", True) for t in made),
    )


def listed(names: Sequence[str]) -> str:
    """Names as a person lists them: "a", "a and b", "a, b and c"."""
    if len(names) < 2:  # noqa: PLR2004 - one name, or none
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def licence_words(marker: str) -> str:
    """What a take's licence marker means, in words; an unknown one as it is."""
    return LICENCES.get(marker, marker)


def stars_text(stars: int) -> str:
    """Stars as they are drawn: ★★★★☆."""
    return "★" * stars + "☆" * (ratings.MOST - stars)


def star_words(stars: int) -> str:
    """Stars as they are said: "1 star", "4 stars"."""
    return f"{stars} star{'' if stars == 1 else 's'}"


def when(stamp: str, tz: tzinfo | None) -> str:
    """A time as Dean reads it, in the Mac's time zone: "18 Dec 2026, 17:05"."""
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return stamp
    local = moment.astimezone(tz) if moment.tzinfo else moment
    return f"{local.day} {local:%b %Y, %H:%M}"


def number(value: object) -> str:
    """A measurement as the page shows it: "1.23", "5", "-14.2"."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return str(value)
    return "n/a" if math.isnan(value) else f"{value:.2f}".rstrip("0").rstrip(".")


def _known(listed: Sequence[Mapping[str, Any]]) -> ideas.Known:
    return ideas.known(listed, projects.current().specced())


# --- ideas where they would go (REQ-UX-10, REQ-FBK-08) ---------------------------------------

IDEA_KINDS = {
    ideas.PROJECT: "Project idea",
    ideas.BENCHMARK: "Benchmark idea",
    ideas.VARIANT: "Variant idea",
}
IDEA_STATUS = {  # an idea's status, as its badge says it
    ideas.OPEN: Badge("mid", "open", "waiting to be built"),
    ideas.BUILT: Badge("ok", "built", "its project, benchmark or take exists now"),
    ideas.DROPPED: Badge("none", "dropped"),
}
ADD_IDEA = "/ideas"  # where every idea form posts


@dataclass(frozen=True, slots=True)
class IdeaWent:
    """What came of adding, dropping or bringing back an idea."""

    said: str = ""  # for the status area
    kind: str = ""  # the form that was sent, when it was refused
    parent: str = ""
    errors: Mapping[str, str] = field(default_factory=dict)  # by field: title, notes, ref, ""
    sent: Mapping[str, str] = field(default_factory=dict)  # what was typed, when refused
    added: int = 0  # the idea just added
    dropped: int = 0  # the idea just dropped, shown with Undo in its place

    @property
    def refused(self) -> bool:
        return bool(self.errors)


@dataclass(frozen=True, slots=True)
class IdeaField:
    """One thing to fill in, as ``ui.field`` draws it."""

    form: str  # the form's key
    name: str
    label: str
    value: str = ""
    hint: str = ""
    error: str = ""
    where: str = ""
    choices: tuple[str, ...] = ()
    number: bool = False
    lines: int = 1

    @property
    def key(self) -> str:
        return f"{self.form}-{self.name}"


@dataclass(frozen=True, slots=True)
class IdeaForm:
    """ "+ Project idea", "+ Benchmark idea" or "+ Variant idea", and its fields."""

    kind: str
    parent: str
    back: str  # the view it is on, shown again once it is sent
    title: IdeaField
    notes: IdeaField
    ref: IdeaField
    error: str = ""  # what is wrong with the idea, not with one of its fields
    refused: bool = False  # so it stays open on what was typed
    action: str = ADD_IDEA

    @property
    def key(self) -> str:
        return f"idea-{self.kind}"

    @property
    def summary(self) -> str:
        return f"+ {IDEA_KINDS[self.kind]}"

    @property
    def draft(self) -> str:
        return f"idea:{self.kind}:{self.parent}"


def idea_form(
    kind: str, parent: str, back: str, went: IdeaWent | None = None, suggest: str = ""
) -> IdeaForm:
    """The form for an idea of ``kind`` under ``parent``, as it was sent when it was
    refused. ``suggest`` is the id mph would fill in, when it can say it before the title
    is typed."""
    mine = went is not None and (went.kind, went.parent) == (kind, parent) and bool(went.errors)
    errors = went.errors if went is not None and mine else {}
    sent = went.sent if went is not None and mine else {}
    key = f"idea-{kind}"
    slugged = "Lower-case words joined by hyphens. Leave it empty to make one from the title."
    numbered = f"Like BM-DRUM-01. Leave it empty for {suggest or 'the next free one'}."
    hint = numbered if kind == ideas.BENCHMARK else slugged
    return IdeaForm(
        kind,
        parent,
        back,
        IdeaField(key, "title", "Title", sent.get("title", ""), error=errors.get("title", "")),
        IdeaField(
            key,
            "notes",
            "What you want, and why",
            sent.get("notes", ""),
            error=errors.get("notes", ""),
            lines=3,
        ),
        IdeaField(key, "ref", "Id (optional)", sent.get("ref", ""), hint, errors.get("ref", "")),
        errors.get("", ""),
        refused=mine,
    )


@dataclass(frozen=True, slots=True)
class IdeaItem:
    """An idea, as a list shows it."""

    n: int
    kind: str
    ref: str
    title: str
    notes: str
    badge: Badge
    where: str  # "A new benchmark in Demo drums"
    href: str  # what it became, once it is built
    added: str  # when, in words
    added_iso: str
    dropped: str = ""  # when, in words
    drop: str = ""  # the address that drops it, while it is open
    undo: str = ""  # the address that brings it back, once it is dropped
    just_added: bool = False
    just_dropped: bool = False  # Undo is shown in its place


def drop_idea_href(n: int) -> str:
    return f"/ideas/{n}/drop"


def undo_idea_href(n: int) -> str:
    return f"/ideas/{n}/undo"


def idea_items(
    chosen: Sequence[ideas.Idea],
    every: Sequence[ideas.Idea],
    known: ideas.Known,
    tz: tzinfo | None,
    went: IdeaWent | None = None,
    *,
    keep: bool = False,
) -> tuple[IdeaItem, ...]:
    """Each idea in ``chosen``. Unless ``keep``, those that aren't open are left out, but
    for the one just dropped, which keeps its place with Undo (REQ-APP-12)."""
    shown = []
    for idea in chosen:
        status = idea.status(known)
        just_dropped = went is not None and went.dropped == idea.id
        if status == ideas.OPEN or keep or just_dropped:
            shown.append(_idea_item(idea, status, every, known, tz=tz, went=went))
    return tuple(shown)


def _idea_item(
    idea: ideas.Idea,
    status: str,
    every: Sequence[ideas.Idea],
    known: ideas.Known,
    *,
    tz: tzinfo | None,
    went: IdeaWent | None,
) -> IdeaItem:
    return IdeaItem(
        idea.id,
        idea.kind,
        idea.ref,
        idea.title,
        idea.notes,
        IDEA_STATUS[status],
        idea_where(idea, known, every),
        _became(idea, known) if status == ideas.BUILT else "",
        when(idea.created_at, tz),
        idea.created_at,
        when(idea.dropped_at, tz) if idea.dropped_at else "",
        drop_idea_href(idea.id) if status == ideas.OPEN else "",
        undo_idea_href(idea.id) if status == ideas.DROPPED else "",
        just_added=went is not None and went.added == idea.id,
        just_dropped=went is not None and went.dropped == idea.id,
    )


def idea_where(idea: ideas.Idea, known: ideas.Known, every: Sequence[ideas.Idea]) -> str:
    """Where an idea would go, as people say it."""
    if idea.kind == ideas.PROJECT:
        return "A new project"
    if idea.kind == ideas.BENCHMARK:
        return f"A new benchmark in {project_name(idea.parent, known, every)}"
    above = (i.title for i in every if i.kind == ideas.BENCHMARK and i.ref == idea.parent)
    title = known.titles.get(idea.parent) or next(above, "")
    return f"A new take of {idea.parent}" + (f" {title}" if title else "")


def _became(idea: ideas.Idea, known: ideas.Known) -> str:
    if idea.kind == ideas.PROJECT:
        built = idea.ref in known.built_projects
        return project_href(idea.ref if built else ideas.slug(idea.title))
    if idea.kind == ideas.BENCHMARK:
        return benchmark_href(idea.ref)
    return benchmark_href(idea.parent, idea.ref)


def project_name(project_id: str, known: ideas.Known, every: Sequence[ideas.Idea]) -> str:
    named = (i.title for i in every if i.kind == ideas.PROJECT and i.ref == project_id)
    return known.projects.get(project_id) or next(named, project_id)


def _of_kind(every: Sequence[ideas.Idea], kind: str, parent: str) -> list[ideas.Idea]:
    return [i for i in every if i.kind == kind and (not parent or i.parent == parent)]


# --- Projects (REQ-UX-02) --------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ProjectRow:
    id: str
    name: str
    href: str
    about: str
    benchmarks: int
    standing: Standing
    ideas: int  # open benchmark ideas in it


@dataclass(frozen=True, slots=True)
class ProjectsView:
    frame: Frame
    projects: tuple[ProjectRow, ...]
    elsewhere: ProjectRow | None  # benchmarks only another branch rendered (REQ-QRY-09)
    ideas: tuple[IdeaItem, ...]  # open project ideas
    idea_form: IdeaForm
    status: str = ""  # what the last action did, for the status area


def project_href(project_id: str) -> str:
    return f"/projects/{quote(project_id)}"


def benchmark_href(benchmark_id: str, take: str = "") -> str:
    found = f"/benchmarks/{quote(benchmark_id)}"
    return f"{found}?{urlencode({'take': take})}" if take else found


def finalize_href(benchmark_id: str, take: str = "") -> str:
    address = f"/benchmarks/{quote(benchmark_id)}/finalize"
    return f"{address}?take={quote(take)}" if take else address


def projects_view(lib: Library, went: IdeaWent | None = None) -> ProjectsView:
    with lib.connect() as conn:
        listed = feedback.listing(lib.renders, conn, elsewhere=True)
        found = ideas.every(conn)
    known = _known(listed)
    open_benchmark_ideas = [i for i in ideas.open_ideas(found, known) if i.kind == ideas.BENCHMARK]
    rows: dict[str, ProjectRow] = {}
    for project in projects.current().on():
        project_id = ideas.slug(project.name)
        rows[project_id] = ProjectRow(
            project_id,
            project.name,
            project_href(project_id),
            project.about,
            0,
            Standing(),
            sum(i.parent == project_id for i in open_benchmark_ideas),
        )
    for bench in listed:
        project_id = str(bench["project_id"])
        row = rows.get(project_id) or ProjectRow(
            project_id, str(bench["project"]), project_href(project_id), "", 0, Standing(), 0
        )
        rows[project_id] = ProjectRow(
            row.id,
            row.name,
            row.href,
            row.about,
            row.benchmarks + 1,
            row.standing + standing_of(bench),
            row.ideas,
        )
    away = ideas.slug(feedback.ELSEWHERE)
    elsewhere = rows.pop(away, None)
    shown = sorted(rows.values(), key=lambda r: r.name.lower())
    return ProjectsView(
        Frame("Projects", "projects"),
        tuple(shown),
        elsewhere,
        idea_items(_of_kind(found, ideas.PROJECT, ""), found, known, lib.tz, went),
        idea_form(ideas.PROJECT, "", "/projects", went),
        went.said if went else "",
    )


# --- Project (REQ-UX-02) ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    id: str
    title: str
    href: str
    hear: str
    standing: Standing
    bars: str = ""  # a track's block: "Bars 25 to 52"
    block: bool = False  # a block of a track, listed under it


@dataclass(frozen=True, slots=True)
class ProjectView:
    frame: Frame
    id: str
    name: str
    about: str
    needs: str
    spec: str
    benchmarks: tuple[BenchmarkRow, ...]
    ideas: tuple[IdeaItem, ...]  # open benchmark ideas
    idea_form: IdeaForm
    problem: str = ""  # a score that won't load
    paging: Paging | None = None
    status: str = ""  # what the last action did, for the status area


def project_view(
    lib: Library, project_id: str, page: int = 1, went: IdeaWent | None = None
) -> ProjectView | None:
    with lib.connect() as conn:
        listed = feedback.listing(lib.renders, conn, elsewhere=True)
        found = ideas.every(conn)
    mine = [b for b in listed if b["project_id"] == project_id]
    project = next((p for p in projects.current().on() if ideas.slug(p.name) == project_id), None)
    if project is None and not mine:
        return None
    name = project.name if project else str(mine[0]["project"])
    here = project_href(project_id)
    rows, paging = paged(_in_bar_order(mine), page, lambda n: with_page(here, n))
    known = _known(listed)
    try:
        suggest = ideas.next_benchmark_id(project_id, known, found)
    except ideas.IdeaError:
        suggest = ""
    return ProjectView(
        Frame(name, "projects", (Crumb("Projects", "/projects"),)),
        project_id,
        name,
        project.about if project else "",
        project.needs if project else "",
        project.spec if project else "",
        rows,
        idea_items(_of_kind(found, ideas.BENCHMARK, project_id), found, known, lib.tz, went),
        idea_form(ideas.BENCHMARK, project_id, with_page(here, page), went, suggest),
        paging=paging,
        status=went.said if went else "",
    )


def _cuts(mine: Sequence[Mapping[str, Any]]) -> dict[str, tuple[str, int, int]]:
    """Each block's track and bars: benchmark id -> (track, first, last)."""
    found = {}
    for bench in mine:
        cut = _excerpt_of(str(bench["id"])) if bench["in_checkout"] else None
        if cut is not None:
            found[str(bench["id"])] = cut
    return found


def _in_bar_order(mine: Sequence[Mapping[str, Any]]) -> list[BenchmarkRow]:
    """A project's benchmarks by id, with a track's blocks under it in bar
    order (REQ-TRK-03)."""
    cuts = _cuts(mine)
    blocks_of: dict[str, list[Mapping[str, Any]]] = {}
    for bench in mine:
        if (cut := cuts.get(str(bench["id"]))) is not None:
            blocks_of.setdefault(cut[0], []).append(bench)
    shown: list[BenchmarkRow] = []
    tracks = {str(b["id"]) for b in mine} & set(blocks_of)
    for bench in mine:
        benchmark_id = str(bench["id"])
        if benchmark_id in cuts and cuts[benchmark_id][0] in tracks:
            continue  # listed under its track
        shown.append(_benchmark_row(bench))
        for block in sorted(blocks_of.get(benchmark_id, []), key=lambda b: cuts[b["id"]][1:]):
            first, last = cuts[str(block["id"])][1:]
            shown.append(_benchmark_row(block, f"Bars {first} to {last}", block=True))
    return shown


def _excerpt_of(benchmark_id: str) -> tuple[str, int, int] | None:
    try:
        cut = score.load(benchmark_id).excerpt
    except (score.ScoreError, projects.ProjectError):
        return None
    return None if cut is None else (cut.of, cut.first, cut.last)


def _benchmark_row(
    bench: Mapping[str, Any], bars: str = "", *, block: bool = False
) -> BenchmarkRow:
    return BenchmarkRow(
        str(bench["id"]),
        str(bench["title"]),
        benchmark_href(str(bench["id"])),
        str(bench["hear"]),
        standing_of(bench),
        bars,
        block,
    )


# --- Benchmark (REQ-UX-03 to REQ-UX-06) ------------------------------------------------


@dataclass(frozen=True, slots=True)
class TakeTab:
    name: str
    title: str
    href: str
    chosen: bool
    rendered: bool
    pruned: bool
    badges: tuple[Badge, ...]
    stars: int | None  # the rating that stands, if any
    play: Playable | None


@dataclass(frozen=True, slots=True)
class Cell:
    value: str
    passed: bool
    note: str = ""
    limit: str = ""  # shown when it differs from the row's


@dataclass(frozen=True, slots=True)
class MeasureRow:
    name: str
    limit: str  # the limit every take shares, or ""
    cells: tuple[Cell | None, ...]  # one per column; None: that take doesn't measure it


@dataclass(frozen=True, slots=True)
class Measurements:
    takes: tuple[str, ...]  # the columns: each rendered take
    rows: tuple[MeasureRow, ...]


@dataclass(frozen=True, slots=True)
class SoundRow:
    voice: str
    sound: str
    why: str
    level: str  # "+1.5 dB", or ""
    alone: Playable | None  # the sound on its own: the render's own, or the catalogue's
    stem: Playable | None  # the voice's part of the render
    alone_gone: str = ""  # what makes the sound again, when it isn't on disk now
    stem_gone: bool = False  # the render made the part, but it isn't on disk now


# What makes something a take needs again, when it isn't on disk (REQ-UX-03).
RENDER = "render"  # the render made it: rendering the take again makes it again
SCAN = "scan"  # a sample in Dean's library: scanning finds it, if it moved
REFRESH = "refresh"  # a sound mph downloaded or made: refreshing makes it again


@dataclass(frozen=True, slots=True)
class Gone:
    """Something a take needs that isn't on disk now, and the command that
    makes it again (REQ-UX-03); "" when this checkout can't."""

    key: str  # RENDER, SCAN or REFRESH
    said: str  # "2 sounds and a part aren't on disk now. Render the take again to make them:"
    command: str


@dataclass(frozen=True, slots=True)
class Saved:
    """A take's "Save a copy" and "audio only" links (REQ-FBK-09)."""

    bundle: str
    bundle_as: str
    audio: str
    audio_as: str


@dataclass(frozen=True, slots=True)
class HistoryLine:
    stars: int
    stars_text: str
    words: str  # "resolved", "unresolved by its stars", "cleared"
    when: str
    when_iso: str
    notes: str
    about: tuple[str, ...]  # "for every take", "an earlier render", ...


@dataclass(frozen=True, slots=True)
class Meaning:
    text: str
    savable: bool


@dataclass(frozen=True, slots=True)
class Outcome:
    """How Dean's last action on a form went, shown beside it (REQ-APP-13):
    what it did, or why it failed with what Dean had entered kept."""

    said: str = ""  # it worked: "Saved."
    error: str = ""  # it didn't, and why
    notes: str = ""  # what Dean had typed
    stars: int | None = None  # what Dean had chosen
    status: str | None = None


@dataclass(frozen=True, slots=True)
class RatingForm:
    action: str
    scope: str  # "take" or "all"
    take: str  # "" for every take
    score_hash: str
    stars: int  # what the form starts on: the rating that stands
    status: str | None
    clears: bool  # 0 stars with no status would clear the take's own rating
    label: str  # the Save button's words
    draft: str  # where the browser keeps what Dean types (REQ-APP-12)
    meanings: Mapping[str, Meaning]  # "4:" or "0:resolved" -> what saving it means
    notes: str = ""  # kept when a save failed
    error: str = ""  # why a save failed, shown beside the form
    said: str = ""  # what the last save did, shown beside the form

    @property
    def meaning(self) -> Meaning:
        return self.meanings[f"{self.stars}:{self.status or ''}"]

    @property
    def meanings_json(self) -> str:
        return json.dumps(
            {k: {"text": m.text, "savable": m.savable} for k, m in self.meanings.items()},
            separators=(",", ":"),
        )

    @property
    def key(self) -> str:
        """An id for the form's elements: its take, or "all"."""
        return self.take or "all"


@dataclass(frozen=True, slots=True)
class Rendering:
    """A take's render, asked for from its page (REQ-UX-08, REQ-APP-20): Render, or how
    it stands in the line, or why the last one failed."""

    action: str  # where Render posts
    take: str
    place: str = ""  # "" until it is asked for; then "Runs now", "Next", "3rd in the line"
    doing: str = ""  # its command's last words, while it runs
    failed: str = ""  # why the last one failed
    progress: str = ""  # the address its part of the page asks every second, while it waits
    kind: str = ""  # with ``subject``, what Take off sends while it waits
    subject: str = ""
    back: str = ""  # the take's own view, which Take off shows again
    off: str = work.TAKE_OFF
    benchmark: str = ""  # whose take it is, for the play button that waits for it

    @property
    def waiting(self) -> bool:
        return bool(self.place)

    @property
    def address(self) -> str:
        """What its part asks every second while it waits (REQ-APP-26)."""
        return self.progress

    @property
    def can_take_off(self) -> bool:
        return bool(self.place) and not self.doing and self.place != work.place_of(0)


@dataclass(frozen=True, slots=True)
class TakePanel:
    name: str
    title: str
    rendered: bool
    pruned: bool
    in_checkout: bool
    retired: bool
    play: Playable | None = None
    rendered_at: str = ""
    rendered_iso: str = ""
    made_from: str = ""
    engine: str = ""
    licence: str = ""
    loudness: str = ""
    badges: tuple[Badge, ...] = ()
    sounds: tuple[SoundRow, ...] = ()
    saved: Saved | None = None
    renoise: str = ""  # the song to open in Renoise, if the render made one
    renoise_error: str = ""  # why opening it failed, shown beside the button
    form: RatingForm | None = None
    history: tuple[HistoryLine, ...] = ()
    earlier: int = 0  # ratings not shown
    missing: Gone | None = None  # its audio isn't on disk: never rendered, or pruned
    gone: tuple[Gone, ...] = ()  # sounds and parts that aren't on disk now
    finalize: str = ""  # where it is made into a release (REQ-UX-18), if it can be
    rendering: Rendering | None = None  # it can be rendered here, and how that stands

    @property
    def rated(self) -> int:
        """How many ratings the take has had, shown or not."""
        return len(self.history) + self.earlier


@dataclass(frozen=True, slots=True)
class BenchmarkView:
    frame: Frame
    id: str
    title: str
    hear: str
    bpm: str
    project: str
    project_href: str
    in_checkout: bool
    tabs: tuple[TakeTab, ...]
    chosen: TakePanel | None
    measurements: Measurements
    whole: RatingForm | None
    whole_history: tuple[HistoryLine, ...]
    ideas: tuple[IdeaItem, ...]  # open variant ideas
    idea_form: IdeaForm | None  # in this checkout only: a score here takes the idea
    asked_take: str = ""  # a take asked for that the benchmark doesn't have
    status: str = ""  # what the last action did, for the status area
    back: str = ""  # this view, with its take: what a form on it shows again


@dataclass(frozen=True, slots=True)
class Missing:
    """An address that names nothing (REQ-APP-06, REQ-UX-06): what to say, and
    where to go instead."""

    frame: Frame
    said: str
    links: tuple[Crumb, ...]


def benchmark_view(
    lib: Library,
    benchmark_id: str,
    take: str = "",
    *,
    status: str = "",
    outcomes: Mapping[str, Outcome] | None = None,
    now: Now | None = None,
    went: IdeaWent | None = None,
) -> BenchmarkView | None:
    """``outcomes`` maps a form's key (a take, "all", or "renoise" for the
    Renoise button) to how Dean's last action there went; ``now`` is how long work
    stands, for a take's render (REQ-UX-08); ``went`` how an idea form went."""
    with lib.connect() as conn:
        found = feedback.benchmark(lib.renders, conn, benchmark_id)
        if found is None:
            return None
        every_idea = ideas.every(conn)
    quietest = listening.quietest(feedback.newest_reports(lib.renders))
    takes = list(found["takes"])
    names = [str(t["name"]) for t in takes]
    rendered = [t for t in takes if t["report"]]
    chosen_name = take if take in names else str((rendered or takes or [{"name": ""}])[0]["name"])
    asked = take if take and take not in names else ""
    tabs = tuple(_tab(found, t, chosen_name, quietest) for t in takes)
    chosen = next((t for t in takes if t["name"] == chosen_name), None)
    outcome = outcomes or {}
    panel = _panel(lib, found, chosen, quietest, outcome, now=now or Now()) if chosen else None
    known = ideas.known([found])
    project_href_ = project_href(str(found["project_id"]))
    here = benchmark_href(str(found["id"]), chosen_name)
    variant_ideas = _of_kind(every_idea, ideas.VARIANT, str(found["id"]))
    return BenchmarkView(
        Frame(
            f"{found['id']} {found['title']}".strip(),
            "projects",
            (Crumb("Projects", "/projects"), Crumb(str(found["project"]), project_href_)),
        ),
        str(found["id"]),
        str(found["title"]),
        str(found["hear"]),
        "" if found["bpm"] is None else number(found["bpm"]),
        str(found["project"]),
        project_href_,
        bool(found["in_checkout"]),
        tabs,
        panel,
        _measurements(rendered),
        _whole_form(found, rendered, outcome.get("all"))
        if rendered and found["in_checkout"]
        else None,
        _whole_history(found, lib.tz),
        idea_items(variant_ideas, every_idea, known, lib.tz, went),
        idea_form(ideas.VARIANT, str(found["id"]), here, went) if found["in_checkout"] else None,
        asked,
        status or (went.said if went else ""),
        here,
    )


def missing_benchmark(benchmark_id: str) -> Missing:
    """A benchmark that doesn't exist, or no longer does (REQ-UX-06)."""
    links = [Crumb("Projects", "/projects")]
    owner = next((p for p in projects.current().projects if benchmark_id in p.scores), None)
    if owner is not None:
        links.insert(0, Crumb(owner.name, project_href(ideas.slug(owner.name))))
    said = (
        f"{benchmark_id} is in {owner.name}, which is turned off or can't be read."
        if owner
        else f"There is no benchmark called {benchmark_id}, here or in another branch's renders."
    )
    return Missing(Frame("No such benchmark"), said, tuple(links))


def _playable_take(bench: Mapping[str, Any], take: Mapping[str, Any], to: float | None) -> Playable:
    report = take["report"]
    return Playable(
        render_file(bench["id"], report["score_hash"], report["files"]["delivery"]),
        f"{bench['id']} {bench['title']} · {take['name']}".strip(),
        benchmark_href(str(bench["id"]), str(take["name"])),
        listening.volume(report, to),
        listening.LOUDEST,
        str(bench["id"]),
        str(take["name"]),
    )


def render_file(benchmark_id: str, render_hash: str, name: str) -> str:
    return f"/audio/renders/{quote(benchmark_id)}/{quote(render_hash)}/{quote(name)}"


def _tab(
    bench: Mapping[str, Any], take: Mapping[str, Any], chosen: str, to: float | None
) -> TakeTab:
    report = take["report"]
    pruned = bool(report) and not report.get("on_disk", True)
    rating = take["rating"]
    return TakeTab(
        str(take["name"]),
        str(take["title"]),
        benchmark_href(str(bench["id"]), str(take["name"])),
        take["name"] == chosen,
        bool(report),
        pruned,
        _take_badges(take),
        None if rating is None or rating["state"] == ratings.UNRATED else int(rating["stars"]),
        _playable_take(bench, take, to) if report and not pruned else None,
    )


def _take_badges(take: Mapping[str, Any]) -> tuple[Badge, ...]:
    report = take["report"]
    if not report:
        return (Badge("none", take["state"]),)
    found = []
    if not take.get("in_checkout", True):
        found.append(Badge("none", "retired" if take["state"] == feedback.RETIRED else "elsewhere"))
    if report.get("trial"):
        found.append(Badge("none", "trial", "its master alone, without its parts"))
    rating = take["rating"]
    if rating is None or rating["state"] == ratings.UNRATED:
        found.append(Badge("none", "to rate", "not rated yet"))
    else:
        scope = " · for every take" if rating["scope"] == "all" else ""
        found.append(
            Badge(
                "ok" if rating["state"] == ratings.RESOLVED else "mid",
                f"{_state_words(rating)}{scope}",
                ratings.RESOLVED_THEN
                if rating["state"] == ratings.RESOLVED
                else ratings.UNRESOLVED_THEN,
            )
        )
        if rating["rendered_again"]:
            found.append(
                Badge("mid", "rendered again since rated", "listen again and rate this render")
            )
    if not report.get("on_disk", True):
        found.append(Badge("none", "audio pruned"))
    found.append(
        Badge("ok", "measurements pass")
        if report.get("passed", True)
        else Badge("bad", "measurements fail")
    )
    return tuple(found)


def _state_words(rating: Mapping[str, Any]) -> str:
    if rating["state"] == ratings.UNRATED:
        return "cleared"
    return (
        str(rating["state"])
        if rating["status_from"] == "you"
        else f"{rating['state']} by its stars"
    )


def _measurements(rendered: Sequence[Mapping[str, Any]]) -> Measurements:
    columns = list(rendered)
    names: list[str] = []
    by_take: list[dict[str, Mapping[str, Any]]] = []
    for take in columns:
        found = {str(m["name"]): m for m in take["report"].get("measurements", [])}
        by_take.append(found)
        names += [n for n in found if n not in names]
    rows = []
    for name in names:
        limits = {str(found[name].get("limit", "")) for found in by_take if name in found}
        shared = limits.pop() if len(limits) == 1 else ""
        cells = tuple(
            Cell(
                number(found[name].get("value")),
                bool(found[name].get("passed")),
                str(found[name].get("note", "")),
                "" if shared else str(found[name].get("limit", "")),
            )
            if name in found
            else None
            for found in by_take
        )
        rows.append(MeasureRow(name, shared, cells))
    return Measurements(tuple(str(t["name"]) for t in columns), tuple(rows))


def renders_href(benchmark_id: str) -> str:
    """Where a take's Render posts (REQ-UX-08)."""
    return f"/benchmarks/{quote(benchmark_id)}/renders"


def render_progress_href(benchmark_id: str, take: str) -> str:
    return f"{renders_href(benchmark_id)}/progress?{urlencode({'take': take})}"


def rendering(benchmark_id: str, take: str, now: Now) -> Rendering:
    """How a take's render stands in the line, or why the last one failed."""
    key = work.render_key(benchmark_id, take)
    action, back = renders_href(benchmark_id), benchmark_href(benchmark_id, take)
    waiting = now.waiting(key)
    if waiting is not None:
        return Rendering(
            action,
            take,
            work.place_of(waiting.before),
            waiting.last if waiting.doing else "",
            progress=render_progress_href(benchmark_id, take),
            kind=key[0],
            subject=key[1],
            back=back,
            benchmark=benchmark_id,
        )
    failed = now.failed(key)
    why = failed.why if failed else ""
    return Rendering(action, take, failed=why, back=back, benchmark=benchmark_id)


def render_words(lib: Library, benchmark_id: str, take: str) -> tuple[str, ...]:
    """The words after ``mph`` of the command that renders a take here: the one its page
    shows for the terminal (REQ-UX-08, REQ-APP-20). () when there is nothing to render: the
    take plays already, or this checkout can't render it."""
    with lib.connect() as conn:
        found = feedback.benchmark(lib.renders, conn, benchmark_id)
    chosen = next((t for t in (found or {}).get("takes", ()) if t["name"] == take), None)
    if found is None or chosen is None:
        return ()
    report = chosen["report"]
    if report and report.get("on_disk", True):
        return ()
    return _render_words(found, chosen, again=bool(report))


def _panel(
    lib: Library,
    bench: Mapping[str, Any],
    take: Mapping[str, Any],
    to: float | None,
    went: Mapping[str, Outcome],
    *,
    now: Now,
) -> TakePanel:
    benchmark_id = str(bench["id"])
    report = take["report"]
    in_checkout = bool(take.get("in_checkout", True))
    retired = take["state"] == feedback.RETIRED
    finalize = _finalize(benchmark_id, str(take["name"])) if in_checkout and not retired else ""
    if not report:
        command = _render(bench, take)
        said = _said("Not rendered yet.", command and "Render it here, or in the terminal:")
        return TakePanel(
            str(take["name"]),
            str(take["title"]),
            False,
            False,
            in_checkout,
            retired,
            missing=Gone(RENDER, said, command),
            finalize=finalize,
            rendering=rendering(benchmark_id, str(take["name"]), now) if command else None,
        )
    pruned = not report.get("on_disk", True)
    checkout = report.get("checkout") or {}
    made_from = ""
    if checkout.get("commit"):
        made_from = f"from {str(checkout['commit'])[:7]}"
        made_from += f" on {checkout['branch']}" if checkout.get("branch") else ""
        made_from += ", with uncommitted changes" if checkout.get("uncommitted") else ""
    lufs = listening.played_lufs(report)
    song = report["files"].get("project") or ""
    renoise = (
        str(song)
        if song and not pruned and feedback.project(lib.renders, benchmark_id, report["score_hash"])
        else ""
    )
    history, earlier = _take_history(bench, take, lib.tz)
    again = _render(bench, take, again=True)
    missing = None
    if pruned:
        said = _said(
            "Its audio was pruned to save space.",
            again and "Render it again here, or in the terminal:",
        )
        missing = Gone(RENDER, said, again)
    with lib.connect() as conn:
        sounds = tuple(
            _sound_row(lib, conn, bench, take, kit, to=to) for kit in report.get("kit", [])
        )
    return TakePanel(
        str(take["name"]),
        str(take["title"]),
        True,
        pruned,
        in_checkout,
        retired,
        None if pruned else _playable_take(bench, take, to),
        when(str(report.get("rendered_at", "")), lib.tz),
        str(report.get("rendered_at", "")),
        made_from,
        ENGINES.get(str(report.get("engine", "")), ""),
        licence_words(str(report.get("licence_marker", ""))),
        "" if lufs is None else f"{number(lufs)} LUFS",
        _take_badges(take),
        sounds,
        None if pruned else _saved(bench, take),
        renoise,
        went.get("renoise", Outcome()).error,
        _take_form(bench, take, went.get(str(take["name"]))),
        history,
        earlier,
        missing,
        _gone(sounds, report, _render(bench, take, again=True, parts=True), pruned=pruned),
        finalize,
        rendering(benchmark_id, str(take["name"]), now) if pruned and again else None,
    )


def _finalize(benchmark_id: str, take: str) -> str:
    """Where a mastered take is finalized; for a block of a track, its whole track's."""
    if benchmark_id not in score.available():
        return ""
    track = releases.whole_track(benchmark_id)
    has_it = take in {v.name for v in score.all_variants(track)}
    return finalize_href(track.id, take if has_it else "") if releases.mastered(track) else ""


def _sound_row(
    lib: Library,
    conn: sqlite3.Connection,
    bench: Mapping[str, Any],
    take: Mapping[str, Any],
    kit: Mapping[str, Any],
    *,
    to: float | None,
) -> SoundRow:
    report = take["report"]
    voice = str(kit.get("voice", ""))
    stem_file = f"stems/{voice}.wav"
    made_stem = stem_file in report["files"].get("stems", [])
    has_stem = made_stem and feedback.kept(lib.renders, report, stem_file)
    gain = kit.get("gain_db")
    level = f"{'+' if gain > 0 else ''}{number(gain)} dB" if isinstance(gain, int | float) else ""
    label = f"{bench['id']} · {voice}"
    alone, alone_gone = _alone(lib, conn, bench, report, kit)
    return SoundRow(
        voice,
        str(kit.get("sound", "")),
        str(kit.get("why", "")),
        level,
        alone,
        Playable(
            render_file(str(bench["id"]), str(report["score_hash"]), stem_file),
            f"{label} part of {take['name']}",
            benchmark_href(str(bench["id"]), str(take["name"])),
            listening.stem_volume(report, to, matched=True),
            listening.stem_volume(report, to, matched=False),
            str(bench["id"]),  # on the take's timeline, so it keeps the playhead
            f"{take['name']}/{voice}",
        )
        if has_stem
        else None,
        alone_gone,
        made_stem and not has_stem,
    )


def _alone(
    lib: Library,
    conn: sqlite3.Connection,
    bench: Mapping[str, Any],
    report: Mapping[str, Any],
    kit: Mapping[str, Any],
) -> tuple[Playable | None, str]:
    """A voice's sound on its own, or what makes it again when it isn't on
    disk: the sound the render made for the voice (a synth's one-shot, a
    plug-in's hit), or else the catalogue's sample. A plug-in voice's hash
    names its patch, which the catalogue doesn't have (Dean, 2026-12-19:
    BM-LTFS-05's "sound" didn't play)."""
    voice = str(kit.get("voice", ""))
    label = f"{kit.get('sound', voice)} on its own"
    own = feedback.made_sound(voice)
    if feedback.VOICE.fullmatch(voice) and feedback.kept(lib.renders, report, own):
        return Playable(render_file(str(bench["id"]), str(report["score_hash"]), own), label), ""
    digest = str(kit.get("hash") or "")
    if not score.HASH.fullmatch(digest):  # a synth's or a plug-in's: only a render makes it
        return None, RENDER
    row = conn.execute("SELECT origin FROM asset WHERE hash = ?", (digest,)).fetchone()
    path = provenance.locate(conn, lib.data_dir, digest) if row else None
    if path is not None and path.is_file():
        return Playable(f"/audio/sounds/{digest}", label), ""
    return None, REFRESH if row and row[0] != "source" else SCAN


def _render(
    bench: Mapping[str, Any], take: Mapping[str, Any], *, again: bool = False, parts: bool = False
) -> str:
    """The command that renders a take, or "" when this checkout can't: its
    score isn't here, or no longer makes it. A take that was rendered is
    skipped unless something changed since (REQ-BEN-14), so making its files
    again needs ``--force-rerender``. Its ``parts`` need ``--stems``, which is
    enough for a trial, since it never had them (REQ-BEN-26)."""
    words = _render_words(bench, take, again=again, parts=parts)
    return " ".join(("mph", *words)) if words else ""


def _render_words(
    bench: Mapping[str, Any], take: Mapping[str, Any], *, again: bool = False, parts: bool = False
) -> tuple[str, ...]:
    if not take.get("in_checkout", True) or take["state"] == feedback.RETIRED:
        return ()
    in_full = ("--stems",) if parts else ()
    tried = parts and bool((take["report"] or {}).get("trial"))
    forced = ("--force-rerender",) if again and not tried else ()
    return ("bench", "render", str(bench["id"]), "--variant", str(take["name"]), *in_full, *forced)


def _count(n: int, thing: str) -> str:
    return f"a {thing}" if n == 1 else f"{n} {thing}s"


def _gone(
    rows: Sequence[SoundRow], report: Mapping[str, Any], command: str, *, pruned: bool
) -> tuple[Gone, ...]:
    """The sounds and parts a rendered take needs that aren't on disk now, by
    what makes them again. A pruned take's own note already says to render it
    again, and a trial never had any (REQ-BEN-26). A take that plays by chance
    is a new performance each time it renders (REQ-RET-08), so the note says to
    save a copy first."""
    can = command and "Render the take again"
    found = []
    made = sum(r.alone_gone == RENDER for r in rows)
    parts = sum(r.stem_gone for r in rows)
    if report.get("trial") and not pruned:
        said = _said("This is a trial: its master alone.", can and "Render its parts too:")
        found.append(Gone(RENDER, said, command))
    elif (made or parts) and not pruned:
        one = made + parts == 1
        what = listed([_count(n, w) for n, w in ((made, "sound"), (parts, "part")) if n])
        said = f"{what[0].upper()}{what[1:]} {'is' if one else 'are'}n't on disk now."
        chancy = [str(k["voice"]) for k in report.get("kit", []) if k.get("chance") is True]
        if chancy and can:
            voices = "voice plays" if len(chancy) == 1 else "voices play"
            said += (
                f" The {listed(chancy)} {voices} by chance, so a new render is a new"
                " performance, in place of this one: save a copy first to keep it."
            )
        found.append(
            Gone(RENDER, _said(said, can and f"{can} to make {'it' if one else 'them'}:"), command)
        )
    if scan := sum(r.alone_gone == SCAN for r in rows):
        one = scan == 1
        said = (
            f"{_count(scan, 'sample').capitalize()} from your library {'is' if one else 'are'}n't"
            f" where the catalogue last saw {'it' if one else 'them'}. If"
            f" {'it' if one else 'they'} moved, scan the library again:"
        )
        found.append(Gone(SCAN, said, "mph catalogue scan"))
    if refresh := sum(r.alone_gone == REFRESH for r in rows):
        one = refresh == 1
        said = (
            f"{_count(refresh, 'sound').capitalize()} mph downloaded or made"
            f" {'is' if one else 'are'}n't on disk now. Make {'it' if one else 'them'} again:"
        )
        found.append(Gone(REFRESH, said, "mph catalogue refresh"))
    return tuple(found)


def _said(said: str, then: str) -> str:
    """A note, and how to make what it names again, if this checkout can."""
    return f"{said} {then}" if then else f"{said} This checkout can't render it."


def _saved(bench: Mapping[str, Any], take: Mapping[str, Any]) -> Saved:
    report = take["report"]
    base = f"/save/{quote(str(bench['id']))}/{quote(str(report['score_hash']))}"
    delivery = str(report["files"]["delivery"])
    return Saved(
        f"{base}/bundle.zip",
        str(take["saved_as"]),
        f"{base}/{quote(Path(delivery).name)}",
        str(take["audio_as"]),
    )


def rating_meanings(clears: bool) -> dict[str, Meaning]:
    """What saving each choice of stars and status would mean (REQ-FBK-02)."""
    return {
        f"{stars}:{status or ''}": Meaning(
            ratings.meaning(stars, status, clears=clears),
            ratings.savable(stars, status, clears=clears),
        )
        for stars in range(ratings.MOST + 1)
        for status in (None, *ratings.STATUSES)
    }


def _take_form(
    bench: Mapping[str, Any], take: Mapping[str, Any], went: Outcome | None
) -> RatingForm:
    report = take["report"]
    own = [
        r
        for r in bench["ratings"]
        if r["score_hash"] == report["score_hash"] and r["scope"] == "take"
    ]
    clears = bool(own) and own[0]["state"] != ratings.UNRATED
    rating = take["rating"]
    stands = rating is not None and rating["state"] != ratings.UNRATED
    return _form(
        bench,
        scope="take",
        take=str(take["name"]),
        score_hash=str(report["score_hash"]),
        stands=(int(rating["stars"]), rating["status"]) if stands else (0, None),
        clears=clears,
        label=f"Save rating for {take['name']}",
        went=went,
    )


def _whole_form(
    bench: Mapping[str, Any], rendered: Sequence[Mapping[str, Any]], went: Outcome | None
) -> RatingForm:
    return _form(
        bench,
        scope="all",
        take="",
        score_hash="",
        stands=(0, None),
        clears=False,
        label=f"Save rating for every take ({len(rendered)})",
        went=went,
    )


def _form(
    bench: Mapping[str, Any],
    *,
    scope: str,
    take: str,
    score_hash: str,
    stands: tuple[int, str | None],
    clears: bool,
    label: str,
    went: Outcome | None,
) -> RatingForm:
    """A rating form that starts on the rating that stands, or on what Dean
    had chosen when a save failed (REQ-APP-13)."""
    went = went or Outcome()
    meanings = rating_meanings(clears)
    stars, status = stands
    if went.error and f"{went.stars}:{went.status or ''}" in meanings:
        stars, status = int(went.stars or 0), went.status
    return RatingForm(
        f"/benchmarks/{quote(str(bench['id']))}/ratings",
        scope,
        take,
        score_hash,
        stars,
        status,
        clears,
        label,
        f"rating:{bench['id']}:{take or '*'}",
        meanings,
        went.notes if went.error else "",
        went.error,
        went.said,
    )


def _line(rating: Mapping[str, Any], about: Sequence[str], tz: tzinfo | None) -> HistoryLine:
    about = list(about)
    if rating.get("via") == "verdict" and rating.get("verdict"):
        about.append(f"was your verdict: {rating['verdict']}")
    return HistoryLine(
        int(rating["stars"]),
        stars_text(int(rating["stars"])),
        _state_words(rating),
        when(str(rating["created_at"]), tz),
        str(rating["created_at"]),
        str(rating["notes"]),
        tuple(about),
    )


def _take_history(
    bench: Mapping[str, Any], take: Mapping[str, Any], tz: tzinfo | None
) -> tuple[tuple[HistoryLine, ...], int]:
    """A take's ratings, newest first (REQ-FBK-07)."""
    current = str(take["report"]["score_hash"])
    shown = [r for r in bench["ratings"] if r["take"] == take["name"] or r["legacy"]]
    lines = []
    for rating in shown[:HISTORY_SHOWN]:
        about = []
        if rating["scope"] == "all":
            about.append("for every take")
        if rating["legacy"]:
            about.append("on the old main take")
        elif rating["score_hash"] != current:
            about.append("an earlier render")
        lines.append(_line(rating, about, tz))
    return tuple(lines), max(0, len(shown) - HISTORY_SHOWN)


def _whole_history(bench: Mapping[str, Any], tz: tzinfo | None) -> tuple[HistoryLine, ...]:
    """Ratings given to every take at once, each once, with the takes it
    covered (REQ-UX-05)."""
    groups: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for rating in bench["ratings"]:
        if rating["scope"] == "all" or rating["legacy"]:
            groups.setdefault((str(rating["created_at"]), str(rating["scope"])), []).append(rating)
    lines = []
    for group in list(groups.values())[:HISTORY_SHOWN]:
        takes = sorted({str(r["take"]) for r in group if r["take"]})
        about = ["on the old main take"] if group[0]["legacy"] else []
        about.append(f"for {listed(takes)}" if takes else "for every take")
        lines.append(_line(group[0], about, tz))
    return tuple(lines)


# --- search (REQ-APP-07) ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Hit:
    kind: str  # "Project", "Benchmark" or "Idea"
    label: str
    href: str
    detail: str = ""


@dataclass(frozen=True, slots=True)
class SearchView:
    frame: Frame
    query: str
    hits: tuple[Hit, ...] = ()
    exact: str = ""  # where an exact id leads: open it straight away
    groups: tuple[tuple[str, tuple[Hit, ...]], ...] = field(default=())
    paging: Paging | None = None


def ideas_href(n: int = 0) -> str:
    """The Ideas view, at one idea when ``n`` is given."""
    return f"/ideas?idea={n}" if n else "/ideas"


Found = tuple[str, list[tuple[int, Hit]]]  # where an exact id leads, or the hits, ranked


def search_view(lib: Library, query: str, page: int = 1) -> SearchView:
    """Projects, benchmarks and ideas by id or title, best first; an exact id opens
    its page (REQ-APP-07). Sounds join with their view."""
    words = query.strip()
    frame = Frame(f"Search: {words}" if words else "Search")
    if not words:
        return SearchView(frame, words)
    hits: list[tuple[int, Hit]] = []
    for finder in (_projects_found, _benchmarks_found, lambda w: _ideas_found(lib, w)):
        exact, found = finder(words)
        if exact:
            return SearchView(frame, words, exact=exact)
        hits += found
    ranked = [hit for _, hit in sorted(hits, key=lambda h: (h[0], h[1].label))]
    here = f"/search?q={quote_plus(words)}"
    shown, paging = paged(ranked, page, lambda n: with_page(here, n))
    groups = tuple(
        (kind, tuple(h for h in shown if h.kind == kind))
        for kind in ("Benchmark", "Project", "Idea")
        if any(h.kind == kind for h in shown)
    )
    return SearchView(frame, words, shown, groups=groups, paging=paging)


def _projects_found(words: str) -> Found:
    wanted, hits = words.casefold(), []
    for project in projects.current().on():
        project_id = ideas.slug(project.name)
        if wanted in (project_id, project.name.casefold()):
            return project_href(project_id), []
        if wanted in project.name.casefold() or wanted in project_id:
            hits.append((1, Hit("Project", project.name, project_href(project_id), project.about)))
    return "", hits


def _benchmarks_found(words: str) -> Found:
    wanted, hits = words.casefold(), []
    available = score.available()
    if words.upper() in available:
        return benchmark_href(words.upper()), []
    for benchmark_id in available:
        title = _title(benchmark_id)
        if wanted in benchmark_id.casefold() or wanted in title.casefold():
            rank = 0 if benchmark_id.casefold().startswith(wanted) else 2
            hits.append(
                (rank, Hit("Benchmark", f"{benchmark_id} {title}", benchmark_href(benchmark_id)))
            )
    return "", hits


def _ideas_found(lib: Library, words: str) -> Found:
    wanted, hits = words.casefold(), []
    with lib.connect() as conn:
        every = ideas.every(conn)
    for idea in every:
        if wanted == idea.ref.casefold():
            return ideas_href(idea.id), []
        if wanted in idea.ref.casefold() or wanted in idea.title.casefold():
            kind = IDEA_KINDS[idea.kind] + (", dropped" if idea.dropped_at else "")
            hits.append((3, Hit("Idea", f"{idea.title} ({idea.ref})", ideas_href(idea.id), kind)))
    return "", hits


def _title(benchmark_id: str) -> str:
    try:
        return score.load(benchmark_id).title
    except (score.ScoreError, projects.ProjectError):
        return ""


def not_found(path: str) -> Missing:
    return Missing(
        Frame("Not found"),
        f"Nothing in Booth lives at {path}.",
        (Crumb("Inbox", "/"), Crumb("Projects", "/projects")),
    )
