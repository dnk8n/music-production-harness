"""Fitting a chosen part to its slot (spec/components/briefs.md, REQ-ASM-09).

- **Bars.** A pattern repeats from the track's first bar, so ``rotated``
  turns its rows for a section that starts partway through one repeat: the
  pattern then starts on the section's first bar, and the section's end cuts
  it.
- **Hands.** One pair of hands plays a hi-hat, so a closed hat with a feel
  leaves the steps where the open hat it chokes plays (``clear_of``): struck
  a few milliseconds late there, it would cut the open hat off as it starts.
- **Swing.** A track has one swing (REQ-BEN-13): the chosen patterns' own,
  weighed by how many notes each plays on the sixteenths swing moves, so a
  straight kick doesn't pull a swung hat straight.
- **Knobs.** ``with_knobs`` sets the values a brief keeps (REQ-PRT-04): a
  voice's own field, or a control of its synth.

Its key is ``harmony.py``'s, and its feel ``feel.py``'s.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

from mph.bench.score import BAR, CHANCES, STEPS, STRAIGHT, VELOCITY, bars_of

ROWS = ("notes", "gate", "grid", "accent", "slide", "syllables")  # a voice's rows, bar by bar
VOICE_FIELDS = frozenset({"gain_db", "seconds", "humanise", *CHANCES})  # knobs a voice has itself
REST = "."
PULSE_BARS = 16  # long enough for a pulse of any length to show where it lands


def repeats_every(body: Mapping[str, Any]) -> int:
    """The bars a voice's rows repeat over: 1 when it has no rows of several bars."""
    if any(k in body for k in ("pulse", "slices", "phrases")):
        return 1
    return max((len(bars_of(str(body[row]))) for row in ROWS if row in body), default=1)


def rotated(body: Mapping[str, Any], bars: int) -> dict[str, Any]:
    """The body with its rows turned, so its first bar plays ``bars`` bars in."""
    every = repeats_every(body)
    if every == 1 or bars % every == 0:
        return dict(body)
    found = dict(body)
    for row in (r for r in ROWS if r in found):
        written = bars_of(str(found[row]))
        turned = [written[(n - bars) % len(written)] for n in range(len(written))]
        found[row] = f" {BAR} ".join(" ".join(bar) for bar in turned)
    return found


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


def _repeats(bars: list[str], every: int) -> bool:
    return len(bars) % every == 0 and all(b == bars[n % every] for n, b in enumerate(bars))


def offbeats(body: Mapping[str, Any]) -> float:
    """Notes a bar on the sixteenths swing moves: every second one (REQ-BEN-13)."""
    if pulse := int(body.get("pulse", 0)):
        steps = range(0, PULSE_BARS * STEPS, pulse)
        return sum(step % 2 for step in steps) / PULSE_BARS
    if "slices" in body:  # one to an eighth note
        return 0.0
    found, bars = 0, 0
    phrases = body.get("phrases")
    for line in phrases.values() if phrases else [body]:
        rows = bars_of(str(line.get("gate") or line.get("grid") or ""))
        bars += len(rows)
        found += sum(
            symbol in VELOCITY and len(row) == STEPS and step % 2 == 1
            for row in rows
            for step, symbol in enumerate(row)
        )
    return found / bars if bars else 0.0


def swing(played: Iterable[tuple[Mapping[str, Any], float | None]]) -> float:
    """One swing for the patterns that play together, each a body and the swing of
    its take: each one's own, weighed by the notes it plays where swing moves them."""
    weighed = [(offbeats(body), STRAIGHT if own is None else own) for body, own in played]
    total = sum(weight for weight, _ in weighed)
    if total == 0:
        return STRAIGHT
    return round(sum(weight * found for weight, found in weighed) / total, 3)


def with_knobs(
    voice: Mapping[str, Any], knobs: Mapping[str, float]
) -> tuple[dict[str, Any], list[str]]:
    """The voice with a brief's knob values, and the knobs nothing in it takes."""
    found = dict(voice)
    lost = []
    synthesised = bool(found.get("sound", {}).get("synth"))
    for name, value in knobs.items():
        if name in VOICE_FIELDS:
            found[name] = value
        elif synthesised:
            found["params"] = {**found.get("params", {}), name: value}
        else:
            lost.append(name)
    return found, lost
