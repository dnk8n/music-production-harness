"""A phrase comes round (spec/components/briefs.md, REQ-ASM-21).

One bar over and over is a loop, and a phrase is a loop that goes somewhere. So a
kick, a backbeat, a closed hat or a conga whose pattern is a single bar is written out
over a phrase, and turns where the phrase does: a little in its fourth bar, and more in
its eighth (``turned``). Each turns as its class does (REQ-BEN-22): the kick pushes into
the next bar, the backbeat picks up and then fills, the hat leaves the end of the bar
open for them, and a hand fills it with soft strokes. The other bars play as they were
written, and so does what keeps time over them: a shaker, a ride, a bell, a clave. A
pattern that counts its strokes, with a ramp or velocities of its own, moves already, and
a stroke more or less would throw it out.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from mph.bench.score import BAR, GHOST, bars_of
from mph.brief.fit import REST

PHRASE, HALF = 8, 4  # bars: where it comes round, and where it turns a little on the way
BEATS = 4
KICK, HAT, HAND = "kick", "chh", "conga"
BACKBEAT = frozenset({"clap", "snare"})
ROLES = BACKBEAT | {KICK, HAT, HAND}  # those that turn
COUNTED = ("ramp", "velocities")
HIT = "x"

Bar = Sequence[str]


def turned(body: Mapping[str, Any], role: str) -> tuple[dict[str, Any], str]:
    """A drum's body written out over a phrase, and in words how it turns. As it is, with
    no words, where it has several bars already or nothing to turn."""
    written = bars_of(body["grid"]) if "grid" in body else []
    if role not in ROLES or len(written) != 1 or any(name in body for name in COUNTED):
        return dict(body), ""
    bar = written[0]
    little, more, said = _turns(role, bar)
    if little == more == bar:
        return dict(body), ""
    bars = [*[bar] * (HALF - 1), little, *[bar] * (PHRASE - HALF - 1), more]
    bars = bars[:HALF] if little == more else bars
    return {**body, "grid": f" {BAR} ".join(" ".join(row) for row in bars)}, said


def loop(body: Mapping[str, Any], role: str) -> dict[str, Any]:
    """A drum's body as the one bar it was before ``turned`` wrote it out, or as it is when
    it goes another way."""
    if "grid" not in body or len(written := bars_of(body["grid"])) == 1:
        return dict(body)
    one = {**body, "grid": " ".join(written[0])}
    return one if bars_of(turned(one, role)[0]["grid"]) == written else dict(body)


def _turns(role: str, bar: Bar) -> tuple[Bar, Bar, str]:
    """A phrase's fourth bar and its eighth, and what happens in them, in words."""
    beat, eighth = len(bar) // BEATS, max(len(bar) // PHRASE, 1)
    if role == KICK:
        return _pushed(bar, eighth)
    if role == HAT:
        rests = [[*bar[:-n], *[REST] * n] for n in (eighth, beat)]
        return rests[0], rests[1], "leaves the end of every fourth bar open"
    if role == HAND:
        fills = [_filled(bar, n) for n in (beat, 2 * beat)]
        return fills[0], fills[1], "fills the end of every fourth bar with soft strokes"
    after = set(bar[-beat + 1 :])
    if REST in (bar[beat], bar[-beat]) or after != {REST}:  # no backbeat, or one that
        return bar, bar, ""  # picks up in every bar
    picks_up, fills_in = [*bar[:-1], GHOST], [*bar[:-2], GHOST, HIT]
    return picks_up, fills_in, "picks up at the end of every fourth bar, and fills every eighth"


def _pushed(bar: Bar, eighth: int) -> tuple[Bar, Bar, str]:
    """The kick pushes into the next bar with a soft stroke just before it, or where its
    last one is that near already, leaves that one out."""
    if set(bar[-eighth - 1 :]) == {REST}:
        found = [*bar[:-eighth], GHOST, *bar[len(bar) - eighth + 1 :]]
        return found, found, "pushes out of every fourth bar with a soft stroke"
    last = max((n for n, symbol in enumerate(bar) if symbol != REST), default=0)
    found = [*bar[:last], REST, *bar[last + 1 :]]
    return found, found, "leaves the last stroke of every fourth bar out"


def _filled(bar: Bar, steps: int) -> Bar:
    """A bar whose last steps have a soft stroke wherever they rested."""
    return [*bar[:-steps], *(GHOST if s == REST else s for s in bar[-steps:])]
