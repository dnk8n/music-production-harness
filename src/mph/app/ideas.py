"""Ideas in Booth (spec/components/companion-app.md, REQ-UX-10; spec/components/feedback.md,
REQ-FBK-08): adding one from a form, Drop with its Undo, and the Ideas view, which lists
every idea by project.

"+ Project idea" is on Projects, "+ Benchmark idea" on a project's page and "+ Variant
idea" on a benchmark's page (``views.idea_form``), and each idea shows where it would go
(``views.idea_items``). Saving with no id fills one in (``mph.bench.ideas``); a typed id
that is taken or malformed is refused, with the reason beside it.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from mph.app import views
from mph.app.views import Frame, IdeaItem, IdeaWent, Library, Paging
from mph.bench import feedback, projects
from mph.bench import ideas as found_ideas
from mph.bench.ideas import BENCHMARK, PROJECT, VARIANT, Idea, IdeaError, Known

SECTION = "ideas"
IDEAS = "/ideas"
FIELDS = ("title", "notes", "ref")  # what a form sends that is typed


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def add(lib: Library, sent: Mapping[str, str], *, when: str = "") -> IdeaWent:
    """Adds the idea a form sent: its kind, where it goes (``parent``), its title and
    notes, and an id or none."""
    kind, parent = sent.get("kind", ""), sent.get("parent", "")
    with lib.connect() as conn:
        known = _known(lib, conn)
        try:
            idea = found_ideas.add(conn, sent, known, when=when or _now())
        except IdeaError as exc:
            wrong = sentence(str(exc))
            typed = {name: sent.get(name, "") for name in FIELDS}
            return IdeaWent(f"Not saved: {wrong}", kind, parent, {exc.field: wrong}, typed)
        every = found_ideas.every(conn)
    named = views.project_name(idea.parent, known, every) if idea.kind == BENCHMARK else idea.parent
    where = "" if idea.kind == PROJECT else f" in {named}"
    said = f"Added the {views.IDEA_KINDS[idea.kind].lower()} “{idea.title}”, {idea.ref}{where}."
    return IdeaWent(said, added=idea.id)


def drop(lib: Library, n: int, *, undo: bool = False, when: str = "") -> IdeaWent:
    """Drops an open idea and the open ideas under it, or with ``undo`` brings back the
    ideas that drop took (REQ-FBK-08)."""
    with lib.connect() as conn:
        try:
            changed = found_ideas.drop(conn, n, when=when or _now(), undo=undo)
        except IdeaError as exc:
            not_done = "Not brought back" if undo else "Not dropped"
            why = sentence(str(exc))
            return IdeaWent(f"{not_done}: {why}", kind="drop", errors={"": why})
    first, others = changed[0], len(changed) - 1
    with_it = f", and {others} idea{'' if others == 1 else 's'} under it" if others else ""
    if undo:
        return IdeaWent(f"Brought back “{first.title}”{with_it}.")
    return IdeaWent(f"Dropped “{first.title}”{with_it}.", dropped=first.id)


def sentence(said: str) -> str:
    """A reason as the page says it: "An id here looks like…"."""
    said = said.strip()
    return f"{said[:1].upper()}{said[1:]}{'' if said.endswith('.') else '.'}"


def _known(lib: Library, conn: sqlite3.Connection) -> Known:
    return found_ideas.known(feedback.listing(lib.renders, conn), projects.current().specced())


# --- the Ideas view ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ProjectIdeas:
    """A project's ideas, of every kind and status."""

    name: str
    href: str  # its page, once it exists
    ideas: tuple[IdeaItem, ...]


@dataclass(frozen=True, slots=True)
class IdeasView:
    frame: Frame
    projects: tuple[ProjectIdeas, ...]
    counts: str  # "3 open, 1 built, 2 dropped", or "No ideas yet"
    paging: Paging | None
    status: str = ""  # what the last action did, for the status area
    back: str = IDEAS  # this page, for Drop and Undo to come back to


def ideas_view(lib: Library, page: int = 1, went: IdeaWent | None = None) -> IdeasView:
    """Every idea, open, built and dropped, by project (REQ-UX-10)."""
    ordered, known, every = _ordered(lib)
    shown, paging = views.paged(ordered, page, lambda n: views.with_page(IDEAS, n))
    listed = views.idea_items(shown, every, known, lib.tz, went, keep=True)
    by_project: dict[str, list[IdeaItem]] = {}
    for idea, item in zip(shown, listed, strict=True):
        by_project.setdefault(_project_of(idea, known, every), []).append(item)
    groups = tuple(
        ProjectIdeas(
            views.project_name(project_id, known, every),
            views.project_href(project_id) if project_id in known.built_projects else "",
            tuple(rows),
        )
        for project_id, rows in by_project.items()
    )
    back = views.with_page(IDEAS, paging.number if paging else 1)
    status = went.said if went else ""
    return IdeasView(Frame("Ideas", SECTION), groups, _counts(every, known), paging, status, back)


def page_of(lib: Library, n: int) -> int:
    """The page of the Ideas view that shows idea ``n``, or 0 when there is none."""
    ordered, _, _ = _ordered(lib)
    at = next((i for i, idea in enumerate(ordered) if idea.id == n), None)
    return 0 if at is None else at // views.PAGE_SIZE + 1


def _ordered(lib: Library) -> tuple[list[Idea], Known, list[Idea]]:
    """Every idea in the order the view lists them, with what exists to place them."""
    with lib.connect() as conn:
        listed = feedback.listing(lib.renders, conn)
        every = found_ideas.every(conn)
    known = found_ideas.known(listed, projects.current().specced())
    return sorted(every, key=lambda i: _order(i, known, every)), known, every


def _project_of(idea: Idea, known: Known, every: Sequence[Idea]) -> str:
    """The project an idea belongs in: itself, its parent, or its benchmark's."""
    if idea.kind == PROJECT:
        return idea.ref
    if idea.kind == BENCHMARK:
        return idea.parent
    above = next((i for i in every if i.kind == BENCHMARK and i.ref == idea.parent), None)
    return known.benchmarks.get(idea.parent) or (above.parent if above else "")


def _order(idea: Idea, known: Known, every: Sequence[Idea]) -> tuple[str, int, int]:
    """By project name, then project, benchmark and variant ideas, oldest first."""
    name = views.project_name(_project_of(idea, known, every), known, every).casefold()
    return (name, (PROJECT, BENCHMARK, VARIANT).index(idea.kind), idea.id)


def _counts(every: Sequence[Idea], known: Known) -> str:
    statuses = [idea.status(known) for idea in every]
    said = [f"{statuses.count(s)} {s}" for s in views.IDEA_STATUS if statuses.count(s)]
    return ", ".join(said) or "No ideas yet"
