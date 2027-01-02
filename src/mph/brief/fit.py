"""Fitting a chosen part to its slot (spec/components/briefs.md, REQ-ASM-09).

- **Bars.** A pattern repeats from the track's first bar, so ``rotated``
  turns its rows for a section that starts partway through one repeat: the
  pattern then starts on the section's first bar, and the section's end cuts
  it.
- **Hands.** One pair of hands plays a hi-hat, so a closed hat with a feel
  leaves the steps where the open hat it chokes plays (``clear_of``): struck
  a few milliseconds late there, it would cut the open hat off as it starts.
- **Pieces.** A break's pattern numbers the pieces its break is cut to. On a
  recording with fewer, ``in_pieces`` plays the one eight before, which is the
  same eighth of the bar.

Its tempo and swing are its styles' (``choose.py``), its key is ``harmony.py``'s, its feel
``feel.py``'s and its knobs ``knobs.py``'s. ``offbeats`` counts the notes that swing moves
(REQ-BEN-13), so that a straight kick says nothing of how a style swings.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from itertools import pairwise
from typing import Any

from mph.bench.score import BAR, CHOP_SLICES, STEPS, VELOCITY, bars_of

ROWS = ("notes", "gate", "grid", "accent", "slide", "syllables")  # a voice's rows, bar by bar
CHOP = ("chop", "pitch", "reverse", "roll", "soft")  # a chopped break's (REQ-BEN-27)
THROWS = "throws"  # and one more for each send it is thrown to (REQ-MIX-07)
REST = "."
PULSE_BARS = 16  # long enough for a pulse of any length to show where it lands


def repeats_every(body: Mapping[str, Any]) -> int:
    """The bars a voice's rows repeat over: 1 when it has no rows of several bars."""
    if any(k in body for k in ("pulse", "slices", "phrases")):
        return 1
    rows = [str(body[row]) for row in (*ROWS, *CHOP) if row in body]
    rows += [str(row) for row in body.get(THROWS, {}).values()]
    return max((len(bars_of(row)) for row in rows), default=1)


def rotated(body: Mapping[str, Any], bars: int) -> dict[str, Any]:
    """The body with its rows turned, so its first bar plays ``bars`` bars in."""
    every = repeats_every(body)
    if every == 1 or bars % every == 0:
        return dict(body)
    turns = (*ROWS, *CHOP)
    found: dict[str, Any] = {k: _turned(str(v), bars) if k in turns else v for k, v in body.items()}
    if THROWS in found:
        found[THROWS] = {send: _turned(str(row), bars) for send, row in found[THROWS].items()}
    return found


def _turned(row: str, bars: int) -> str:
    written = bars_of(row)
    turned = [written[(n - bars) % len(written)] for n in range(len(written))]
    return f" {BAR} ".join(" ".join(bar) for bar in turned)


def clear_of(body: Mapping[str, Any], others: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """A drum's body with a rest on every step where one of the others plays. All
    of them repeat from the track's first bar, so its grid grows to as many bars
    as they take to come round together."""
    grids = [bars_of(str(o["grid"])) for o in others if "grid" in o]
    if "grid" not in body or not grids:
        return dict(body)
    own = bars_of(str(body["grid"]))
    bars = []
    for bar in range(math.lcm(len(own), *(len(g) for g in grids))):
        row = own[bar % len(own)]
        theirs = [g[bar % len(g)] for g in grids]
        taken = {n for t in theirs if len(t) == len(row) for n, s in enumerate(t) if s != REST}
        bars.append(" ".join(REST if n in taken else s for n, s in enumerate(row)))
    repeated = next(n for n in range(1, len(bars) + 1) if _repeats(bars, n))
    return {**body, "grid": f" {BAR} ".join(bars[:repeated])}


def in_pieces(body: Mapping[str, Any], pieces: int) -> dict[str, Any]:
    """A break's pattern on a recording that a score cuts to so many pieces: a number
    above them plays the one eight before, or goes round when there are fewer than that
    (REQ-BEN-27)."""

    def there(number: int) -> int:
        while number > max(pieces, CHOP_SLICES):
            number -= CHOP_SLICES
        return (number - 1) % pieces + 1

    found = dict(body)
    if "slices" in found:
        found["slices"] = [there(int(n)) for n in found["slices"]]
    if "chop" in found:
        row = (str(there(int(s))) if s.isdigit() else s for s in str(found["chop"]).split())
        found["chop"] = " ".join(row)
    return found


def _repeats(bars: list[str], every: int) -> bool:
    return len(bars) % every == 0 and all(b == bars[n % every] for n, b in enumerate(bars))


def strokes(body: Mapping[str, Any]) -> list[float]:
    """Where in a drum's grid each of its strokes falls, in bars from its first."""
    return [
        bar + place / len(row)
        for bar, row in enumerate(bars_of(str(body.get("grid", REST))))
        for place, symbol in enumerate(row)
        if symbol != REST
    ]


def between_strokes(body: Mapping[str, Any]) -> float:
    """The shortest time from one stroke of a drum's pattern to the next, in bars, from
    its last to its first as it comes round too."""
    if pulse := int(body.get("pulse", 0)):
        return pulse / STEPS
    if not (struck := strokes(body)):
        return math.inf
    bars = len(bars_of(str(body["grid"])))
    return min(after - at for at, after in pairwise([*struck, bars + struck[0]]))


def twice_as_often(body: Mapping[str, Any]) -> dict[str, Any] | None:
    """A grid of a single stroke in half as many bars, or None where that can't be."""
    bars, struck = bars_of(str(body.get("grid", REST))), strokes(body)
    half = len(bars) // 2
    if len(struck) != 1 or len(bars) % 2:
        return None
    own = bars[:half] if struck[0] < half else bars[half:]
    return {**body, "grid": f" {BAR} ".join(" ".join(bar) for bar in own)}


def offbeats(body: Mapping[str, Any]) -> float:
    """Notes a bar on the sixteenths swing moves: every second one (REQ-BEN-13),
    a chopped break's slices among them (REQ-BEN-27)."""
    if pulse := int(body.get("pulse", 0)):
        steps = range(0, PULSE_BARS * STEPS, pulse)
        return sum(step % 2 for step in steps) / PULSE_BARS
    if "slices" in body:  # one to an eighth note
        return 0.0
    found, bars = 0, 0
    phrases = body.get("phrases")
    for line in phrases.values() if phrases else [body]:
        rows = bars_of(str(line.get("gate") or line.get("grid") or line.get("chop") or ""))
        bars += len(rows)
        found += sum(
            (symbol in VELOCITY or symbol.isdigit()) and len(row) == STEPS and step % 2 == 1
            for row in rows
            for step, symbol in enumerate(row)
        )
    return found / bars if bars else 0.0
