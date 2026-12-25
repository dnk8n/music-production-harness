"""Whether a take's stems are there to hear and to pass on, and what renders them
(spec/components/benchmarks.md, REQ-BEN-14 and REQ-BEN-26).

A trial has none, `mph prune` may have deleted one, and once what shapes the take has changed
they are an older render's. Booth offers to render them on the take's page, and says so where
a release asks for them (spec/components/companion-app.md: REQ-UX-03, REQ-UX-18).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from mph import retention
from mph.bench import feedback, rerender, score
from mph.config import Config


@dataclass(frozen=True, slots=True)
class Wanted:
    """Why a take's stems have to be rendered."""

    trial: bool  # its newest render is its master alone,
    gone: int  # so many of that render's stems aren't on disk now,
    changed: str  # or it was shaped by something else, and its master comes out anew too
    chance: tuple[str, ...]  # the voices that play by chance: each render is a performance
    forced: bool  # nothing but --force-rerender makes them
    cannot: str  # why this computer can't


def wanted(
    cfg: Config, conn: sqlite3.Connection | None, benchmark_id: str, variant: str, home: Path
) -> Wanted | None:
    """Why a take's stems have to be rendered, or None when they are all there. A take that was
    never rendered has nothing to say of them. Which sounds it would choose now isn't asked:
    that is a search of the whole catalogue, and `mph bench render` makes it anyway."""
    renders = cfg.data_dir / retention.RENDERS
    made, rating = feedback.standing(renders, conn, benchmark_id, variant)
    if made is None:
        return None
    current, cannot = _now(cfg, benchmark_id, variant, home)
    decided = rerender.decide(made, rating, current, stems=True)
    trial = bool(made.get("trial"))
    gone = len(made["files"].get("stems", ())) - len(feedback.stems(renders, made))
    if not (trial or gone or (decided.render and not cannot)):
        return None
    return Wanted(
        trial,
        gone,
        "" if cannot else rerender.what_changed(made, current),
        tuple(str(k["voice"]) for k in made.get("kit", ()) if k.get("chance") is True),
        not decided.render,
        cannot,
    )


def _now(cfg: Config, benchmark_id: str, variant: str, home: Path) -> tuple[str, str]:
    """What shapes the take now (REQ-BEN-14), or why it can't be rendered here."""
    from mph.bench import render, sc  # noqa: PLC0415 - heavy audio imports, on demand

    try:
        found, _, engine = render.take(benchmark_id, variant, "auto", home)
    except sc.RenderError as exc:
        return "", str(exc)
    except (score.ScoreError, OSError):
        return "", "this checkout can't render it"
    return render.take_inputs(cfg, found, engine), ""


def words(benchmark_id: str, variant: str, why: Wanted) -> tuple[str, ...]:
    """The words after ``mph`` that render them."""
    forced = ("--force-rerender",) if why.forced else ()
    return ("bench", "render", benchmark_id, f"--variant={variant}", "--stems", *forced)
