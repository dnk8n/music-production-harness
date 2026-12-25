"""Choosing the parts for a brief (spec/components/briefs.md: REQ-ASM-03,
REQ-ASM-05).

Each candidate is scored from 0 to 1: how much of the brief's blend its
styles cover, times its stars out of five (a part nobody rated counts as a
pass), times how many of the tags asked for it carries. The choice is drawn
by seed from the best few, those with at least half the best score, each as
likely as its score, so parts that fit equally well take turns and one that
fits only one style of a blend gets a turn now and then. Each draw has its
own random numbers, made from the seed and what it is for, so a change to
one slot leaves the other choices alone.

A track plays on one grid, sixteenths or triplets: the one most patterns that
fit its styles are written on. A pattern on the other is chosen only for a
role that has nothing else, since a shaker in triplets over hats in
sixteenths sounds like neither.

A slot no part fits gets a stand-in: the choice is made again whatever the
parts' styles. A tag that none of them carries doesn't count. A pinned part
is taken as it is, and one the track had already is kept (REQ-ASM-16), unless
it stood in for one that has come since.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from mph.bench.score import TRIPLETS, bars_of
from mph.brief.brief import Brief
from mph.catalogue.licences import CLEAR
from mph.parts.registry import (
    DEFAULT_BPM,
    FORM,
    METER,
    MIX,
    PATTERN,
    ROLED,
    SOUND,
    Part,
    Registry,
)

MOST_STARS = 5
UNRATED = 3  # the stars a part nobody rated counts as: a pass, no more (REQ-ASM-06)
BEST_FEW = 4  # at most this many parts take turns
CLOSE = 0.5  # those whose score is at least this share of the best
OTHERS = 3  # how many of the parts it wasn't are named

StarsOf = Callable[[Part], int | None]
Worth = Callable[[Part], float]


def recorded_stars(part: Part) -> int | None:
    """The stars a part's takes earned when it was made."""
    return part.stars


@dataclass(frozen=True, slots=True)
class Scored:
    part: Part
    score: float
    stars: int | None


@dataclass(frozen=True, slots=True)
class Choice:
    """What plays in a slot, and what it was chosen from."""

    part: Part
    score: float
    stars: int | None
    pinned: bool = False
    kept: bool = False  # the track had it, and the seed would draw another now (REQ-ASM-16)
    stand_in: bool = False  # chosen whatever its styles, as none fits the brief's
    others: tuple[Scored, ...] = ()  # the best of the rest


def seeded(seed: int, *label: str) -> random.Random:
    """Random numbers for one draw, the same for the same seed and label."""
    digest = hashlib.blake2b("/".join((str(seed), *label)).encode(), digest_size=8).digest()
    return random.Random(int.from_bytes(digest, "big"))  # noqa: S311 - a choice, not a secret


def allowed(brief: Brief, part: Part) -> bool:
    """Whether a sound part is one the brief's ``sounds`` allows: synthesised, from
    the catalogue, or free: synthesised, or a recording whose licence lets
    anyone publish with it (REQ-PRJ-05)."""
    sound = part.body.get("sound", {})
    synthesised = bool(sound.get("synth")) or "renoise" in part.body
    if brief.sounds == "library":
        return not synthesised
    return synthesised or (brief.sounds == "free" and part.licence in CLEAR)


def patterns(registry: Registry, role: str) -> list[Part]:
    """The patterns that could play a role, in mph's meter."""
    return [p for p in registry.of(PATTERN, role) if p.meter == METER]


def of_role(registry: Registry, role: str) -> list[Part]:
    """Every part of a role, its patterns and sounds, or every mix or form: a track
    has one of those, not one for each role."""
    if role in (MIX, FORM):
        return registry.of(role)
    return [part for kind in ROLED for part in registry.of(kind, role)]


def in_triplets(part: Part) -> bool:
    """Whether a pattern is written on a triplet grid (REQ-BEN-13)."""
    rows = part.body.get("grid") or part.body.get("gate") or ""
    return any(len(bar) == TRIPLETS for bar in bars_of(str(rows)))


def mostly_triplets(registry: Registry, styles: Mapping[str, float]) -> bool:
    """Whether the patterns that fit a blend are mostly in triplets, each counted
    by how well it fits."""
    fits = [(fit(p, styles), in_triplets(p)) for p in registry.of(PATTERN)]
    return sum(f for f, triplets in fits if triplets) > sum(f for f, _ in fits) / 2


def styled_tempo(registry: Registry, styles: Mapping[str, float]) -> float:
    """A blend's tempo: the mean tempo of the patterns that fit each style, by its
    weight. A pattern counts for a style by the style's share of all it fits: four
    to the floor fits most styles, so it says little about the tempo of any one."""
    blended, weights = 0.0, 0.0
    for style, weight in styles.items():
        fitting = [p for p in registry.of(PATTERN) if p.fit(style) > 0]
        if fitting:
            shares = [p.fit(style) / sum(p.styles.values()) for p in fitting]
            mean = sum(s * p.bpm for s, p in zip(shares, fitting, strict=True)) / sum(shares)
            blended += weight * mean
            weights += weight
    return round(blended / weights, 3) if weights else DEFAULT_BPM


def on_grid(found: Sequence[Part], *, triplets: bool) -> list[Part]:
    """The patterns on a track's grid, or all of them when none is."""
    return [p for p in found if in_triplets(p) == triplets] or list(found)


def sounds(registry: Registry, role: str, brief: Brief) -> list[Part]:
    """The sounds that could play a role, of those the brief allows."""
    return [p for p in registry.of(SOUND, role) if allowed(brief, p)]


def carried(parts: Iterable[Part], tags: Iterable[str]) -> tuple[str, ...]:
    """Those of the tags that at least one of the parts carries."""
    known = {tag for part in parts for tag in part.tags}
    return tuple(tag for tag in tags if tag in known)


def fit(part: Part, styles: Mapping[str, float]) -> float:
    """How much of the brief's blend a part's styles cover, from 0 to 1: each
    style counts up to its weight. So a part from a take with the same blend
    covers it all, as one that fits each of its styles fully does."""
    return sum(min(weight, part.fit(style)) for style, weight in styles.items())


def _scored(
    candidates: Iterable[Part],
    styles: Mapping[str, float] | None,
    tags: Sequence[str],
    stars_of: StarsOf,
    worth: Worth,
) -> list[Scored]:
    """The candidates that fit the styles (None: whatever theirs) and carry a tag
    asked for, the best first."""
    found = []
    for part in candidates:
        by_style = 1.0 if styles is None else fit(part, styles)
        by_tag = sum(tag in part.tags for tag in tags) / len(tags) if tags else 1.0
        if by_style <= 0 or by_tag <= 0:
            continue
        stars = stars_of(part)
        rated = (UNRATED if stars is None else stars) / MOST_STARS
        score = by_style * rated * (1 + by_tag) / 2 * worth(part)
        found.append(Scored(part, round(score, 4), stars))
    return sorted(found, key=lambda s: (-s.score, s.part.id))


def choose(
    candidates: Sequence[Part],
    *,
    styles: Mapping[str, float],
    draw: random.Random,
    tags: Sequence[str] = (),
    stars_of: StarsOf = recorded_stars,
    worth: Worth = lambda part: 1.0,
    had: str = "",
) -> Choice | None:
    """The part the track had here (``had``, its id), or one drawn from the best few
    of those that fit, or a stand-in when none fits the styles; None when there is
    nothing to choose from. ``worth`` counts what else matters in this slot, from 0
    to 1."""
    asked = carried(candidates, tags)
    fitting = _scored(candidates, styles, asked, stars_of, worth)
    ranked = fitting or _scored(candidates, None, asked, stars_of, worth)
    if not ranked:
        return None
    drawn = _drawn(ranked, draw)
    chosen = next((s for s in ranked if s.part.id == had), drawn)
    return Choice(
        chosen.part,
        chosen.score,
        chosen.stars,
        kept=chosen is not drawn,
        stand_in=not fitting,
        others=tuple(s for s in ranked if s.part is not chosen.part)[:OTHERS],
    )


def _drawn(ranked: Sequence[Scored], draw: random.Random) -> Scored:
    """One of the best few, each as likely as its score."""
    best = ranked[0].score
    few = [s for s in ranked[:BEST_FEW] if s.score >= CLOSE * best]
    return draw.choices(few, weights=[s.score for s in few])[0] if best > 0 else few[0]


def pinned(part: Part, stars_of: StarsOf = recorded_stars) -> Choice:
    """A part the brief pins, taken as it is."""
    return Choice(part, 1.0, stars_of(part), pinned=True)
