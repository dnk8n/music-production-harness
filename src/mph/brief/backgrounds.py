"""A background grows through its track (spec/components/briefs.md, REQ-ASM-22).

Rain, a crowd or the crackle of a record isn't a part that comes in, but the air that a
track is in. One that plays in every section (``throughout``) never stops, and never
plays the same again: each stroke of mph's rain is other rain, and lasts until the next
has come in over it (``lasting``), and each stroke of a recording goes on where the last
one left off (``going_on``). It grows, by its strip alone: nobody can make it out at
first, it can just be heard at the track's midpoint, and it is heavy at the end
(``grown``). It outlasts the last beat, and is gone two bars later (``ringing_out``).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from mph.bench import kit
from mph.bench.mix import SILENT_DB
from mph.bench.score import BEATS, START, START_DIGITS
from mph.brief import fit, knobs
from mph.brief.assembly import Voice
from mph.brief.follow import LEVEL
from mph.brief.forms import Section
from mph.brief.turns import Points, between, joined, plain, read, written

BACKGROUNDS = frozenset({"place", "crackle", "far"})  # the roles that play at a place's level
LOWPASS = "lowpass"
GROWS = (LEVEL, LOWPASS)  # what of its strip moves as it grows
LEVELS = (-34.0, -24.0, 4.0)  # dB, of its strip: at the first bar, the midpoint and the end
OPENS = (1000.0, 16000.0)  # Hz, its low-pass: at the first bar and the end
TAIL_BARS = 2  # after the last bar: it holds for the first of them and is gone in the next
JOIN_S = 1.0  # a recording's next stroke comes in over this long, as the last one goes


def throughout(sections: Sequence[Section]) -> frozenset[str]:
    """The backgrounds that play in every section. None, when the track opens on one
    alone: that one is there to be heard."""
    if not set(sections[0].roles) - BACKGROUNDS:
        return frozenset()
    return frozenset(r for r in BACKGROUNDS if all(r in s.roles for s in sections))


# --- it never stops ------------------------------------------------------------------------


def lasting(table: dict[str, Any], role: str, bpm: float) -> str:
    """Let each stroke of mph's rain last until the next has come in over it
    (REQ-ASM-09), and say so in words."""
    between_s = fit.between_strokes(table) * BEATS * 60 / bpm
    if knobs.player(table, role) != kit.WEATHER or math.isinf(between_s):
        return ""
    params = table.get("params", {})
    length = round(between_s + {**knobs.controls(table, role), **params}["release"], 1)
    table["params"] = {**params, "length": length}
    return f"each stroke {length:g} seconds long, until the next has come in over it"


def going_on(table: dict[str, Any], lasts: float, bpm: float, bars: tuple[int, int]) -> str:
    """Let each stroke of a recording go on where the last one left off, over the bars its
    voice plays, and from another place once the ``lasts`` seconds there are of it are
    over; and say so in words. A pattern that waits for longer than it lasts is struck
    twice as often, until it doesn't."""
    bar_s, speed = BEATS * 60 / bpm, float(table.get("params", {}).get("rate", 1.0))
    start = float(table["sound"].get(START, 0.0))
    there = (lasts - start) / speed - JOIN_S  # seconds of the track that one stroke can fill

    def enough(body: Mapping[str, Any]) -> bool:
        return fit.between_strokes(body) * bar_s + JOIN_S <= there

    found = dict(table)
    while not enough(found) and (oftener := fit.twice_as_often(found)):
        found = oftener
    struck, every = fit.strokes(found), fit.between_strokes(found)
    if len(struck) != 1 or not enough(found):
        return ""
    first = struck[0] + 1 + every * max(0, math.ceil((bars[0] - 1 - struck[0]) / every))
    starts = [
        (first + n * every, start + speed * (n * every * bar_s % (there - every * bar_s)))
        for n in range(math.ceil((bars[1] + 1 - first) / every))
    ]
    oftener_said = "" if found == table else f", struck every {every:g} bars to have enough of it"
    table.update(found)
    table["seconds"] = plain(every * bar_s)
    table["params"] = {**table.get("params", {}), "attack": JOIN_S, "release": JOIN_S}
    table["knobs"] = {**table.get("knobs", {}), START: _in_runs(starts)}
    return f"each stroke goes on in its recording where the last one left off{oftener_said}"


def _in_runs(starts: Sequence[tuple[float, float]]) -> list[list[float]]:
    """Where in its recording each stroke starts, as a lane: the first and the last of each
    run of them that only goes forward."""
    last = len(starts) - 1
    return [
        [plain(bar), round(second, START_DIGITS)]
        for n, (bar, second) in enumerate(starts)
        if n in (0, last) or starts[n - 1][1] > second or starts[n + 1][1] < second
    ]


# --- it grows ------------------------------------------------------------------------------


def grown(
    tables: dict[str, dict[str, Any]],
    voices: Sequence[Voice],
    sections: Sequence[Section],
    *,
    as_written: bool,
) -> dict[str, str]:
    """Let each background that plays all the way through grow, by its strip; how, in
    words, for each of its voices. One whose mix moves it, in a track that the mix moves
    as it was written (``as_written``), stays as it is."""
    roles, end = throughout(sections), sections[-1].last + 1
    middle = 1 + round(sections[-1].last / 2)
    level = ((1.0, LEVELS[0]), (float(middle), LEVELS[1]), (float(end), LEVELS[2]))
    said = {}
    for voice in voices:
        table = tables[voice.name]
        strip, automate = dict(table.get("mix", {})), table.get("automate", {})
        if voice.role not in roles or (as_written and set(GROWS) & automate.keys()):
            continue
        strip.pop(LEVEL, None)
        lanes = {LEVEL: _over(level, LEVEL, voice, sections)}
        top = min(float(strip.get(LOWPASS) or OPENS[1]), OPENS[1])
        if top > OPENS[0]:
            strip.pop(LOWPASS, None)
            opens = ((1.0, OPENS[0]), (float(end), top))
            lanes[LOWPASS] = _over(opens, LOWPASS, voice, sections)
        _through(table, strip, {**automate, **{k: written(lane) for k, lane in lanes.items()}})
        said[voice.name] = (
            f"grows through the whole track: too quiet to make out at first, just heard at bar "
            f"{middle}, heavy at the end, and gone {TAIL_BARS} bars after it"
        )
    return said


def to_hear(voices: Sequence[Voice]) -> str:
    """What to listen for in a track with one that grows, or ""."""
    lanes = (v.table.get("automate", {}).get(LEVEL, ()) for v in voices if v.role in BACKGROUNDS)
    for (_, first), (middle, _), *_ in (lane for lane in lanes if len(lane) > 1):
        if first == LEVELS[0]:
            return f" Its background grows: just heard halfway (bar {middle}), heavy at the end."
    return ""


def _through(table: dict[str, Any], strip: dict[str, Any], automate: dict[str, Any]) -> None:
    """Put a voice through a strip: what of it moves has no still setting beside it."""
    still = {name: found for name, found in strip.items() if name not in automate}
    table.pop("mix", None)
    table.update({"mix": still} if still else {})
    table["automate"] = automate


def _over(lane: Points, name: str, voice: Voice, sections: Sequence[Section]) -> Points:
    """Those bars of a lane of the whole track that a voice plays in."""
    runs: list[tuple[int, int]] = []
    for section in (sections[n] for n in voice.sections):
        if runs and runs[-1][1] + 1 == section.first:
            runs[-1] = (runs[-1][0], section.last)
        else:
            runs.append((section.first, section.last))
    found = joined([(first, last, between(lane, name, first, last)) for first, last in runs])
    return ((runs[0][0], found),) if isinstance(found, float) else found


# --- it outlasts the last beat ---------------------------------------------------------------


def ringing_out(
    tables: Mapping[str, dict[str, Any]], voices: Sequence[Voice], sections: Sequence[Section]
) -> bool:
    """Let each background that plays all the way through sound on after the last beat,
    as loud as it is there, and then go; whether any does."""
    last, roles = len(sections) - 1, throughout(sections)
    end = sections[-1].last + 1
    there = [v for v in voices if v.role in roles and v.sections[-1] == last]
    for voice in there:
        table = tables[voice.name]
        strip, automate = dict(table.get("mix", {})), dict(table.get("automate", {}))
        level = read(automate[LEVEL]) if LEVEL in automate else float(strip.get(LEVEL, 0.0))
        own = between(level, LEVEL, sections[voice.sections[0]].first, end - 1)
        before, holds = ((), own) if isinstance(own, float) else (own, own[-1][1])
        gone = ((end + 1, holds), (end + TAIL_BARS, SILENT_DB))
        _through(table, strip, {**automate, LEVEL: written((*before, *gone))})
    return bool(there)


def tail_s(bpm: float) -> float:
    """How long a track with such a background sounds on after its last bar."""
    return round(TAIL_BARS * BEATS * 60 / bpm, 1)
