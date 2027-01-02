"""A take rendered from its page (spec/components/companion-app.md): its master alone when its
audio isn't on disk (REQ-UX-08), or all of it when its parts can't all be heard (REQ-UX-03,
step 6). Here is what the page says of it, what its buttons do, and what came of it.

Both are ``mph bench render``, as long work beside the page (REQ-APP-20, REQ-APP-26).
``mph.bench.stems`` knows whether a take's stems have to be rendered.
"""

from __future__ import annotations

from dataclasses import replace
from urllib.parse import quote, urlencode

from mph.app import views, work
from mph.app.desk import Desk
from mph.app.jobs import About, Key, Step
from mph.app.views import BenchmarkView, Rendering, Stems, TakePanel
from mph.app.work import Now
from mph.bench import feedback, stems
from mph.bench.stems import Wanted

RENDER, STEMS = "render", "stems"  # the kinds of long work: a master alone, and all of a take
ADDRESSES = {RENDER: "renders", STEMS: "stems"}  # under the benchmark's own
TAKE = "?take="  # between the benchmark and the take that a render is for
HINT = "Render every part of the take alone too, and run the checks that need them"


def key(kind: str, benchmark_id: str, take: str) -> Key:
    return kind, f"{benchmark_id}{TAKE}{take}"


def about(kind: str, benchmark_id: str, take: str) -> About:
    """What a render is, as the header and the Inbox say it."""
    href, named = views.benchmark_href(benchmark_id, take), f"{benchmark_id}, {take}"
    if kind == RENDER:
        return About(f"Rendering {named}", f"{named} is rendered", f"Couldn't render {named}", href)
    parts = f"the stems of {named}"
    done = f"{views.sentence(parts)} are rendered"
    return About(f"Rendering {parts}", done, f"Couldn't render {parts}", href)


def address(kind: str, benchmark_id: str) -> str:
    """Where a render is asked for, and how it goes."""
    return f"/benchmarks/{quote(benchmark_id)}/{ADDRESSES[kind]}"


def _wanted(desk: Desk, benchmark_id: str, take: str) -> Wanted | None:
    with desk.lib.connect() as conn:
        return stems.wanted(desk.cfg, conn, benchmark_id, take, desk.home)


# --- on the page -----------------------------------------------------------------------------


def on_page(desk: Desk, page: BenchmarkView, now: Now) -> BenchmarkView:
    """The page, with what renders its take. ``now`` is how long work stood before the page
    read what that leaves (REQ-APP-26)."""
    take = page.chosen
    if take is None:
        return page
    if take.missing is not None and take.missing.command:
        button = f"Render {take.name}"
        take = replace(take, rendering=_part(RENDER, page.id, take, now, button))
    if take.rendered:
        take = _with_stems(desk, page.id, take, now)
    return replace(page, chosen=take)


def waiting(kind: str, benchmark_id: str, take: str, now: Now) -> Rendering | None:
    """How a render stands in the line, or None when it isn't there. Rendering a take's stems
    renders the take, so its master is waited for in either."""
    keys = [key(one, benchmark_id, take) for one in {kind, STEMS}]
    job = next((job for job in now.line if job.key in keys), None)
    if job is None:
        return None
    asks = address(kind, benchmark_id)
    return Rendering(
        kind,
        asks,
        benchmark_id,
        take,
        place=work.place_of(job.before),
        said=job.about.doing,
        last=job.last,
        address=f"{asks}?{urlencode({'take': take})}",
        off="" if job.doing else work.TAKE_OFF,
        job=job.key,
        back=views.benchmark_href(benchmark_id, take),
    )


def _part(kind: str, benchmark_id: str, take: TakePanel, now: Now, button: str) -> Rendering:
    """How a render stands in the line, else its button, with why the last one failed when
    the take hasn't been rendered since."""
    if (there := waiting(kind, benchmark_id, take.name, now)) is not None:
        return there
    last = now.failed(key(kind, benchmark_id, take.name))
    failed = last.said if last is not None and last.at > take.rendered_iso else ""
    words, hint = "Try again" if failed else button, HINT if kind == STEMS else ""
    asks = address(kind, benchmark_id)
    return Rendering(kind, asks, benchmark_id, take.name, words, hint, failed)


def _with_stems(desk: Desk, benchmark_id: str, take: TakePanel, now: Now) -> TakePanel:
    """The take with why its parts can't all be heard, and the button that renders them,
    which makes the sounds of its render again too."""
    why = _wanted(desk, benchmark_id, take.name)
    if why is None:
        going = waiting(STEMS, benchmark_id, take.name, now)
        return replace(take, stems=Stems("", going) if going else None)
    button = "Render stems" if why.trial else "Render stems again"
    part = None if why.cannot else _part(STEMS, benchmark_id, take, now, button)
    rows = tuple(
        replace(row, alone_gone=views.STEMS) if row.alone_gone == views.RENDER else row
        for row in take.sounds
    )
    others = tuple(note for note in take.gone if note.key != views.RENDER)
    return replace(take, stems=Stems(_said(take, why), part), sounds=rows, gone=others)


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


# --- rendering it ----------------------------------------------------------------------------


def start(desk: Desk, kind: str, benchmark_id: str, take: str) -> str:
    """Puts a render in the line, and returns what to say of it. A take whose stems are asked
    for isn't rendered alone first."""
    said = about(kind, benchmark_id, take)
    words: tuple[str, ...]
    if kind == RENDER:
        words = views.render_words(desk.lib, benchmark_id, take)
    else:
        why = _wanted(desk, benchmark_id, take)
        if why is not None and why.cannot:
            return f"{said.failed}: {why.cannot}."
        words = stems.words(benchmark_id, take, why) if why is not None else ()
    if not words:  # it is there by now, or there is no such take
        return f"There is nothing to render for {benchmark_id}, {take} now."
    full = key(STEMS, benchmark_id, take)
    if kind == STEMS:
        desk.jobs.take_off(key(RENDER, benchmark_id, take))
    elif any(job.key == full for job in desk.jobs.line()):
        return work.there_already(about(STEMS, benchmark_id, take))
    return work.put(desk.jobs, key(kind, benchmark_id, take), (Step(words, said.doing),), said)


def made(desk: Desk, job: Key, done: bool) -> bool:
    """Whether what a job makes is there, for ``Jobs``. ``done`` is whether its command ended
    well: not before its turn, nor for a take it rendered that fails a check (REQ-CLI-03).
    So the take's own files say, and one that is there is never rendered once more, which
    would take its stems away, or the performance it kept (REQ-BEN-26, REQ-RET-08)."""
    kind, subject = job
    if kind not in ADDRESSES:
        return done
    benchmark_id, _, take = subject.partition(TAKE)
    newest = feedback.latest(desk.lib.renders, benchmark_id, take)
    if newest is None or not newest["on_disk"]:
        return False
    return done or kind == RENDER or _wanted(desk, benchmark_id, take) is None


def ended(desk: Desk, benchmark_id: str, take: str, now: Now) -> str:
    """What to say once a take's render has ended: "" when it was called off, as it is when
    Booth is started again."""
    keys = [key(kind, benchmark_id, take) for kind in ADDRESSES]
    last = next((one for one in now.newest if one.key in keys), None)
    return last.said if last is not None and desk.jobs.look(last.key) is not None else ""
