"""Song plans: a score as Renoise tracks, instruments and pattern notes (REQ-REN-01, REQ-REN-06).

At 4 lines per beat a pattern line is one sixteenth. A song with a triplet
voice runs at 12 lines per beat instead, so sixteenths fall every 3 lines and
triplets every 4 (REQ-BEN-13). A song with a melodic voice runs at 8, so a
plain note's gate, half a sixteenth, ends on a line of its own, where its
note-off goes (REQ-REN-09). A song with a duck doubles its lines per beat
until the duck's release, which Renoise reads once a tick, moves at most
mixplan.DUCK_TICK_STEP_DB in a tick, as long as a pattern still fits in
Renoise's 512 lines (REQ-REN-11). A note's time becomes its line plus a delay in
1/256 of a line, so swing and an uneven feel live in the delay column where
Dean can see and change them. Velocity goes in the volume column (0x80 is
full). Chokes, and one-shots with a length limit, become note-offs. A song
whose notes chance moved or doubled (REQ-BEN-20) doubles its lines per beat,
up to 16 (24 with triplets), until every note of a track has a line of its
own and no note-off has to give way to a note 8 ms or more after it on its
line (REQ-REN-06).

A track's sections each start a pattern of their own, named in the pattern
sequence (spec/components/tracks.md, REQ-TRK-04). A clip voice's instrument
holds one sample per clip, each on its own key from C-4 up, so a cue is one
note; a clip stopped before its last bar gets a note-off (REQ-TRK-02).

A melodic voice plays a sampled synth (REQ-REN-09): one sample per pitch,
each on its own key with the keys between them sharing the nearest, and a
second instrument for its accented notes. A voice that sings (REQ-BEN-19) has
an instrument for each syllable, plain and accented. A note-off ends each note's gate,
and a note tied into the next makes that one glide (0Gxx) instead of
starting again. Every song sets the track headroom to 0 dB (REQ-REN-12) and
16 ticks a line, Renoise's most, so automation is read as often as Renoise
can (REQ-REN-11); the glide speeds count in them.

A voice can play a plug-in instead (REQ-REN-13): its track's instrument
loads the plug-in by name, then its patch (the plug-in's own saved state, as
Renoise keeps it) and any parameters by the value they show. Its notes go in
at their MIDI numbers, which Renoise sends the plug-in as they are (middle C
is C-5, an octave above the key a sample plays its own pitch on), a hit at
middle C, with a note-off where each note's gate ends; a
chord's notes play side by side in note columns of their own, and a tied
note overlaps the next, in the other columns, so the plug-in plays legato.
A choked plug-in voice also gets a Choke in the mixer (mixplan). A song with
a plug-in starts with a lead-in, an empty pattern of whole bars, at least
LEAD_IN_S long, because Surge XT loses the notes that start just after a
render starts; whoever reads a render cuts the lead-in off (``lead_in_s``).

A break chopped the jungle way (REQ-BEN-27, REQ-REN-16) plays its slices on
its own sliced instrument and on a copy of it for each pitch and direction
the chop plays: a copy transposed before it is sliced, or the break's first
bar backwards, sliced where its slices end, so its slices run the other way.
A roll's strikes are notes of their own, so they too raise the lines per
beat. A slice ends where the next one is marked, or a note-off ends it there
where the next strike comes later.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from mph.bench.score import Event, Score, Voice, events
from mph.renoise import mixplan
from mph.renoise.luadata import Data

LPB = 4  # lines per beat: a line is a sixteenth
TRIPLET_LPB = 12  # with a triplet voice: a sixteenth is 3 lines, a triplet 4 (REQ-BEN-13)
MELODIC_LPB = 8  # with a melodic voice: a line is half a sixteenth, a plain note's gate
BARS_A_PATTERN = 4
BEATS_A_BAR = 4
PATTERN_MAX_LINES = 512  # Renoise's longest pattern
DELAY_STEPS = 256
FULL_VOLUME = 0x80
FINE_TUNE_STEPS = 128  # per semitone
FINE_TUNE_LIMIT = 127
CLIP_KEYS = 120 - 48  # clips sit on keys from C-4 (48) to B-9 (119)
TOP_NOTE = 119  # B-9
MIDI_OFFSET = 12  # a sample made at MIDI's middle C (60) plays its own pitch on C-4 (48)
HIT_PITCH = 60  # a plug-in voice's hit plays middle C, MIDI's 60: C-5 (REQ-REN-13)
TPL = 16  # ticks per line: Renoise's most (REQ-REN-11); glide speeds count in them
GLIDE_STEPS = 16  # 0Gxx glides in sixteenths of a semitone a tick
FASTEST_GLIDE = 0xFF
HEADROOM_DB = 0.0  # REQ-REN-12
MAX_COLUMNS = 12  # note columns in a Renoise track
PLAIN_VELOCITY = 0.75  # a plug-in voice's plain notes beside its accents (REQ-REN-13)
LEAD_IN_S = 2.0  # a song with a plug-in starts with at least this long, in whole bars (REQ-REN-13)
LEAD_IN_NAME = "lead-in"
CHANCE_LPB = 16  # the most chance asks for: a 64th note, a voice's closest strikes, a line
CHANCE_TRIPLET_LPB = 24  # with triplets (REQ-REN-06)
OFF_SLACK_S = 0.008  # an off this close before a note on its line gives way: the note cuts in time
MARK_SLACK_S = 0.001  # a piece that ends this near the next mark ends there


@dataclass(frozen=True, slots=True)
class Zone:
    """One sample of a sampled synth (REQ-REN-09): its file and the Renoise
    note it was sampled at."""

    file: str
    note: int


@dataclass(frozen=True, slots=True)
class Family:
    """One instrument of a sampled synth (REQ-REN-09): its plain or accented
    notes, sung on one syllable or on none (REQ-BEN-19)."""

    zones: tuple[Zone, ...]
    accent: bool = False
    syllable: str = ""

    def name(self, voice: str) -> str:
        """The instrument's name: the voice's, then its syllable, then "accent"."""
        return " ".join(p for p in (voice, self.syllable, "accent" if self.accent else "") if p)


@dataclass(frozen=True, slots=True)
class Synth:
    """A melodic voice's sampled synth (REQ-REN-09): its first family is its
    track's instrument, and each of the others an instrument of its own."""

    families: tuple[Family, ...]
    release_s: float = 0.0  # the synth's release after a note-off
    glide_s: float = 0.0  # how long a slide takes; 0 is at once
    # Renoise clips a float sample above full scale when it loads it, so samples
    # that peak above 1.0 are lowered by this to peak at 1.0, and it goes back on
    # their volume.
    boost: float = 1.0

    def family(self, event: Event) -> int:
        """The instrument a note plays: the one for its syllable and accent, or
        for its syllable plain when the synth has no accented samples."""
        found = {(f.syllable, f.accent): n for n, f in enumerate(self.families)}
        return found.get((event.syllable, event.accent), found.get((event.syllable, False), 0))


@dataclass(frozen=True, slots=True)
class Setting:
    """One parameter of a plug-in, set to the value it shows (REQ-REN-13), in
    the units a mixer device's settings use (REQ-REN-10): "Hz", "ms", "dB",
    "%", "ratio", "number", "choice" (its text), "fraction" of its range or "raw"."""

    name: str
    value: float | str
    unit: str = "choice"
    shows: str = ""  # what it must show once set, as a lab recipe's knob did (REQ-REN-15)


@dataclass(frozen=True, slots=True)
class Plugin:
    """A voice's plug-in instrument (REQ-REN-13, REQ-REN-15)."""

    name: str  # as Renoise lists it, e.g. "Surge XT"
    kind: str = ""  # "AU" or "VST3" when it matters which; "" takes the first found
    chunk: str = ""  # its patch, as Renoise keeps the plug-in's state (base64); "" keeps its own
    settings: tuple[Setting, ...] = ()  # set after the patch, in order
    describe: bool = False  # report what every parameter shows across its range (first)
    types: int = 0  # how many of the first settings pick a type: a block is played after them
    transpose: int = 0  # semitones every note it gets is moved by (REQ-REN-15)


@dataclass(frozen=True, slots=True)
class Copy:
    """A copy of a chopped break's sliced instrument, at another pitch or
    backwards (REQ-REN-16)."""

    name: str  # e.g. "break +3", "break reversed"
    sample: str  # the break, or its first bar backwards
    semitones: float  # its pitch change, the tempo's fit included
    slices: tuple[int, ...]  # slice start frames in its sample
    numbers: tuple[int, ...]  # which of those each of the chop's slices is, from 1
    shift: int = 0  # the semitones the chop asks for
    backwards: bool = False


@dataclass(frozen=True, slots=True)
class Track:
    """One voice's track and instrument."""

    name: str
    sample: str  # the sound file Renoise loads (read in place, never written)
    gain: float  # linear, on the sample's volume (REQ-BEN-09), or the plug-in's
    semitones: float = 0.0  # pitch change, e.g. to fit a break to the tempo
    slices: tuple[int, ...] = ()  # slice start frames in the sample, rising
    # Which of those each of a chop's slices is, from 1, where they aren't one and the same.
    numbers: tuple[int, ...] = ()
    # A clip voice's (file, name), one sample each; None for any other voice.
    clips: tuple[tuple[str, str], ...] | None = None
    synth: Synth | None = None  # a melodic voice's sampled synth
    plugin: Plugin | None = None  # a voice that plays a plug-in (REQ-REN-13)
    copies: tuple[Copy, ...] = ()  # a chopped break's other instruments (REQ-REN-16)
    lengths: tuple[float, ...] = ()  # a chopped break's slices, in seconds at the tempo


def lpb(score: Score) -> int:
    """Lines per beat for a score's song (REQ-BEN-13, REQ-REN-09): raised so
    every note chance moved keeps a line of its own (REQ-REN-06), then doubled
    while its duck's release would move more than mixplan.DUCK_TICK_STEP_DB in
    a tick and a pattern still fits (REQ-REN-11)."""
    lines = TRIPLET_LPB if score.triplets else MELODIC_LPB if score.melodic else LPB
    lines = _apart(score, lines)
    chain = score.sidechain
    if chain is None or not chain.active:
        return lines
    while (
        mixplan.release_step_db(chain, score.beat_s / lines / TPL) > mixplan.DUCK_TICK_STEP_DB
        and 2 * lines * BEATS_A_BAR * BARS_A_PATTERN <= PATTERN_MAX_LINES
    ):
        lines *= 2
    return lines


@functools.lru_cache(maxsize=16)
def _apart(score: Score, lines: int) -> int:
    """Lines per beat for a score whose notes chance moved or doubled
    (REQ-BEN-20): doubled until no line of a track is crowded, up to
    CHANCE_LPB (CHANCE_TRIPLET_LPB with triplets), where a voice's strikes,
    at least a 64th note apart, can't share a line (REQ-REN-06). A template,
    level or framing song has no bars of its own: it plays the notes it is
    given, as given, and its voices' cues name sections it doesn't have."""
    if not score.bars or not any(v.performed or _rolls(v) for v in score.voices):
        return lines
    found = events(score)
    most = CHANCE_TRIPLET_LPB if score.triplets else CHANCE_LPB
    while lines < most and _crowded(score, found, score.beat_s / lines):
        lines *= 2
    return lines


def _rolls(voice: Voice) -> bool:
    """True when a chopped break rolls a slice (REQ-BEN-27): its strikes come
    closer than a line, as chance's can."""
    return voice.chop is not None and bool(voice.chop.roll)


def _crowded(score: Score, found: Sequence[Event], line_s: float) -> bool:
    """True when two notes of a track would share a line, so the second would
    replace the first, or a note-off would have to give way to a note at least
    OFF_SLACK_S after it on its line, so a choked sound would ring on."""
    for voice in (v for v in score.voices if not v.clips):
        own = sorted((e for e in found if e.voice == voice.name), key=lambda e: e.time_s)
        starts: dict[int, int] = {}
        for event in own:
            line, delay = place(event.time_s, line_s)
            if line in starts:
                return True
            starts[line] = delay
        offs = _gate_offs(own) if voice.melodic else _offs(score, found, voice.name)
        for time_s in offs:
            line, delay = place(time_s, line_s)
            if line in starts and (starts[line] - delay) / DELAY_STEPS * line_s >= OFF_SLACK_S:
                return True
    return False


def seconds_per_line(score: Score) -> float:
    return score.beat_s / lpb(score)


def lead_in_bars(score: Score) -> int:
    """How many empty bars a song with a plug-in starts with (REQ-REN-13): Surge
    XT loses the notes that start in a render's first moments, up to 0.39 s
    on Dean's Mac (2026-12-05), so the music starts at least LEAD_IN_S in."""
    return max(1, math.ceil(round(LEAD_IN_S / score.bar_s, 6)))


def lead_in_s(song: Mapping[str, Any]) -> float:
    """How long a planned song's lead-in lasts, which every render of it
    starts with and its reader cuts off; 0 for a song with none."""
    lead = song.get("lead")
    if not lead:
        return 0.0
    return float(lead["lines"]) * 60.0 / float(song["bpm"]) / float(song["lpb"])


def pattern_lines(score: Score) -> int:
    return BARS_A_PATTERN * BEATS_A_BAR * lpb(score)


def place(time_s: float, line_s: float) -> tuple[int, int]:
    """(line, delay) for a time, the delay in 1/256 of a line."""
    line, rest = divmod(time_s / line_s, 1.0)
    delay = round(rest * DELAY_STEPS)
    if delay == DELAY_STEPS:
        return int(line) + 1, 0
    return int(line), delay


def placed_time(line: int, delay: int, line_s: float) -> float:
    return (line + delay / DELAY_STEPS) * line_s


def volume(velocity: float) -> int:
    return min(max(round(velocity * FULL_VOLUME), 0), FULL_VOLUME)


def renoise_note(pitch: int) -> int:
    """The key a sample made at MIDI note ``pitch`` sits on and plays its own
    pitch from, as Renoise numbers keys (C-4, 48, for middle C), kept on the
    keyboard. A plug-in's notes are their MIDI numbers instead (``plugin_note``)."""
    return min(max(pitch - MIDI_OFFSET, 0), TOP_NOTE)


def plugin_note(pitch: int) -> int:
    """The note that reaches a plug-in as MIDI note ``pitch``: Renoise sends a
    note's value as its MIDI number, so middle C (60) is C-5 (REQ-REN-13).
    Kept on the keyboard."""
    return min(max(pitch, 0), TOP_NOTE)


def glide_speed(interval: int, glide_s: float, line_s: float) -> int:
    """0Gxx's amount: sixteenths of a semitone a tick, enough to cover
    ``interval`` semitones in ``glide_s`` (REQ-REN-09)."""
    if glide_s <= 0:
        return FASTEST_GLIDE
    ticks = max(1.0, glide_s / (line_s / TPL))
    return min(max(math.ceil(abs(interval) * GLIDE_STEPS / ticks), 1), FASTEST_GLIDE)


def key_ranges(notes: Sequence[int]) -> list[tuple[int, int]]:
    """The keys each sampled note plays on: its own, and those up to halfway to
    its neighbours, so every key plays the nearest sample."""
    ordered = sorted(notes)
    ranges = []
    for n, note in enumerate(ordered):
        low = 0 if n == 0 else (ordered[n - 1] + note) // 2 + 1
        high = TOP_NOTE if n + 1 == len(ordered) else (note + ordered[n + 1]) // 2
        ranges.append((low, high))
    return ranges


def _zones(zones: Sequence[Zone]) -> list[dict[str, Data]]:
    ordered = sorted(zones, key=lambda z: z.note)
    return [
        {"file": zone.file, "note": zone.note, "low": low, "high": high}
        for zone, (low, high) in zip(ordered, key_ranges([z.note for z in ordered]), strict=True)
    ]


def tuning(semitones: float) -> tuple[int, int]:
    """(transpose, fine_tune) for a pitch change in semitones."""
    transpose = round(semitones)
    fine = round((semitones - transpose) * FINE_TUNE_STEPS)
    return transpose, min(max(fine, -FINE_TUNE_LIMIT), FINE_TUNE_LIMIT)


def _clip_offs(score: Score, events: Sequence[Event], name: str) -> list[float]:
    """Where clips stop before their own last bar (REQ-TRK-02)."""
    clips = score.voice(name).clips
    return [
        e.time_s + e.length_s
        for e in events
        if e.voice == name and round(e.length_s / score.bar_s) < clips[e.clip - 1].bars
    ]


def _offs(score: Score, events: Sequence[Event], name: str) -> list[float]:
    """Times at which a voice must stop: choked by another voice, its length
    limit, or the end of a clip's play."""
    voice = score.voice(name)
    if voice.clips:
        return _clip_offs(score, events, name)
    own = [e.time_s for e in events if e.voice == name]
    times = [
        e.time_s
        for e in events
        if name in score.voice(e.voice).chokes and any(t < e.time_s for t in own)
    ]
    if voice.seconds:
        for n, start in enumerate(own):
            end = start + voice.seconds
            if n + 1 == len(own) or own[n + 1] > end:
                times.append(end)
    return sorted(times)


def slice_marks(
    pieces: Sequence[tuple[int, int]], rate: int, frames: int
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Where a recording of ``frames`` is marked so that each (start, end) piece of it is a
    slice, and which of its slices each piece is, from 1 (REQ-REN-16). Renoise plays a
    slice up to the next mark, so a piece with a gap after it has its end marked too: a
    note-off there is still fading 8 ms later, over the start of the recording's next hit."""
    starts = {start for start, _ in pieces}
    near = round(MARK_SLACK_S * rate)
    ends = {
        end
        for _, end in pieces
        if frames - end > near and all(abs(end - start) > near for start in starts)
    }
    marks = tuple(sorted(starts | ends))
    return marks, tuple(marks.index(start) + 1 for start, _ in pieces)


def _sliced(event: Event, track: Track | None) -> dict[str, Data]:
    """Which slice a note plays, and on which of a chopped break's copies, from
    1 (REQ-REN-16): a copy backwards has its slices the other way round."""
    for sound, copy in enumerate(track.copies if track else (), start=1):
        if (copy.shift, copy.backwards) == (event.shift, event.backwards):
            return {"slice": copy.numbers[event.slice - 1], "sound": sound}
    numbers = track.numbers if track else ()
    return {"slice": numbers[event.slice - 1] if numbers else event.slice}


def _slice_ends(own: Sequence[Event], track: Track) -> list[float]:
    """Where a chopped slice ends at its own length before the voice's next
    strike, as SuperCollider stops it (REQ-REN-16)."""
    if not track.lengths:
        return []
    found = []
    for n, event in enumerate(own):
        end = event.time_s + track.lengths[event.slice - 1] / 2 ** (event.shift / 12)
        later = own[n + 1].time_s if n + 1 < len(own) else math.inf
        if later > end + 1e-9:
            found.append(end)
    return found


def _gate_offs(own: Sequence[Event]) -> list[float]:
    """Where a melodic voice's gates end: after each note, unless it ties into
    the next or the next starts first (then the new note releases it)."""
    times = []
    for n, event in enumerate(own):
        end = event.time_s + event.length_s
        later = own[n + 1].time_s if n + 1 < len(own) else math.inf
        if not event.tie and later > end + 1e-9:
            times.append(end)
    return times


def melodic_notes(score: Score, events: Sequence[Event], track: Track) -> list[dict[str, Data]]:
    """A melodic voice's notes: each pitch, its velocity and which instrument
    it plays (accented, or for its syllable); a tied note's successor glides;
    note-offs end the gates."""
    synth = track.synth
    assert synth is not None  # noqa: S101 - only melodic tracks come here
    line_s = seconds_per_line(score)
    own = sorted((e for e in events if e.voice == track.name), key=lambda e: e.time_s)
    placed: list[tuple[int, int, dict[str, Data]]] = []
    taken: set[int] = set()
    for n, event in enumerate(own):
        line, delay = place(event.time_s, line_s)
        note: dict[str, Data] = {"line": line, "delay": delay, "note": renoise_note(event.pitch)}
        if n and own[n - 1].tie:
            interval = event.pitch - own[n - 1].pitch
            note["glide"] = glide_speed(interval, synth.glide_s, line_s)
        else:
            note["volume"] = volume(event.velocity)
            if family := synth.family(event):
                note["sound"] = family  # into the track's other instruments, from 1
        placed.append((line, delay, note))
        taken.add(line)
    for time_s in _gate_offs(own):
        line, delay = place(time_s, line_s)
        if line not in taken:
            placed.append((line, delay, {"line": line, "delay": delay, "volume": 0, "off": True}))
            taken.add(line)
    return [note for _, _, note in sorted(placed, key=lambda p: (p[0], p[1]))]


def hit_held_s(score: Score) -> float:
    """How long a plug-in holds a hit before its note-off: a sixteenth note, as
    the Surge XT lab plays one (REQ-REN-13)."""
    return score.beat_s / 4


def notes(
    score: Score,
    events: Sequence[Event],
    name: str,
    *,
    held_s: float = 0.0,
    track: Track | None = None,
) -> list[dict[str, Data]]:
    """A voice's hits, slices or clips, each cut where it must stop and, with
    ``held_s``, let go that long after it starts unless the next comes first.
    A chopped break's ``track`` says which copy each slice plays on (REQ-REN-16)."""
    line_s = seconds_per_line(score)
    placed: list[tuple[int, int, dict[str, Data]]] = []
    taken: set[int] = set()
    own = [e for e in events if e.voice == name]
    for event in own:
        line, delay = place(event.time_s, line_s)
        note: dict[str, Data] = {"line": line, "delay": delay, "volume": volume(event.velocity)}
        if event.slice:
            note |= _sliced(event, track)
        if event.clip:
            note["clip"] = event.clip
        placed.append((line, delay, note))
        taken.add(line)
    offs = _offs(score, events, name) + (_slice_ends(own, track) if track else [])
    if held_s:
        starts = sorted(e.time_s for e in own)
        nexts = [*starts[1:], math.inf][: len(starts)]
        offs += [t + held_s for t, after in zip(starts, nexts, strict=True) if after > t + held_s]
    for time_s in sorted(offs):
        line, delay = place(time_s, line_s)
        if line not in taken:  # a new note on that line cuts the old one anyway
            off: dict[str, Data] = {"line": line, "delay": delay, "volume": 0, "off": True}
            placed.append((line, delay, off))
            taken.add(line)
    return [note for _, _, note in sorted(placed, key=lambda p: (p[0], p[1]))]


def note_columns(score: Score, events: Sequence[Event], name: str) -> int:
    """How many note columns a plug-in voice plays in (REQ-REN-13): one for
    each note of its chord, and as many again if it ties notes (legato)."""
    if not any(e.pitch for e in events if e.voice == name):
        return 1
    width = len(score.voice(name).chord) or 1
    ties = any(e.tie for e in events if e.voice == name)
    count = width * 2 if ties else width
    if count > MAX_COLUMNS:
        raise ValueError(
            f"{name}: a tied {width}-note chord needs {count} note columns; a track has "
            f"{MAX_COLUMNS}"
        )
    return count


def _just_after(time_s: float, line_s: float) -> tuple[int, int]:
    """The delay step after the one ``time_s`` falls on."""
    line, delay = place(time_s, line_s)
    return (line + 1, 0) if delay + 1 == DELAY_STEPS else (line, delay + 1)


def _banks(own: Sequence[Event], width: int) -> list[range]:
    """Each note's note columns, from 1: a tie moves the next note to the other set."""
    found: list[range] = []
    bank = 0
    for n in range(len(own)):
        if n and own[n - 1].tie:
            bank = 1 - bank
        found.append(range(bank * width + 1, (bank + 1) * width + 1))
    return found


def _plugin_off(own: Sequence[Event], n: int, line_s: float) -> tuple[int, int] | None:
    """Where note ``n``'s note-off goes; None when the next note ends it."""
    event = own[n]
    later = own[n + 1].time_s if n + 1 < len(own) else math.inf
    end = event.time_s + event.length_s
    if event.tie and later < math.inf:
        return _just_after(later, line_s)  # held until the next has started
    if later > end + 1e-9:
        return place(end, line_s)
    return None  # the next note starts first, in the same columns


def plain_velocity(own: Sequence[Event]) -> float:
    """How hard a melodic plug-in voice's plain notes are hit (REQ-REN-13):
    softer than its accents, if it has any, since velocity is how a plug-in
    hears an accent."""
    return PLAIN_VELOCITY if any(e.accent for e in own) else 1.0


def plugin_notes(
    score: Score, events: Sequence[Event], name: str, transpose: int = 0
) -> list[dict[str, Data]]:
    """A plug-in voice's notes (REQ-REN-13): MIDI notes at their pitch and
    velocity, a chord's notes side by side in note columns of their own, and a
    note-off in each where its gate ends. A note tied into the next is held
    until just after that one starts in the other columns, so the plug-in
    hears them overlap and plays them legato (gliding, if it's set to). A new
    note in the same columns ends the one before. In a voice with accents, a
    plain note is hit softer than an accented one: velocity is how a plug-in
    hears an accent. A hit plays middle C (C-5) for a sixteenth note. Every note is
    moved by ``transpose`` semitones, for a patch made to sound away from the
    keys it's played on (REQ-REN-15)."""
    own = sorted((e for e in events if e.voice == name), key=lambda e: e.time_s)
    if not any(e.pitch for e in own):
        key = plugin_note(HIT_PITCH + transpose)
        hits = notes(score, events, name, held_s=hit_held_s(score))
        return [hit if hit.get("off") else {**hit, "note": key} for hit in hits]
    shape = score.voice(name).chord or (0,)
    line_s = seconds_per_line(score)
    banks = _banks(own, len(shape))
    plain = plain_velocity(own)
    placed: dict[tuple[int, int], tuple[int, dict[str, Data]]] = {}  # a column's one note a line
    for event, columns in zip(own, banks, strict=True):
        line, delay = place(event.time_s, line_s)
        hit = volume(event.velocity * (1.0 if event.accent else plain))
        for column, above in zip(columns, shape, strict=True):
            pitch = event.pitch + above + transpose
            entry: dict[str, Data] = {"note": plugin_note(pitch), "volume": hit}
            placed.setdefault((line, column), (delay, entry))
    for n, columns in enumerate(banks):
        if (off := _plugin_off(own, n, line_s)) is not None:
            for column in columns:
                placed.setdefault((off[0], column), (off[1], {"volume": 0, "off": True}))
    ordered = sorted(placed.items(), key=lambda p: (p[0][0], p[1][0], p[0][1]))
    return [
        {"line": line, "delay": delay, "column": column, **entry}
        for (line, column), (delay, entry) in ordered
    ]


def _plugin(plugin: Plugin) -> dict[str, Data]:
    """A plug-in as the tool loads it (REQ-REN-13)."""
    found: dict[str, Data] = {"name": plugin.name}
    if plugin.kind:
        found["kind"] = plugin.kind
    if plugin.chunk:
        found["chunk"] = plugin.chunk
    settings: list[Data] = []
    for setting in plugin.settings:
        entry: dict[str, Data] = {"name": setting.name, "value": setting.value}
        entry["unit"] = setting.unit
        if setting.shows:
            entry["shows"] = setting.shows
        settings.append(entry)
    found["settings"] = settings
    if plugin.types:
        found["types"] = plugin.types
    if plugin.describe:
        found["describe"] = True
    return found


def lines_for(seconds: float, line_s: float) -> int:
    return max(1, math.ceil(round(seconds / line_s, 6)))


def pattern_lengths(score: Score, lines: int) -> list[tuple[int, str]]:
    """Each pattern's length in lines, and the name of the section it starts
    ("" for none): each section starts a pattern and runs over patterns of up
    to 4 bars (REQ-TRK-04). The rest of the song, all of it when there are no
    sections, is cut into 4-bar patterns."""
    bar = BEATS_A_BAR * lpb(score)
    found: list[tuple[int, str]] = []
    left = lines
    for section in score.sections:
        for first in range(section.first, section.last + 1, BARS_A_PATTERN):
            length = min(BARS_A_PATTERN, section.last + 1 - first) * bar
            found.append((length, section.name if first == section.first else ""))
            left -= length
    while left > 0:
        found.append((min(pattern_lines(score), left), ""))
        left -= pattern_lines(score)
    return found


def patterns(score: Score, lines: int) -> list[dict[str, Data]]:
    """The song's patterns for the bridge tool, a section's first one named after it."""
    found: list[dict[str, Data]] = []
    for length, section in pattern_lengths(score, lines):
        entry: dict[str, Data] = {"lines": length}
        if section:
            entry["section"] = section
        found.append(entry)
    return found


def _track_plan(score: Score, events: Sequence[Event], track: Track) -> dict[str, Data]:
    transpose, fine_tune = tuning(track.semitones)
    if (count := len(track.clips or ())) > CLIP_KEYS:
        raise ValueError(f"{track.name} has {count} clips; a Renoise instrument fits {CLIP_KEYS}")
    found: dict[str, Data] = {
        "name": track.name,
        "sample": track.sample,
        "volume": round(track.gain * (track.synth.boost if track.synth else 1.0), 6),
        "transpose": transpose,
        "fine_tune": fine_tune,
        "slices": list(track.slices),
    }
    if track.clips is not None:
        found["clips"] = [{"file": file, "name": name} for file, name in track.clips]
    if track.plugin is not None:
        found["plugin"] = _plugin(track.plugin)
        found["columns"] = note_columns(score, events, track.name)
        found["notes"] = plugin_notes(score, events, track.name, track.plugin.transpose)
        return found
    if track.synth is None:
        found["notes"] = notes(score, events, track.name, track=track)
        return found
    own = track.synth.families[0]
    found["label"] = own.name(track.name)
    found["zones"] = _zones(own.zones)
    found["release"] = round(track.synth.release_s, 6)
    found["notes"] = melodic_notes(score, events, track)
    return found


def _instruments(plans: Sequence[dict[str, Data]], tracks: Sequence[Track]) -> int:
    """Gives each track its instrument, after them each of a sampled synth's
    other instruments (accented, or for a syllable) in track order, and
    returns how many there are."""
    count = len(plans)
    for index, (found, track) in enumerate(zip(plans, tracks, strict=True), start=1):
        found["instrument"] = index
        more: list[Data] = []
        for family in track.synth.families[1:] if track.synth else ():
            count += 1
            entry: dict[str, Data] = {"name": family.name(track.name)}
            entry["zones"] = _zones(family.zones)
            entry["instrument"] = count
            more.append(entry)
        for copy in track.copies:  # a chopped break's (REQ-REN-16)
            count += 1
            transpose, fine_tune = tuning(copy.semitones)
            more.append(
                {
                    "name": copy.name,
                    "sample": copy.sample,
                    "volume": found["volume"],
                    "transpose": transpose,
                    "fine_tune": fine_tune,
                    "slices": list(copy.slices),
                    "instrument": count,
                }
            )
        if more:
            found["more"] = more
    return count


def song(
    score: Score,
    events: Sequence[Event],
    tracks: Sequence[Track],
    *,
    rate: int,
    save: str,
    renders: Sequence[dict[str, Data]],
    seconds: float | None = None,
) -> dict[str, Data]:
    """One song for the bridge tool: the plan, its mixer if the score mixes or
    ducks (REQ-REN-10, REQ-REN-11), where to save it, and what to render. A
    song with a plug-in starts with its lead-in (REQ-REN-13): ``lead_in_s`` says
    how much of each render to cut."""
    line_s = seconds_per_line(score)
    lines = lines_for(score.length_s if seconds is None else seconds, line_s)
    plans = [_track_plan(score, events, track) for track in tracks]
    lengths = [length for length, _ in pattern_lengths(score, lines)]
    bar_lines = BEATS_A_BAR * lpb(score)
    found: dict[str, Data] = {
        "bpm": score.bpm,
        "lpb": lpb(score),
        "tpl": TPL,
        "headroom_db": HEADROOM_DB,
        "patterns": patterns(score, lines),
        "lines": lines,
        "rate": rate,
        "save": save,
        "instruments": _instruments(plans, tracks),
        "tracks": plans,
        "renders": list(renders),
    }
    plugged = {track.name for track in tracks if track.plugin is not None}
    if plugged:
        found["lead"] = {"lines": lead_in_bars(score) * bar_lines, "name": LEAD_IN_NAME}
    mixer = mixplan.plan(
        score,
        events,
        lengths,
        line_s=line_s,
        lpb=lpb(score),
        bar_lines=bar_lines,
        tpl=TPL,
        plugged=plugged,
    )
    if mixer is not None:
        found["mix"] = mixer
        found["modes"] = {mode: list(roles) for mode, roles in mixplan.MODES.items()}
    return found
