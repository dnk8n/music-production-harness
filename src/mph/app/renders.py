"""A take rendered from its page (spec/components/companion-app.md, REQ-UX-08): what the page
says of it while its audio isn't on disk, what its button does, and what came of it.

It is ``mph bench render`` with the take's id and variant, which renders its master alone, as
long work beside the page (REQ-APP-20, REQ-APP-26).
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from urllib.parse import quote, urlencode

from mph.app import views, work
from mph.app.jobs import About, Jobs, Key, Step
from mph.app.views import BenchmarkView, Library, Rendering, TakePanel
from mph.app.work import Now
from mph.bench import feedback

RENDER = "render"  # the kind of long work it is
TAKE = "?take="  # between the benchmark and the take that a render is for


def key(benchmark_id: str, take: str) -> Key:
    return RENDER, f"{benchmark_id}{TAKE}{take}"


def about(benchmark_id: str, take: str) -> About:
    """What a render is, as the header and the Inbox say it."""
    href, named = views.benchmark_href(benchmark_id, take), f"{benchmark_id}, {take}"
    return About(f"Rendering {named}", f"{named} is rendered", f"Couldn't render {named}", href)


def address(benchmark_id: str) -> str:
    """Where a render is asked for, and how it goes."""
    return f"/benchmarks/{quote(benchmark_id)}/renders"


# --- on the page -----------------------------------------------------------------------------


def on_page(page: BenchmarkView, now: Now) -> BenchmarkView:
    """The page, with what renders its take when its audio isn't on disk. ``now`` is how long
    work stood before the page read what that leaves (REQ-APP-26)."""
    take = page.chosen
    if take is None or take.missing is None or not take.missing.command:
        return page
    part = waiting(page.id, take.name, now) or _button(page.id, take, now)
    return replace(page, chosen=replace(take, rendering=part))


def waiting(benchmark_id: str, take: str, now: Now) -> Rendering | None:
    """How a take's render stands in the line, or None when it isn't there."""
    job = now.waiting(key(benchmark_id, take))
    if job is None:
        return None
    asks = address(benchmark_id)
    return Rendering(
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


def _button(benchmark_id: str, take: TakePanel, now: Now) -> Rendering:
    """The button that renders it, with why the last render failed when the take hasn't been
    rendered since."""
    last = now.failed(key(benchmark_id, take.name))
    failed = last.said if last is not None and last.at > take.rendered_iso else ""
    words = "Try again" if failed else f"Render {take.name}"
    return Rendering(address(benchmark_id), benchmark_id, take.name, words, failed)


# --- rendering it ----------------------------------------------------------------------------


def start(lib: Library, jobs: Jobs, benchmark_id: str, take: str) -> str:
    """Puts a render in the line, and returns what to say of it."""
    words = views.render_words(lib, benchmark_id, take)
    if not words:  # it is there by now, or there is no such take
        return f"There is nothing to render for {benchmark_id}, {take} now."
    said = about(benchmark_id, take)
    return work.put(jobs, key(benchmark_id, take), (Step(words, said.doing),), said)


def made(renders: Path, job: Key, done: bool) -> bool:
    """Whether what a job makes is there, for ``Jobs``. ``done`` is whether its command ended
    well: not before its turn, nor for a take it rendered that fails a check (REQ-CLI-03).
    So the take's own files say, and one that is there is never rendered once more, which
    would take its stems away, or the performance it kept (REQ-BEN-26, REQ-RET-08)."""
    kind, subject = job
    if kind != RENDER:
        return done
    benchmark_id, _, take = subject.partition(TAKE)
    newest = feedback.latest(renders, benchmark_id, take)
    return newest is not None and bool(newest["on_disk"])


def ended(jobs: Jobs, benchmark_id: str, take: str, now: Now) -> str:
    """What to say once a take's render has ended: "" when it was called off, as it is when
    Booth is started again."""
    job = key(benchmark_id, take)
    last = next((one for one in now.newest if one.key == job), None)
    return last.said if last is not None and jobs.look(job) is not None else ""
