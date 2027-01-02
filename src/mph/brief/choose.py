"""Choosing the parts for a brief (spec/components/briefs.md: REQ-ASM-03,
REQ-ASM-05, REQ-ASM-17).

Each candidate is scored from 0 to 1: how well it fits the brief's styles, by
their weights, times its stars out of five (a part nobody rated counts as a
pass), times how many of the tags asked for it carries. The choice is drawn
by seed from the best few, those with at least half the best score, each as
likely as its score, so parts that fit equally well take turns and one that
fits only one style of a blend gets a turn now and then. Each draw has its
own random numbers, made from the seed and what it is for, so a change to
one slot leaves the other choices alone.

A track has the tempo and the swing of its styles, by their weights, and plays on
one grid, sixteenths or triplets: the one their patterns are mostly written on. A
pattern on the other is chosen only for a role that has nothing else, since a shaker
in triplets over hats in sixteenths sounds like neither.

A line's sound that only a variant with a control pushed to the end of its range
gave is drawn when there is no other.

A form counts by how much of its cast the parts can play, too.

A slot no part fits gets a stand-in: the choice is made again whatever the
parts' styles. A tag that none of them carries doesn't count. A pinned part
is taken as it is, and one the track had already is kept (REQ-ASM-16), unless
it stood in for one that has come since.
"""

from __future__ import annotations

import functools
import hashlib
import random
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from mph.bench.score import STANDARD_TAKES, STRAIGHT, TRIPLETS, bars_of
from mph.brief import harmony
from mph.brief.brief import Brief
from mph.brief.fit import offbeats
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
UNPLAYED = 0.5  # what a form with a role that nobody can play counts for, at most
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


def _its_own(registry: Registry, style: str) -> list[tuple[Part, float]]:
    """The patterns that fit a style, and how much each says about it: the style's share
    of all it fits. Four to the floor fits most styles, so it says little of any one."""
    fitting = [p for p in registry.of(PATTERN) if p.fit(style) > 0]
    return [(p, p.fit(style) / sum(p.styles.values())) for p in fitting]


def mostly_triplets(registry: Registry, styles: Mapping[str, float]) -> bool:
    """Whether a blend plays in triplets: each style says which grid its own patterns
    are mostly on, with its weight behind it."""
    said = {True: 0.0, False: 0.0}
    for style, weight in styles.items():
        shares = {True: 0.0, False: 0.0}
        for part, share in _its_own(registry, style):
            shares[in_triplets(part)] += share
        if any(shares.values()):
            said[shares[True] > shares[False]] += weight
    return said[True] > said[False]


def styled_tempo(registry: Registry, styles: Mapping[str, float]) -> float:
    """A blend's tempo: the mean tempo of each style's own patterns, by its weight."""
    return round(_blended(registry, styles, _tempo_of, DEFAULT_BPM), 3)


def styled_swing(registry: Registry, styles: Mapping[str, float]) -> float:
    """A blend's swing, in whole hundredths: each style's own, by its weight."""
    return round(_blended(registry, styles, _swing_of, STRAIGHT), 2)


def _blended(
    registry: Registry,
    styles: Mapping[str, float],
    says: Callable[[str, Sequence[tuple[Part, float]]], float],
    unsaid: float,
) -> float:
    """What each style of a blend says by the patterns that fit it, by its weight. One that
    no pattern fits has no say."""
    own = {style: patterns for style in styles if (patterns := _its_own(registry, style))}
    weights = sum(styles[style] for style in own)
    said = sum(styles[style] * says(style, patterns) for style, patterns in own.items())
    return said / weights if weights else unsaid


def _tempo_of(_style: str, own: Sequence[tuple[Part, float]]) -> float:
    return sum(share * p.bpm for p, share in own) / sum(share for _, share in own)


def _swing_of(style: str, own: Sequence[tuple[Part, float]]) -> float:
    """The mean swing of the patterns that are a style's own, by the notes each plays where
    swing moves them. One that fits the style less than half as well as can be says
    nothing of it, nor one that was written, not played, unless it says how it swings."""
    said = [
        (share * offbeats(p.body), STRAIGHT if p.swing is None else p.swing)
        for p, share in own
        if p.fit(style) >= CLOSE and (p.swing is not None or not p.made)
    ]
    notes = sum(count for count, _ in said)
    return sum(count * swing for count, swing in said) / notes if notes else STRAIGHT


def on_grid(found: Sequence[Part], *, triplets: bool) -> list[Part]:
    """The patterns on a track's grid, or all of them when none is."""
    return [p for p in found if in_triplets(p) == triplets] or list(found)


def sounds(registry: Registry, role: str, brief: Brief) -> list[Part]:
    """The sounds that could play a role, of those the brief allows. One that only a
    declared variant's take gave stands back for a line's others: a control pushed to
    the end of its range needn't answer an accent, and a track's sounds must."""
    found = [p for p in registry.of(SOUND, role) if allowed(brief, p)]
    if any(harmony.pitched(p.body) for p in registry.of(PATTERN, role)):
        return [p for p in found if not _pushed(p)] or found
    return found


def _pushed(part: Part) -> bool:
    """Whether every take a part came from is of a variant its score declares."""
    return bool(part.sources) and all(s.variant not in STANDARD_TAKES for s in part.sources)


def carried(parts: Iterable[Part], tags: Iterable[str]) -> tuple[str, ...]:
    """Those of the tags that at least one of the parts carries."""
    known = {tag for part in parts for tag in part.tags}
    return tuple(tag for tag in tags if tag in known)


def fit(part: Part, styles: Mapping[str, float]) -> float:
    """How well a part goes with the brief's blend, from 0 to 1: how well it fits each
    of the styles, by their weights."""
    return sum(weight * part.fit(style) for style, weight in styles.items())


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
    few = _few(ranked)
    return draw.choices(few, weights=[s.score for s in few])[0] if few[0].score > 0 else few[0]


def _few(ranked: Sequence[Scored]) -> list[Scored]:
    """The best few, those the seed draws from."""
    return [s for s in ranked[:BEST_FEW] if s.score >= CLOSE * ranked[0].score]


def pinned(part: Part, stars_of: StarsOf = recorded_stars) -> Choice:
    """A part the brief pins, taken as it is."""
    return Choice(part, 1.0, stars_of(part), pinned=True)


# --- a form (REQ-ASM-17) -------------------------------------------------------------------


def forms(registry: Registry, brief: Brief, stars_of: StarsOf = recorded_stars) -> list[Part]:
    """The forms that fit a brief's styles and that some seed would draw for it."""
    found = registry.of(FORM)
    tags = carried(found, brief.tags.get(FORM, ()))
    worth = functools.partial(playable, registry, brief)
    return [s.part for s in _few(_scored(found, brief.styles, tags, stars_of, worth))]


def playable(registry: Registry, brief: Brief, form: Part) -> float:
    """How much of a form's cast the parts can play, from 0 to 1. The more of it they
    can't, the faster it counts for less."""
    roles, triplets = form.roles(), mostly_triplets(registry, brief.styles)
    share = sum(_covered(registry, brief, role, triplets) for role in roles) / len(roles)
    return 1.0 if share == 1 else share**2 * UNPLAYED


def _covered(registry: Registry, brief: Brief, role: str, triplets: bool) -> bool:
    """Whether a pattern on the track's grid and a sound that the brief allows fit its
    styles for a role."""
    if any(role == key.rpartition(".")[2] for key in brief.parts):
        return True
    written = on_grid(patterns(registry, role), triplets=triplets)
    kinds = (written, sounds(registry, role, brief))
    return all(any(fit(part, brief.styles) > 0 for part in found) for found in kinds)
