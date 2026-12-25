"""A take's stems on its page (spec/components/companion-app.md, REQ-UX-03, step 6): why its
parts can't all be heard, the button that renders them, and how that goes.

``mph.bench.stems`` knows whether they have to be rendered. That takes minutes for a whole
track, so it is long work beside the page (REQ-APP-26).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from urllib.parse import quote

from mph.app import jobs, views
from mph.app.desk import Desk
from mph.app.jobs import Key, Progress, Step, Work
from mph.app.views import BenchmarkView, Stems, TakePanel
from mph.bench import stems
from mph.bench.stems import Wanted

KIND = "stems"  # of long work


def _name(benchmark_id: str, take: str) -> str:
    return f"{benchmark_id} {take}"


def _key(benchmark_id: str, take: str) -> Key:
    return KIND, _name(benchmark_id, take)


def address(benchmark_id: str) -> str:
    """Where they are asked for."""
    return f"/benchmarks/{quote(benchmark_id)}/stems"


def _wanted(desk: Desk, benchmark_id: str, take: str) -> Wanted | None:
    with desk.lib.connect() as conn:
        return stems.wanted(desk.cfg, conn, benchmark_id, take, desk.home)


# --- on the page -----------------------------------------------------------------------------


def on_page(desk: Desk, page: BenchmarkView, before: Mapping[str, Progress]) -> BenchmarkView:
    """The page, with what there is to say of its take's stems. ``before`` is how rendering
    any stood before the page read what that leaves (REQ-APP-26)."""
    take = page.chosen
    if take is None or not take.rendered:
        return page
    how = before.get(_name(page.id, take.name))
    work = _work(page.id, take.name, how)
    why = _wanted(desk, page.id, take.name)
    if why is None:
        there = Stems("", work=work) if work else None
        return replace(page, chosen=replace(take, stems=there))
    failed = _reason(how, page.id, take.name) if how and how.ended and how.failed else ""
    return replace(page, chosen=_with(take, Stems(_said(take, why), _button(why), work, failed)))


def _with(take: TakePanel, found: Stems) -> TakePanel:
    """The take with its stems' button, which makes the sounds of its render again too."""
    rows = tuple(
        replace(row, alone_gone=views.STEMS) if row.alone_gone == views.RENDER else row
        for row in take.sounds
    )
    others = tuple(note for note in take.gone if note.key != views.RENDER)
    return replace(take, stems=found, sounds=rows, gone=others)


def _button(why: Wanted) -> str:
    if why.cannot:
        return ""
    return "Render stems" if why.trial else "Render stems again"


def _said(take: TakePanel, why: Wanted) -> str:
    """Why the stems aren't there to hear, and what rendering them does to the take."""
    said = ["This is a trial: its master alone."] if why.trial else []
    sounds = sum(row.alone_gone == views.RENDER for row in take.sounds)
    if gone := [views.count(n, what) for n, what in ((sounds, "sound"), (why.gone, "part")) if n]:
        are = "is" if sounds + why.gone == 1 else "are"
        said.append(f"{views.sentence(views.listed(gone))} {are}n't on disk now.")
    if why.changed:
        said.append(f"{views.sentence(why.changed)}, so its master is rendered anew too.")
    if why.cannot:
        said.append(f"{views.sentence(why.cannot)}.")
    elif why.chance and not take.pruned:
        said.append(views.by_chance(why.chance))
    return " ".join(said)


# --- rendering them --------------------------------------------------------------------------


def start(desk: Desk, benchmark_id: str, take: str) -> str:
    """Has them rendered beside the page, and returns what to say of it."""
    why, name = _wanted(desk, benchmark_id, take), _name(benchmark_id, take)
    if why is None:  # they are there by now, or there is no such take
        return ""
    if why.cannot:
        return f"The stems of {name} can't be rendered: {why.cannot}."
    step = Step(stems.words(benchmark_id, take, why), f"Rendering the stems of {name}")
    desk.jobs.start(_key(benchmark_id, take), (step,))
    return f"{step.doing}."


def progress(desk: Desk, benchmark_id: str, take: str) -> Work | None:
    """How rendering them goes, or None when that has ended, or nobody asked for it."""
    return _work(benchmark_id, take, desk.jobs.look(_key(benchmark_id, take)))


def _work(benchmark_id: str, take: str, how: Progress | None) -> Work | None:
    if how is None or how.ended:
        return None
    return jobs.work(KIND, how, f"{address(benchmark_id)}?take={quote(take)}")


def ended(desk: Desk, benchmark_id: str, take: str) -> str:
    """What to say once it has ended."""
    how, name = desk.jobs.look(_key(benchmark_id, take)), _name(benchmark_id, take)
    if how is None:  # Booth was started again meanwhile
        return ""
    if _wanted(desk, benchmark_id, take) is None:
        return f"The stems of {name} are rendered."
    return f"The stems of {name} weren't rendered: {_reason(how, benchmark_id, take)}"


def _reason(how: Progress, benchmark_id: str, take: str) -> str:
    """Why they weren't made, in the last words of the command that tried."""
    return (how.last or "it stopped").removeprefix(f"{benchmark_id} [{take}]: ")
