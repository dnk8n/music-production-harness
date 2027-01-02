"""The mix inside a score (spec/components/mix.md, REQ-MIX-01 to REQ-MIX-03 and
REQ-MIX-06 to REQ-MIX-08).

A voice's ``mix`` table is its channel strip: filters, level, pan and what it
sends to each of the score's ``sends``. A send is a shared effect, a delay, a
reverb, a phaser, a drive or a chorus, that returns through a strip of its own, and
``[master]`` is the strip everything sums into. An ``automate`` table moves
strip controls over the bars as lanes of points, and a send's moves its
effect's settings too. A ``throws`` row opens one of a voice's sends on some
steps of its pattern only. This module holds the mix as data and the
arithmetic of its lanes; ``scmix.py`` turns it into SuperCollider synths.
"""

from __future__ import annotations

import bisect
import math
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from typing import Any

FREQUENCIES = ("highpass", "lowpass")  # move evenly in octaves; levels move in dB
LEVELS = ("level",)
TURNED = ("resonance", "pan", "width")  # and these evenly in their own units (REQ-MIX-06, 08)
MOVABLE = (*FREQUENCIES, *LEVELS, *TURNED)  # on any strip; a voice's or return's sends move too
HERTZ = frozenset({*FREQUENCIES, "low", "high", "tone", "cutoff", "brass", "shine", "freq"})
# the controls in Hz, of a strip, an effect or a synth: heard, and so moved, in octaves
STRIP_KEYS = frozenset({"highpass", "lowpass", "resonance", "level", "pan", "width", "send"})
AS_IT_IS = 1.0  # a strip's width unless it is set: what the sides don't share is left alone
SILENT_DB = -90.0  # at or below this, a level or send is silence (REQ-MIX-03)
SMOOTH_S = 0.005  # how long mph_strip takes to move a control, so a jump doesn't click
LOWEST_HZ, HIGHEST_HZ = 10.0, 30000.0
DELAY, REVERB, PHASER, DRIVE = "delay", "reverb", "phaser", "drive"
CHORUS = "chorus"
EFFECTS: dict[str, dict[str, float]] = {  # each kind's settings and their defaults
    DELAY: {"beats": 0.0, "feedback": 0.4, "lowpass": 3000.0, "pingpong": 0.0},
    REVERB: {"decay_s": 0.0, "damping": 6000.0, "predelay_ms": 20.0},
    PHASER: {"beats": 0.0, "low": 300.0, "high": 4000.0},
    DRIVE: {"drive": 0.0, "tone": 5000.0},
    CHORUS: {"rate": 0.0, "sweep_ms": 3.7, "tone": 8000.0},
}
REQUIRED = {DELAY: "beats", REVERB: "decay_s", PHASER: "beats", DRIVE: "drive", CHORUS: "rate"}
# The settings automation can move, by kind (REQ-MIX-06). A delay's own low-pass
# can't: ``automate.lowpass`` moves its return strip's, as on any strip.
EFFECT_MOVES = {
    DELAY: ("beats", "feedback"),
    REVERB: ("decay_s",),
    PHASER: ("low", "high"),
    DRIVE: ("drive", "tone"),
    CHORUS: ("rate", "sweep_ms", "tone"),
}
RENOISE_KINDS = frozenset({DELAY, REVERB})  # the sends the Renoise mixer plan builds
RENOISE_MOVES = frozenset({*FREQUENCIES, *LEVELS})  # and the controls it automates
MAX_SENDS = 4  # sends one strip can feed (the strip synth's bus inputs)
MAX_PREDELAY_MS = 500.0
MAX_DELAY_S = 4.0
MAX_DRIVE_DB = 36.0
MAX_SWEEP_BEATS = 256.0  # a phaser's slowest sweep: 64 bars


# What each setting that isn't a level or a frequency goes from and to, and how that is said.
RANGES: dict[str, tuple[float, float, str]] = {
    "resonance": (0.0, 1.0, "0 to 1"),
    "pan": (-1.0, 1.0, "-1 (left) to 1 (right)"),
    "width": (0.0, 2.0, "0 (mono) through 1 (as it is) to 2"),
    "beats": (1 / 64, MAX_SWEEP_BEATS, "above 0 up to 8 for a delay and 256 for a phaser"),
    "feedback": (0.0, 0.98, "0 to 0.98"),
    "decay_s": (0.05, 30.0, "above 0 up to 30 s"),
    "drive": (0.0, MAX_DRIVE_DB, f"0 to {MAX_DRIVE_DB:g} dB"),
    "rate": (0.02, 10.0, "0.02 to 10 sweeps a second"),
    "sweep_ms": (0.1, 20.0, "0.1 to 20 ms"),
    "start": (0.0, math.inf, "0 s to the end of its recording"),
}


Reader = Callable[[object, str], float]  # a value as a score writes it, and where it stands


class MixError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Lane:
    """One control's automation: points of (bar, value), bars from 1 (REQ-MIX-03)."""

    target: str
    points: tuple[tuple[float, float], ...]

    @property
    def in_octaves(self) -> bool:
        return self.target in HERTZ

    def at(self, bar: float) -> float:
        """The value at a place in the track; after a jump, the value it jumped to."""
        bars = [b for b, _ in self.points]
        after = bisect.bisect_right(bars, bar)
        if after == 0:
            return self.points[0][1]
        if after == len(self.points):
            return self.points[-1][1]
        (start, low), (end, high) = self.points[after - 1], self.points[after]
        return between(low, high, (bar - start) / (end - start), octaves=self.in_octaves)

    def middle(self, bars: int) -> float:
        """The middle of the values it has over a track of ``bars``: the median, bar
        by bar, where it is held in a track it wasn't written for (REQ-ASM-11)."""
        return statistics.median_low(self.at(bar) for bar in range(1, bars + 1))


def between(low: float, high: float, share: float, *, octaves: bool) -> float:
    """``share`` of the way from ``low`` to ``high``: in octaves for a frequency,
    in dB (from no lower than silence) for a level, and evenly for the rest."""
    if octaves:
        return float(low * (high / low) ** share)
    low, high = max(low, SILENT_DB), max(high, SILENT_DB)
    return low + (high - low) * share


@dataclass(frozen=True, slots=True)
class Strip:
    """A channel strip (REQ-MIX-01). A filter set to 0 Hz is off unless a lane moves it."""

    highpass: float = 0.0
    lowpass: float = 0.0
    resonance: float = 0.0
    level: float = 0.0  # dB
    pan: float = 0.0  # -1 left, 1 right: a balance
    sends: tuple[tuple[str, float], ...] = ()  # send name, dB
    lanes: tuple[Lane, ...] = ()
    width: float = AS_IT_IS  # how much of what the sides don't share is kept (REQ-MIX-08)

    def lane(self, target: str) -> Lane | None:
        return next((lane for lane in self.lanes if lane.target == target), None)

    def uses(self, control: str) -> bool:
        """True when a filter is on: set, or moved by a lane."""
        return bool(getattr(self, control)) or self.lane(control) is not None

    @property
    def widens(self) -> bool:
        """True when its width is anything but as it is."""
        return self.width != AS_IT_IS or self.lane("width") is not None

    def start(self, control: str) -> float:
        """A control's value before any lane moves it: its lane's first value, or
        the strip's setting (for a send, what the strip sends)."""
        lane = self.lane(control)
        if lane is not None:
            return lane.points[0][1]
        if control in MOVABLE:
            return float(getattr(self, control))
        return dict(self.sends)[control]


@dataclass(frozen=True, slots=True)
class Send:
    """A shared effect and the strip it returns through (REQ-MIX-02)."""

    name: str
    kind: str
    settings: tuple[tuple[str, float], ...]
    strip: Strip
    lanes: tuple[Lane, ...] = ()  # the effect's own settings as they move (REQ-MIX-06)

    def setting(self, name: str) -> float:
        return dict(self.settings)[name]

    def highest(self, name: str) -> float:
        """The highest one of its settings goes: as set, or as its lane moves it."""
        moved = [v for lane in self.lanes if lane.target == name for _, v in lane.points]
        return max(moved, default=self.setting(name))


# --- loading ---------------------------------------------------------------------


def _number(raw: object, where: str) -> float:
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        raise MixError(f"{where} needs a number: {raw!r}")
    return float(raw)


def _frequency(raw: object, where: str) -> float:
    value = _number(raw, where)
    if not LOWEST_HZ <= value <= HIGHEST_HZ:
        raise MixError(f"{where} needs a frequency from {LOWEST_HZ:g} to {HIGHEST_HZ:g} Hz")
    return value


def _decibels(raw: object, where: str) -> float:
    value = _number(raw, where)
    if math.isnan(value) or value == math.inf:
        raise MixError(f"{where} needs a level in dB, or -inf for silence")
    return value


def _sends(raw: object, where: str) -> tuple[tuple[str, float], ...]:
    if not isinstance(raw, dict):
        raise MixError(f"{where}: send names sends and dB, like {{ echo = -8 }}")
    if len(raw) > MAX_SENDS:
        raise MixError(f"{where} feeds {len(raw)} sends; a strip feeds at most {MAX_SENDS}")
    return tuple((str(k), _decibels(v, f"{where}, send {k}")) for k, v in raw.items())


def _point(raw: object, read: Reader, where: str) -> tuple[float, float]:
    pair = raw if isinstance(raw, list) else []
    if len(pair) != 2:  # noqa: PLR2004 - a bar and a value
        raise MixError(f"{where}: a point is [bar, value], like [37, 1200]: {raw!r}")
    bar = _number(pair[0], f"{where}, a point's bar")
    if not math.isfinite(bar) or bar < 1:
        raise MixError(f"{where}: bars count from 1: {raw!r}")
    return bar, read(pair[1], where)


def _within(name: str, raw: object, where: str) -> float:
    """A setting inside its range (``RANGES``)."""
    value = _number(raw, f"{where}, {name}")
    low, high, said = RANGES[name]
    if not low <= value <= high:
        raise MixError(f"{where}: {name} goes from {said}, not {value:g}")
    return value


def _amount(raw: object, where: str) -> float:
    value = _number(raw, where)
    if not math.isfinite(value) or value < SILENT_DB:
        raise MixError(f"{where} needs a number from {SILENT_DB:g}: {value:g}")
    return value


def _reader(target: str, other: Reader) -> Reader:
    """How a lane's values are read: in Hz, inside the control's range, or, for
    a control with neither, as ``other`` reads them."""
    if target in HERTZ:
        return _frequency
    if target in RANGES:
        return partial(_within, target)
    return other


def lane(target: str, raw: object, where: str) -> Lane:
    """One of a strip's or an effect's controls as it moves, from its list of
    [bar, value] points; a level is in dB."""
    return _lane(target, raw, _reader(target, _decibels), where)


def turned(control: str, raw: object, where: str) -> Lane:
    """One of a synth's controls as it turns (REQ-BEN-24), from the same points:
    its own numbers, in Hz for those that are frequencies."""
    return _lane(control, raw, _reader(control, _amount), where)


def _lane(target: str, raw: object, read: Reader, where: str) -> Lane:
    points = tuple(_point(p, read, where) for p in (raw if isinstance(raw, list) else []))
    if not points:
        raise MixError(f"{where} needs a list of [bar, value] points")
    bars = [bar for bar, _ in points]
    if bars != sorted(bars):
        raise MixError(f"{where}: points go in order of their bars")
    if any(bars.count(bar) > 2 for bar in bars):  # noqa: PLR2004 - a jump is two points
        raise MixError(f"{where}: a bar holds at most two points, for a jump")
    return Lane(target, points)


def strip(
    raw: Mapping[str, Any] | None,
    moves: Mapping[str, Any] | None,
    where: str,
    *,
    extra: Mapping[str, Any] | None = None,
) -> Strip | None:
    """A strip from its settings and its ``automate`` table; None if the score
    gives neither. ``extra`` holds settings that belong to something else in
    the same table (a send's effect), so they aren't mistaken for typos."""
    if raw is None and moves is None:
        return None
    settings = {k: v for k, v in (raw or {}).items() if k not in (extra or {})}
    if unknown := set(settings) - STRIP_KEYS:
        shown = ", ".join(sorted(STRIP_KEYS))
        raise MixError(f"{where}: a strip takes {shown}, not {', '.join(sorted(unknown))}")
    resonance = _number(settings.get("resonance", 0.0), f"{where}, resonance")
    pan = _number(settings.get("pan", 0.0), f"{where}, pan")
    if not (0 <= resonance <= 1 and -1 <= pan <= 1):
        raise MixError(f"{where}: resonance goes from 0 to 1, and pan from -1 to 1")
    found = Strip(
        highpass=_frequency(settings["highpass"], where) if "highpass" in settings else 0.0,
        lowpass=_frequency(settings["lowpass"], where) if "lowpass" in settings else 0.0,
        resonance=resonance,
        level=_decibels(settings.get("level", 0.0), f"{where}, level"),
        pan=pan,
        sends=_sends(settings["send"], where) if "send" in settings else (),
        width=_within("width", settings.get("width", AS_IT_IS), where),
    )
    lanes = tuple(
        lane(str(target), points, f"{where}, automate {target}")
        for target, points in (moves or {}).items()
    )
    return replace(found, lanes=lanes)


def thrown(
    own: Strip, send: str, spans: Sequence[tuple[float, float]], *, bar_s: float, where: str
) -> Strip:
    """The strip with one of its sends open only over ``spans`` of bars, at the
    level the strip gives it, and silent the rest of the time (REQ-MIX-07). It
    opens and closes ``SMOOTH_S`` early, so what starts with a span is sent
    from its first sample, and what starts as the span ends isn't sent at all."""
    level = dict(own.sends).get(send)
    if level is None:
        raise MixError(
            f"{where} throws to {send!r}, but its mix sends nothing there: give it a level, "
            f"like send = {{ {send} = -6 }}"
        )
    if own.lane(send) is not None:
        raise MixError(f"{where} throws to {send!r} and automates it: do one of them")
    joined: list[tuple[float, float]] = []
    for start, end in spans:  # a throw that runs on into the next bar is one throw
        if joined and joined[-1][1] == start:
            joined[-1] = (joined[-1][0], end)
        else:
            joined.append((start, end))
    early = SMOOTH_S / bar_s
    points: list[tuple[float, float]] = []
    if not joined or joined[0][0] > 1:
        points.append((1.0, SILENT_DB))
    for start, end in ((max(first - early, 1.0), last - early) for first, last in joined):
        points += [(start, SILENT_DB)] if start > 1 else []
        points += [(start, level), (end, level), (end, SILENT_DB)]
    return replace(own, lanes=(*own.lanes, Lane(send, tuple(points))))


def sends(raw: object) -> tuple[Send, ...]:
    """The score's ``sends`` tables, in the order they are written (REQ-MIX-02)."""
    if not isinstance(raw, dict):
        raise MixError("sends holds one table per send, like [sends.echo]")
    return tuple(_send(str(name), table) for name, table in raw.items())


def _send(name: str, raw: object) -> Send:
    where = f"send {name}"
    if not isinstance(raw, dict) or raw.get("kind") not in EFFECTS:
        raise MixError(f"{where} needs a kind: {', '.join(EFFECTS)}")
    kind = str(raw["kind"])
    known = EFFECTS[kind]
    if REQUIRED[kind] not in raw:
        raise MixError(f"{where}: a {kind} needs {REQUIRED[kind]}")
    table = {k: v for k, v in raw.items() if k not in ("kind", "automate")}
    effect = {k: v for k, v in table.items() if k in known}
    settings = {**known, **{k: _effect_value(k, v, where) for k, v in effect.items()}}
    _check_effect(kind, settings, where)
    moves = raw.get("automate") or {}
    own = {k: v for k, v in moves.items() if k in EFFECT_MOVES[kind]}
    rest = {k: v for k, v in moves.items() if k not in own}
    found = strip(table, rest or None, where, extra=known) or Strip()
    lanes = tuple(lane(str(k), points, f"{where}, automate {k}") for k, points in own.items())
    for moved in lanes:
        for _, value in moved.points:
            _check_effect(kind, {**settings, moved.target: value}, f"{where}, automate")
    return Send(name, kind, tuple(settings.items()), found, lanes)


def _effect_value(name: str, raw: object, where: str) -> float:
    if name == "pingpong":
        if not isinstance(raw, bool):
            raise MixError(f"{where}: pingpong is true or false")
        return float(raw)
    return _number(raw, f"{where}, {name}")


def _check_effect(kind: str, settings: Mapping[str, float], where: str) -> None:
    if kind == DELAY:
        if not 0 < settings["beats"] <= 8 or not 0 <= settings["feedback"] < 1:  # noqa: PLR2004
            raise MixError(f"{where}: beats goes above 0 up to 8, and feedback from 0 to under 1")
        _frequency(settings["lowpass"], f"{where}, lowpass")
        return
    if kind == PHASER and not 0 < settings["beats"] <= MAX_SWEEP_BEATS:
        raise MixError(f"{where}: a sweep's beats goes above 0 up to {MAX_SWEEP_BEATS:g}")
    if kind in (PHASER, DRIVE, CHORUS):
        for name in EFFECT_MOVES[kind]:  # each is a frequency, or has a range of its own
            _reader(name, _amount)(settings[name], f"{where}, {name}")
        return
    if not 0 < settings["decay_s"] <= 30 or not 0 <= settings["predelay_ms"] <= MAX_PREDELAY_MS:  # noqa: PLR2004
        raise MixError(f"{where}: decay_s goes above 0 up to 30, predelay_ms from 0 to 500")
    _frequency(settings["damping"], f"{where}, damping")


def check(
    strips: Mapping[str, Strip], found: Sequence[Send], master: Strip | None, score_id: str
) -> None:
    """Every send a strip feeds exists, a return feeds only sends after it (so
    sends never feed back), the master sends nowhere, and every lane moves a
    control its strip has (REQ-MIX-01 to REQ-MIX-03)."""
    names = [send.name for send in found]
    if len(set(names)) != len(names):
        raise MixError(f"{score_id}: two sends share a name")
    if clash := set(names) & set(MOVABLE):
        raise MixError(f"{score_id}: a send can't be called {sorted(clash)[0]}")
    for owner, own in strips.items():
        _routed(own, names, f"{score_id}: {owner}")
    for n, send in enumerate(found):
        _onward(send, names[n + 1 :], f"{score_id}: send {send.name}")
        _routed(send.strip, names, f"{score_id}: send {send.name}")
    if master is not None:
        if master.sends or master.pan or master.lane("pan") is not None:
            raise MixError(f"{score_id}: the master has no sends and no pan")
        _routed(master, names, f"{score_id}: the master")


def _onward(send: Send, later: Sequence[str], where: str) -> None:
    """What a send feeds: sends listed after it, with names its own settings don't have."""
    for fed, _ in send.strip.sends:
        if fed not in later:
            raise MixError(f"{where} feeds {fed}, but a send only feeds sends listed after it")
        if fed in EFFECT_MOVES[send.kind]:
            raise MixError(
                f"{where} feeds a send called {fed}, which is one of its own settings too: "
                "call that send something else"
            )


def _routed(own: Strip, names: Sequence[str], where: str) -> None:
    if unknown := [k for k, _ in own.sends if k not in names]:
        raise MixError(f"{where} sends to {unknown[0]!r}, which isn't one of the score's sends")
    sent = {k for k, _ in own.sends}
    for lane in own.lanes:
        if lane.target not in MOVABLE and lane.target not in sent:
            raise MixError(
                f"{where} automates {lane.target!r}; it can move "
                f"{', '.join((*MOVABLE, *sorted(sent)))}"
            )


# --- excerpts (REQ-TRK-03) -----------------------------------------------------------


def cut(own: Strip | None, first: int, last: int) -> Strip | None:
    """A strip as an excerpt of bars ``first`` to ``last`` plays it: each lane
    starts at the track's value at ``first``, keeps its points inside the
    excerpt, ends at the track's value just after ``last``, and counts its
    bars from the excerpt's first bar."""
    if own is None or not own.lanes:
        return own
    return replace(own, lanes=cut_lanes(own.lanes, first, last))


def cut_lanes(lanes: Sequence[Lane], first: int, last: int) -> tuple[Lane, ...]:
    """Lanes as an excerpt of bars ``first`` to ``last`` plays them."""
    return tuple(_cut(lane, first, last) for lane in lanes)


def _cut(lane: Lane, first: int, last: int) -> Lane:
    lead = first - 1
    end = last + 1
    inside = [(bar - lead, value) for bar, value in lane.points if first < bar < end]
    # A jump on the bar after the last isn't the excerpt's: it ends where the jump leaves from.
    leaves = next((value for bar, value in lane.points if bar == end), lane.at(end))
    points = [(1.0, lane.at(first)), *inside, (float(end - lead), leaves)]
    return Lane(lane.target, tuple(points))
