"""A score's mix as a Renoise mixer (spec/components/renoise.md, REQ-REN-10,
REQ-REN-11, REQ-REN-13).

Each voice's track gets, after Renoise's own mixer device: a Gainer named
Choke when it plays a plug-in that another voice chokes, a Gainer named Duck
when the sidechain ducks it, a Digital Filter for each strip filter it uses, a
Gainer for its level and pan, and a #Send for each of its sends. A voice whose
strip filters nothing keeps REQ-REN-06's bypassed filter, before its strip's
devices. Each send is a send track after the master: its effect (a Multitap's
first tap for a delay, mpReverb 2 for a reverb), then its return strip. The
master's strip sits on the master track, then Renoise's Maximizer when the
score masters the take, with its Bus Compressor between the two when the score
asks for one (REQ-MST-01).

Values are written as Renoise shows them (Hz, dB, ms, %), and the bridge tool
finds the parameter value that shows each one. The names are those Renoise
3.5.4 gives its devices (scripts/renoise-check lists them). A #Send's mode
isn't a parameter, so it is set in the device's preset data. Automation
becomes points in each pattern: one at each lane point, one every beat along
a move, and one at each pattern's start and end, so a move sounds the same
whatever scale Renoise gives the parameter. The duck is a curve of points at
every trigger hit. Where dips overlap the deeper one wins, as when a volume
shaper restarts at each hit: SuperCollider adds them up to the depth, which
after a pushed kick holds the depth and then comes back too steeply for
Renoise's ticks. Renoise reads automation once a tick, and by default its
Gainer then glides to each new value: a 2 ms dip took about 25 ms to fall,
and never reached its depth. So the Duck's smoothing is off, set in its
preset data, and it steps to each value at the tick that reads it. The curve
is drawn one tick early, so its first step down lands on the hit's own tick,
and the song has enough lines a beat (plan.lpb) that the release steps at
most DUCK_TICK_STEP_DB a tick. The Choke is a Gainer like the Duck: silent
from the first hit that chokes its voice after each note until the voice's
next note, drawn one tick early too, since a note-off only sends a plug-in's
note into its release.

Every device has a role, which the renders switch on and off: a stem is
rendered with the strips, sends, effects and master devices off and the duck
on, and a sidechain target once more with its duck off too (REQ-REN-03). A
Choke is on in every render. The null test's two renders leave only the
Maximizer off (REQ-AUD-05), so they also show what it took off (REQ-MST-01).
"""

from __future__ import annotations

import bisect
import itertools
import math
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from mph.bench import mix
from mph.bench.mix import Lane, Send, Strip
from mph.bench.score import Compressor, Event, Mastering, Score, Sidechain
from mph.renoise.luadata import Data

FILTER = "Audio/Effects/Native/Digital Filter"
GAINER = "Audio/Effects/Native/Gainer"
SEND = "Audio/Effects/Native/#Send"
MULTITAP = "Audio/Effects/Native/Multitap"
REVERB = "Audio/Effects/Native/mpReverb 2"
COMPRESSOR = "Audio/Effects/Native/Bus Compressor"
MAXIMIZER = "Audio/Effects/Native/Maximizer"

# What each device does, which the renders switch on and off (REQ-REN-03).
DUCK, STRIP, SENDS, EFFECT, MASTER, SPARE = "duck", "strip", "send", "effect", "master", "spare"
CHOKE = "choke"  # part of how a plug-in voice plays, so on in every render (REQ-REN-13)
LIMIT = "limit"  # the Maximizer (REQ-MST-01)
MODES = {  # the roles left on in each kind of render
    "mix": (CHOKE, DUCK, STRIP, SENDS, EFFECT, MASTER, LIMIT),
    "null": (CHOKE, DUCK, STRIP, SENDS, EFFECT, MASTER),  # the mix before the Maximizer
    "stem": (CHOKE, DUCK),
    "dry": (CHOKE,),
}

# Parameter names as Renoise shows them; the first one a device has is used.
# Renoise 3.5.4's, as scripts/renoise-check listed them on Dean's Mac (2026-11-20).
TYPE = ("Type", "Filter Type")
MODEL = ("Model",)  # the filter's model: in its preset data, not a parameter
CUTOFF = ("Cutoff", "Frequency", "Freq.", "Freq")
RESONANCE = ("Resonance", "Reso")  # a share of the knob, shown in %, not a Q; Biquad only
GAIN = ("Gain",)
PANNING = ("Panning", "Pan")
AMOUNT = ("Amount",)
RECEIVER = ("Receiver",)  # shows the send track's number, from 0
MUTE_SOURCE = ("MuteSource",)  # a #Send's mode: in its preset data, not a parameter
SMOOTHING = ("SmoothParameterChanges",)  # a Gainer's gliding: in its preset data (REQ-REN-11)
WET_ONLY = ("Mute Dry", "Mute Src.", "Mute Source", "Mute Src", "Dry Mute")  # On: fully wet
DURATION = ("Duration",)
PREDELAY = ("Predelay", "Pre-Delay", "Pre Delay", "PreDelay")
DRY = ("Dry Mix", "Dry")
WET = ("Wet Mix", "Wet")
DAMPING = ("High Cut", "Damping", "Damp", "HF Damp")  # mpReverb 2 has none in 3.5.4
THRESHOLD = ("Threshold",)  # the Bus Compressor's five (read on Dean's Mac, 2026-12-23)
RATIO = ("Ratio",)
ATTACK = ("Attack",)
RELEASE = ("Release",)
MAKEUP = ("Makeup",)
BOOST = ("Boost",)  # the Maximizer's: 0 to 18 dB (renoise-check, 2026-12-12)
CEILING = ("Ceiling",)  # -6 to +3 dB; it limits sample peaks, not true peaks

STEP = 1 / 256  # Renoise places automation points to 1/256 of a line
SILENT_DB = mix.SILENT_DB  # silence; the tool sets the parameter's lowest value
RELEASE_POINTS = 32  # points along the duck's release (REQ-REN-11)
TAPS = 4  # a Multitap's taps; only the first plays
JUMP = 1e-9  # a curve that changes more than this at a line jumps there
DUCK_TICK_STEP_DB = 0.35  # the most a duck's release may move in one tick (REQ-REN-11)

Param = dict[str, Data]
Device = dict[str, Data]
Moves = dict[str, tuple[int, tuple[str, ...], str]]  # control -> (device, parameter, unit)


@dataclass(frozen=True, slots=True)
class Timeline:
    """Where the song's patterns start and how long they are, in lines."""

    lengths: tuple[int, ...]
    line_s: float
    lpb: int
    bar_lines: int

    @property
    def starts(self) -> tuple[int, ...]:
        return tuple(itertools.accumulate((0, *self.lengths[:-1])))

    def line(self, bar: float) -> float:
        """The line where a place in the track (bars from 1) falls."""
        return (bar - 1) * self.bar_lines


@dataclass(frozen=True, slots=True)
class Curve:
    """A control's value over the song, as Renoise shows it (Hz or dB), at a
    line counted from the song's start."""

    value: Callable[[float], float]  # at a line, after any jump there
    before: Callable[[float], float]  # just before a line
    times: tuple[float, ...]  # lines where it bends or jumps, in order


def param(names: Sequence[str], value: Data, unit: str, *, optional: bool = False) -> Param:
    """One parameter setting. ``unit`` says how the tool finds the value: by
    what Renoise shows (Hz, dB, ms, %, a ratio's ":1" or a plain number, read
    only in that unit), a choice's text, a fraction of the range, a raw value, a
    send track's name, or ``preset``: a setting in the device's preset data, by
    its XML tag."""
    found: Param = {"names": list(names), "value": value, "unit": unit}
    if optional:
        found["optional"] = True
    return found


def _decibels(value: float) -> float:
    return round(max(value, SILENT_DB), 4)


def _filter(name: str, kind: str, hz: float, role: str, resonance: float = 0.0) -> Device:
    """A Digital Filter, its model chosen as a Renoise user would. A plain
    one is Butterworth 4n, 24 dB an octave like the SuperCollider strip's
    filters. Butterworth has no resonance (Renoise blanks that knob), so a
    resonant one keeps Biquad, Renoise's own model, with its resonance knob
    turned the strip's share of the way (0 to 1): Renoise shows resonance in
    %, not as a Q. The model is set in the preset data; if Renoise won't take
    it, the filter keeps its own."""
    if resonance <= 0:
        return {
            "path": FILTER,
            "name": name,
            "role": role,
            "params": [
                param(TYPE, kind, "choice"),
                param(MODEL, "Butterworth 4n", "preset", optional=True),
                param(CUTOFF, round(hz, 3), "Hz"),
            ],
        }
    params = [
        param(TYPE, kind, "choice"),
        param(MODEL, "Biquad", "preset", optional=True),
        param(CUTOFF, round(hz, 3), "Hz"),
        param(RESONANCE, round(resonance * 100, 3), "%"),
    ]
    return {"path": FILTER, "name": name, "role": role, "params": params}


def _gainer(name: str, db: float, pan: float, role: str) -> Device:
    params = [param(GAIN, _decibels(db), "dB")]
    if pan:
        params.append(param(PANNING, round((pan + 1) / 2, 4), "fraction"))
    return {"path": GAINER, "name": name, "role": role, "params": params}


def _stepping(name: str, role: str, db: float) -> Device:
    """A Gainer with Renoise's smoothing off, so it steps to each new gain at
    the tick that reads it: the Duck (REQ-REN-11) or the Choke (REQ-REN-13)."""
    return {
        "path": GAINER,
        "name": name,
        "role": role,
        "params": [param(SMOOTHING, "false", "preset"), param(GAIN, _decibels(db), "dB")],
    }


def _send(to: str, index: int, db: float) -> Device:
    return {
        "path": SEND,
        "name": f"Send to {to}",
        "role": SENDS,
        "params": [
            param(AMOUNT, _decibels(db), "dB"),
            param(RECEIVER, {"name": to, "index": index}, "send"),
            param(MUTE_SOURCE, "false", "preset"),  # the voice carries on
        ],
    }


def strip_devices(own: Strip, sends: Sequence[str], role: str) -> tuple[list[Device], Moves]:
    """A strip's devices, and for each control a lane can move: its device's
    place in the list (from 1), the parameter and its unit."""
    devices: list[Device] = []
    moves: Moves = {}
    if own.uses("highpass"):
        devices.append(_filter("Highpass", "HighPass", own.start("highpass"), role))
        moves["highpass"] = (len(devices), CUTOFF, "Hz")
    if own.uses("lowpass"):
        devices.append(_filter("Lowpass", "LowPass", own.start("lowpass"), role, own.resonance))
        moves["lowpass"] = (len(devices), CUTOFF, "Hz")
    if own.level or own.pan or own.lane("level"):
        devices.append(_gainer("Level", own.start("level"), own.pan, role))
        moves["level"] = (len(devices), GAIN, "dB")
    for name, _ in own.sends:
        devices.append(_send(name, sends.index(name), own.start(name)))
        moves[name] = (len(devices), AMOUNT, "dB")
    return devices, moves


def _slots(curve: Curve, start: int, length: int) -> dict[int, float]:
    """A curve's points in the pattern at ``start``, by 1/256 of a line from
    there: the pattern's start and end, each bend, and both sides of each
    jump, each with the value the curve has at its own time."""
    last = start + length - STEP
    slots: dict[int, float] = {0: curve.value(start)}
    lo = bisect.bisect_right(curve.times, start)
    hi = bisect.bisect_left(curve.times, last)
    for t in curve.times[lo:hi]:
        slot = round((t - start) / STEP)
        if slot > 0 and abs(curve.value(t) - curve.before(t)) > JUMP:
            slots[slot - 1] = curve.before(t)
        slots[slot] = curve.value(t)  # its own value, so a dip's floor isn't missed
    slots[round(length / STEP) - 1] = curve.value(last)
    return slots


def _written(value: float) -> float:
    return round(max(value, SILENT_DB), 4)


def pattern_points(curve: Curve, timeline: Timeline) -> list[dict[str, Data]]:
    """The curve as automation points in each pattern, at its own lines from 1,
    each placed on the nearest 1/256 of a line (``_slots``); silence is
    written as SILENT_DB."""
    out: list[dict[str, Data]] = []
    for position, (start, length) in enumerate(
        zip(timeline.starts, timeline.lengths, strict=True), start=1
    ):
        slots = _slots(curve, start, length)
        points: list[Data] = [[1 + slot * STEP, _written(v)] for slot, v in sorted(slots.items())]
        out.append({"pattern": position, "points": points})
    return out


def first_point(curve: Curve, timeline: Timeline) -> float:
    """The value a curve's automation starts the song on: its first pattern's
    first point, which may be a dip's floor placed on the first line."""
    return _written(_slots(curve, timeline.starts[0], timeline.lengths[0])[0])


def lane_curve(lane: Lane, timeline: Timeline) -> Curve:
    """A lane over the song: its own points, and a point every beat along a move.
    It is worked out in lines, so a jump (two points at one place) is found
    exactly: just before it, the value it jumps from; at it, the value it jumps to."""
    lines = [timeline.line(bar) for bar, _ in lane.points]
    values = [v if lane.in_octaves else max(v, SILENT_DB) for _, v in lane.points]

    def at(t: float, after: int) -> float:  # ``after``: the points at or before t
        if after == 0:
            return values[0]
        if after == len(values):
            return values[-1]
        share = (t - lines[after - 1]) / (lines[after] - lines[after - 1])
        return mix.between(values[after - 1], values[after], share, octaves=lane.in_octaves)

    times = set(lines)
    for (first, v0), (end, v1) in itertools.pairwise(zip(lines, values, strict=True)):
        if v0 == v1 or first == end:
            continue
        beat = math.floor(first / timeline.lpb) + 1
        while beat * timeline.lpb < end:
            times.add(float(beat * timeline.lpb))
            beat += 1
    return Curve(
        value=lambda t: at(t, bisect.bisect_right(lines, t)),
        before=lambda t: at(t, bisect.bisect_left(lines, t)),
        times=tuple(sorted(times)),
    )


def duck_curve(
    hits: Sequence[float], chain: Sidechain, timeline: Timeline, early_s: float = 0.0
) -> Curve:
    """The Duck's gain in dB (REQ-REN-11): down to the depth over the attack at
    every hit, held, then back along a half cosine over the release, all drawn
    ``early_s`` early. Where dips overlap, the deeper one wins, so each release
    keeps its own shape."""
    depth = 1 - 10 ** (-chain.depth_db / 20)
    attack, hold, release = (ms / 1000 for ms in (chain.attack_ms, chain.hold_ms, chain.release_ms))
    span = attack + hold + release
    starts = sorted(hits)

    def dip(dt: float) -> float:
        if dt < 0 or dt >= span:
            return 0.0
        if dt < attack:
            return depth * dt / attack
        if dt < attack + hold:
            return depth
        return _released(depth, release, dt - attack - hold)

    def gain_db(t: float) -> float:
        now = t * timeline.line_s + early_s
        lo, hi = bisect.bisect_left(starts, now - span), bisect.bisect_right(starts, now)
        taken = max((dip(now - h) for h in starts[lo:hi]), default=0.0)
        return 20 * math.log10(max(1 - taken, 1e-9))

    marks = [0.0, attack, attack + hold]
    marks += [attack + hold + release * k / RELEASE_POINTS for k in range(1, RELEASE_POINTS + 1)]
    times = sorted({(h + m - early_s) / timeline.line_s for h in starts for m in marks})
    return Curve(value=gain_db, before=gain_db, times=tuple(t for t in times if t >= 0))


def choke_curve(
    own: Sequence[float], cuts: Sequence[float], timeline: Timeline, early_s: float = 0.0
) -> Curve:
    """The Choke's gain in dB (REQ-REN-13): 0 dB, but silent from the first of
    ``cuts`` (the hits that choke the voice) after each of the voice's notes
    (``own``) until its next note, all drawn ``early_s`` early."""
    starts = sorted(set(own))
    choking = sorted(cuts)
    spans: list[tuple[float, float]] = []  # silent from, until (lines)
    for start, after in zip(starts, [*starts[1:], math.inf], strict=True):
        first = bisect.bisect_right(choking, start)
        if first < len(choking) and choking[first] < after:
            cut = max((choking[first] - early_s) / timeline.line_s, 0.0)
            spans.append((cut, (after - early_s) / timeline.line_s))
    froms = [a for a, _ in spans]

    def gain_db(t: float, closing: bool) -> float:
        """At ``t``, or (``closing``) just before it."""
        n = (bisect.bisect_left if closing else bisect.bisect_right)(froms, t) - 1
        if n < 0:
            return 0.0
        until = spans[n][1]
        return SILENT_DB if (t <= until if closing else t < until) else 0.0

    times = sorted({t for span in spans for t in span if t < math.inf})
    return Curve(
        value=lambda t: gain_db(t, False),
        before=lambda t: gain_db(t, True),
        times=tuple(times),
    )


def _released(depth: float, release_s: float, t: float) -> float:
    """How much of the gain (from 0 to 1) a dip still takes ``t`` into its
    release: from ``depth`` back to none along a half cosine (REQ-BEN-12)."""
    if release_s <= 0:
        return 0.0
    return depth * (1 + math.cos(math.pi * min(max(t, 0.0), release_s) / release_s)) / 2


def release_step_db(chain: Sidechain, tick_s: float) -> float:
    """The most a duck's release moves, in dB, from one tick to the next, where
    the Duck steps once a tick (REQ-REN-11)."""
    depth = 1 - 10 ** (-chain.depth_db / 20)
    release = chain.release_ms / 1000
    if depth <= 0 or release <= 0:
        return 0.0

    def level(t: float) -> float:
        return 20 * math.log10(1 - _released(depth, release, t))

    return max(
        level((k + 1) * tick_s) - level(k * tick_s) for k in range(math.ceil(release / tick_s))
    )


def automation(
    device: int, names: Sequence[str], unit: str, curve: Curve, timeline: Timeline
) -> dict[str, Data]:
    """A parameter's points in every pattern. ``device`` is its place among the
    track's planned devices, from 1."""
    return {
        "device": device,
        "names": list(names),
        "unit": unit,
        "patterns": pattern_points(curve, timeline),
    }


def _strip(
    own: Strip | None, sends: Sequence[str], timeline: Timeline, role: str, after: int
) -> tuple[list[Device], list[dict[str, Data]]]:
    """A strip's devices and its lanes' automation, placed after ``after``
    devices already on the track."""
    if own is None:
        return [], []
    devices, moves = strip_devices(own, sends, role)
    lanes = []
    for lane in own.lanes:
        device, names, unit = moves[lane.target]
        lanes.append(automation(after + device, names, unit, lane_curve(lane, timeline), timeline))
    return devices, lanes


def voice_track(
    score: Score,
    name: str,
    timeline: Timeline,
    duck: Curve | None,
    choke: Curve | None = None,
) -> dict[str, Data]:
    """A voice's devices and automation: its choke, its duck, its strip, or
    REQ-REN-06's bypassed filter. The Choke and the Duck start where their
    automation does, so a hit on the song's first line doesn't step there."""
    devices: list[Device] = []
    lanes: list[dict[str, Data]] = []
    for curve, device, role in ((choke, "Choke", CHOKE), (duck, "Duck", DUCK)):
        if curve is not None:
            devices.append(_stepping(device, role, first_point(curve, timeline)))
            lanes.append(automation(len(devices), GAIN, "dB", curve, timeline))
    own = score.voice(name).strip
    if own is None or not (own.uses("highpass") or own.uses("lowpass")):
        devices.append({"path": FILTER, "name": "Filter", "role": SPARE, "params": []})
    sends = [s.name for s in score.sends]
    strip, more = _strip(own, sends, timeline, STRIP, len(devices))
    return {"devices": [*devices, *strip], "automation": [*lanes, *more]}


def _effect(send: Send, timeline: Timeline) -> Device:
    """A send's effect, fully wet: a Multitap's first tap for a delay, line-synced,
    with its low-pass on the input and in the feedback path (so the first echo
    is filtered once and each one after it once more, as in SuperCollider);
    mpReverb 2 for a reverb.

    With line sync on, a tap's time in lines is its "Sync Time". Its "Sync
    DelayTime" is a pattern command's target that always reads -1."""
    if send.kind == mix.DELAY:
        lines = max(1, round(send.setting("beats") * timeline.lpb))
        feedback = round(send.setting("feedback") * 100, 3)
        params = [
            param(WET_ONLY, "On", "choice"),
            param(("T1 Line Sync",), "On", "choice"),
            param(("T1 L Sync Time",), lines, "number"),
            param(("T1 R Sync Time",), lines, "number"),
            param(("T1 L Feedback",), feedback, "%"),
            param(("T1 R Feedback",), feedback, "%"),
            param(("T1 Ping Pong",), "On" if send.setting("pingpong") else "Off", "choice"),
            param(("T1 Amount",), 0.0, "dB"),
            param(("T1 Flt Mode",), "In + Feed", "choice"),
            param(("T1 Flt Type",), "Lowpass", "choice"),
            param(("T1 Flt Freq.",), round(send.setting("lowpass"), 3), "Hz"),
        ]
        params += [
            param((f"T{k} Amount",), SILENT_DB, "dB", optional=True) for k in range(2, TAPS + 1)
        ]
        return {"path": MULTITAP, "name": send.name, "role": EFFECT, "params": params}
    params = [
        param(DURATION, round(send.setting("decay_s") * 1000, 3), "ms"),
        param(PREDELAY, round(send.setting("predelay_ms"), 3), "ms"),
        param(DRY, 0.0, "%"),
        param(WET, 100.0, "%"),
        param(DAMPING, round(send.setting("damping"), 3), "Hz", optional=True),
    ]
    return {"path": REVERB, "name": send.name, "role": EFFECT, "params": params}


def send_track(score: Score, send: Send, timeline: Timeline) -> dict[str, Data]:
    """A send track: its effect, then its return strip."""
    sends = [s.name for s in score.sends]
    strip, lanes = _strip(send.strip, sends, timeline, STRIP, 1)
    return {"name": send.name, "devices": [_effect(send, timeline), *strip], "automation": lanes}


def bus_compressor(own: Compressor) -> Device:
    """Renoise's Bus Compressor, which turns both channels down alike. Its knee
    keeps Renoise's default. It is part of the mix that reaches the Maximizer."""
    params = [
        param(THRESHOLD, own.threshold, "dB"),
        param(RATIO, own.ratio, "ratio"),
        param(ATTACK, own.attack_ms, "ms"),
        param(RELEASE, own.release_ms, "ms"),
        param(MAKEUP, own.makeup, "dB"),
    ]
    return {"path": COMPRESSOR, "name": "Bus Compressor", "role": MASTER, "params": params}


def maximizer(mastering: Mastering) -> Device:
    """Renoise's Maximizer: the boost into it and the ceiling it holds peaks
    under. Its threshold and releases keep Renoise's defaults."""
    params = [param(BOOST, mastering.boost, "dB"), param(CEILING, mastering.ceiling, "dB")]
    return {"path": MAXIMIZER, "name": "Maximizer", "role": LIMIT, "params": params}


def master_track(score: Score, timeline: Timeline) -> dict[str, Data]:
    """The master's strip, then the Bus Compressor and the Maximizer (REQ-MST-01)."""
    strip, lanes = _strip(score.master, [], timeline, MASTER, 0)
    own = score.mastering
    if own is not None:
        strip += [bus_compressor(own.compressor)] if own.compressor is not None else []
        strip.append(maximizer(own))
    return {"devices": strip, "automation": lanes}


def plan(
    score: Score,
    events: Sequence[Event],
    lengths: Sequence[int],
    *,
    line_s: float,
    lpb: int,
    bar_lines: int,
    tpl: int,
    plugged: Collection[str] = (),
) -> dict[str, Data] | None:
    """The song's mixer, or None for a score with no mix, no sidechain and no
    choked voice among the ``plugged`` ones, which play plug-ins (REQ-REN-13).
    ``lengths`` are the song's patterns, in lines, of ``tpl`` ticks each."""
    chain = score.sidechain if score.sidechain is not None and score.sidechain.active else None
    choked = {target for v in score.voices for target in v.chokes if target in plugged}
    if not score.mixed and chain is None and not choked:
        return None
    timeline = Timeline(tuple(lengths), line_s, lpb, bar_lines)
    tick_s = line_s / tpl
    duck, targets = None, set()
    if chain is not None:
        hits = [e.time_s for e in events if e.voice == chain.trigger]
        duck, targets = duck_curve(hits, chain, timeline, tick_s), set(chain.targets)
    chokes = {
        name: choke_curve(
            [e.time_s for e in events if e.voice == name],
            [e.time_s for e in events if name in score.voice(e.voice).chokes],
            timeline,
            tick_s,
        )
        for name in choked
    }
    return {
        "tracks": [
            voice_track(
                score, v.name, timeline, duck if v.name in targets else None, chokes.get(v.name)
            )
            for v in score.voices
        ],
        "sends": [send_track(score, s, timeline) for s in score.sends],
        "master": master_track(score, timeline),
    }
