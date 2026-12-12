"""Benchmark scores as data (spec/components/benchmarks.md, REQ-BEN-04).

A score is a TOML file: tempo, swing, bars, and one table per voice. Each
voice has a grid (the same notation as the spec) of 16 sixteenths or 12
eighth-note triplets (REQ-BEN-13), or a ``pulse`` that repeats every N
sixteenths across bar lines (polyrhythm), or a list of break ``slices``.
Velocity rules (alternation, ramps, seeded humanisation) are optional. A
melodic voice (BM-BASS-01) has 16 ``notes`` with a ``gate`` grid, plus
optional ``accent`` and ``slide`` rows and synth ``params``. ``swing`` moves
sixteenths, and ``feel`` places triplets within their beat. ``events`` turns
a score into hits at exact sample positions, so rendering and measuring both
start from the same list. A voice's sound is a catalogue search, a synth, or
one catalogue sound pinned by its hash with the reason it was picked
(REQ-BEN-16).

A track (spec/components/tracks.md) adds sections that say which voices play
in which bars (REQ-TRK-01), clip voices that play whole bars of a recording,
cued by the sections or by the voice's own ``cues`` (REQ-TRK-02, REQ-TRK-07),
phrase voices whose written lines are cued the same way (REQ-TRK-08),
excerpts: a block of a track's bars as a score of its own (REQ-TRK-03), and a
sample rate of its own (REQ-TRK-06).

Rows can hold several bars, split by ``|`` (REQ-BEN-17), a melodic voice can
play a chord shape on every note (REQ-BEN-18), and a ``syllables`` row makes
it sing (REQ-BEN-19). A score can mix its voices through strips, sends and
automation (spec/components/mix.md, ``mix.py``).
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import tomllib
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass, replace
from typing import Any, TypeGuard

from mph.bench import mix, projects
from mph.bench.mix import MixError, Send, Strip
from mph.renoise import surge

STEPS = 16  # sixteenths in a bar: the usual grid
TRIPLETS = 12  # eighth-note triplets in a bar: a triplet grid (REQ-BEN-13)
BEATS = 4  # beats in a bar
PULSES = TRIPLETS // BEATS  # triplet pulses in a beat
VELOCITY = {"X": 1.0, "x": 0.8, "o": 0.8}
STRAIGHT = 0.5
EVEN: tuple[float, ...] = (1.0, 1.0, 1.0)  # a feel with equal thirds
NOTE_LENGTH = 0.5  # of a step, for notes that don't slide
PITCH_CLASS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
DEFAULT_TAIL_S = 1.0
LEGACY_MAIN = "main"  # the variant of renders from before takes were equal
ENGINE_NAMES = ("renoise", "supercollider")
STANDARD_TAKES = ("renoise", "supercollider", "synth-kit")  # REQ-BEN-07
SOUND_KEYS = ("role", "words", "synth", "pick", "hash", "why")
HASH = re.compile(r"[0-9a-f]{64}")  # a catalogue sound's content hash (BLAKE2b-256)
CUE = ":"  # in a section's play list, "source:train" cues the clip "train" (REQ-TRK-02)
EXCERPT_KEYS = frozenset({"id", "title", "hear", "project", "excerpt"})  # REQ-TRK-03
BAR = "|"  # between the bars of a row that holds several (REQ-BEN-17)
MAX_CHORD = 8  # notes in one chord shape (REQ-BEN-18)
MASTERING_KEYS = ("maximizer", "loudness")  # in [master], besides its strip (REQ-MST-01, 05)
BOOST_DB = (0.0, 18.0)  # what Renoise 3.5.4's Maximizer shows (renoise-check, 2026-12-12)
CEILING_DB = (-6.0, 0.0)  # it goes to +3 dB, which would clip
LOUDNESS_LUFS = (-40.0, 0.0)
CHORD_RANGE = (-24, 36)  # semitones from the note
RATES = (44100, 48000, 88200, 96000, 176400, 192000)  # a track's own rate (REQ-TRK-06)
ONSETS = ("", "h", "y", "w", "l", "m", "n", "d", "b")  # a syllable's consonant (REQ-BEN-19)
VOWELS = ("a", "e", "i", "o", "u")
HUM = "m"  # a syllable of its own: a hum
SYLLABLE = re.compile(rf"[{''.join(ONSETS)}]?[{''.join(VOWELS)}]|{HUM}")
PHRASE_ROWS = frozenset({"gate", "notes", "accent", "slide", "syllables"})  # REQ-TRK-08


class ScoreError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Ramp:
    """Over the last ``steps`` steps of every ``every_bars``-th bar, velocity
    rises linearly from ``start`` to ``end``."""

    every_bars: int
    steps: int
    start: float
    end: float


@dataclass(frozen=True, slots=True)
class Sound:
    """What a voice asks for: a catalogue search, a SuperCollider voice, or one
    catalogue sound by its hash (REQ-BEN-16)."""

    role: str = ""
    words: tuple[str, ...] = ()
    synth: str = ""  # forces a synth voice, e.g. "mph_kick"; "auto" picks one by role
    pick: int = 1  # take the Nth best catalogue match
    hash: str = ""  # exactly this catalogue sound; the search above is its fallback
    why: str = ""  # why the sound or synth was picked, for people


def recorded(sound: Sound) -> dict[str, Any]:
    """A sound as score hashes and reports record it. ``why`` is for people,
    and a sound with no hash is recorded as before hashes could be pinned, so
    renders and the requests passed takes keep (REQ-BEN-15) stay put."""
    found = asdict(sound)
    found.pop("why")
    if not sound.hash:
        found.pop("hash")
    return found


@dataclass(frozen=True, slots=True)
class Clip:
    """Bars ``first`` to ``last`` of a clip voice's recording (REQ-TRK-02)."""

    name: str
    first: int
    last: int

    @property
    def bars(self) -> int:
        return self.last - self.first + 1


@dataclass(frozen=True, slots=True)
class Phrase:
    """A written line of a phrase voice, cued like a clip (REQ-TRK-08): a gate,
    notes and the other melodic rows, a bar or more long."""

    name: str
    grid: str  # the gate, its bars split by "|"
    notes: tuple[str, ...]
    accents: str = ""
    slides: str = ""
    syllables: tuple[str, ...] = ()  # REQ-BEN-19

    @property
    def bars(self) -> int:
        return len(bars_of(self.grid))


@dataclass(frozen=True, slots=True)
class Section:
    """Bars of an arranged score and the voices that play in them (REQ-TRK-01)."""

    name: str
    first: int
    last: int
    play: tuple[str, ...] = ()  # voice names; "voice:clip" cues one of its clips

    def cue(self, voice: str) -> str | None:
        """None if the section leaves the voice out, "" if it lists the voice on
        its own, or the name of the clip it cues."""
        for entry in self.play:
            name, _, clip = entry.partition(CUE)
            if name == voice:
                return clip
        return None


@dataclass(frozen=True, slots=True)
class Excerpt:
    """Which bars of which track an excerpt plays (REQ-TRK-03)."""

    of: str
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class Play:
    """One cue of a clip: the clip, the bar it starts on, and how many bars it
    plays before it ends or is stopped (REQ-TRK-02)."""

    voice: str
    clip: int  # into the voice's clips, or its phrases (REQ-TRK-08), from 0
    bar: int  # of the score, from 1
    bars: int


@dataclass(frozen=True, slots=True)
class Turn:
    """A knob the Renoise take turns (REQ-REN-15), one a Surge XT lab recipe
    turned or one the track needs turned: its name, what it shows, and its raw
    value, from 0 to 1."""

    name: str
    shows: str
    raw: float


@dataclass(frozen=True, slots=True)
class Route:
    """A modulation routing the Renoise take writes into a voice's patch before
    Surge XT loads it (REQ-REN-15): its source, as mph names Surge XT's, the
    knob it moves, by its name in the patch's XML, and how far, in that knob's
    own units."""

    source: str  # e.g. "Voice LFO 1"
    target: str  # e.g. "a_vca_level"
    depth: float
    output: int = 1  # which of a Formula modulator's outputs, from 1


@dataclass(frozen=True, slots=True)
class Plugged:
    """How the Renoise take plays a voice (REQ-REN-15): a plug-in, a patch
    file in its data folder, the knobs to turn, in order, how far its notes
    move, whether the kick ducks it in that take too, the modulation
    routings written into its patch, and that take's own gain on it."""

    plugin: str  # as Renoise lists it, e.g. "Surge XT"
    patch: str  # e.g. "patches_factory/Basses/Acid Classic.fxp"
    kind: str = ""  # "AU" or "VST3" when it matters which
    turn: tuple[Turn, ...] = ()
    transpose: int = 0  # semitones every note the plug-in gets is moved by
    ducked: bool = False  # one of the sidechain's targets in the Renoise take
    route: tuple[Route, ...] = ()
    formula: tuple[tuple[str, str], ...] = ()  # (an LFO's name in the patch, its Lua)
    gain_db: float = 0.0  # the Renoise take's own gain on the voice, on top of its gain_db


@dataclass(frozen=True, slots=True)
class Voice:
    name: str
    sound: Sound
    grid: str = ""  # 16 symbols, or 12 for eighth-note triplets
    pulse: int = 0  # hit every N sixteenths, continuing across bars
    slices: tuple[int, ...] = ()  # 1-based slice numbers, one per 8th note
    velocities: tuple[float, ...] = ()  # cycled per hit, overriding the grid symbol
    ramp: Ramp | None = None
    humanise: float = 0.0  # +/- fraction of velocity, seeded
    chokes: tuple[str, ...] = ()  # voices this one cuts short
    seconds: float = 0.0  # length limit for one-shots (0 = whole sound)
    gain_db: float = 0.0  # on top of the role's level target (REQ-BEN-09)
    notes: tuple[str, ...] = ()  # 16 note names for a melodic voice; ``grid`` is its gate
    accents: str = ""  # 16 of "X" or "."
    slides: str = ""  # 16 of "S" or ".": hold into the next step and glide
    params: tuple[tuple[str, float], ...] = ()  # synth controls, e.g. ("cutoff", 420.0)
    clips: tuple[Clip, ...] = ()  # bars of the voice's recording, cued by sections (REQ-TRK-02)
    bar_one_s: float = 0.0  # where the recording's bar 1 starts
    chord: tuple[int, ...] = ()  # semitones above each note, one synth each (REQ-BEN-18)
    cues: tuple[tuple[int, str], ...] = ()  # (bar, clip or phrase) cued in sections (REQ-TRK-07)
    strip: Strip | None = None  # its channel strip in a mix (REQ-MIX-01)
    syllables: tuple[str, ...] = ()  # one per step: a syllable where a note starts, else "-"
    phrases: tuple[Phrase, ...] = ()  # lines cued like clips (REQ-TRK-08)
    renoise: Plugged | None = None  # what the Renoise take plays it on (REQ-REN-15)

    @property
    def melodic(self) -> bool:
        return bool(self.notes or self.phrases)

    @property
    def sings(self) -> bool:
        """True when its notes carry syllables (REQ-BEN-19): it's a vocal line."""
        return bool(self.syllables) or any(p.syllables for p in self.phrases)

    @property
    def steps(self) -> int:
        """Grid steps in a bar: 16 sixteenths, or 12 triplets (REQ-BEN-13)."""
        return len(bars_of(self.grid)[0]) if self.grid else STEPS

    @property
    def length(self) -> int:
        """Grid steps before the pattern repeats: a bar's, or several bars' (REQ-BEN-17)."""
        return sum(len(bar) for bar in bars_of(self.grid)) if self.grid else STEPS

    @property
    def triplets(self) -> bool:
        return self.steps == TRIPLETS


Params = tuple[tuple[str, float], ...]
HOLD = "-"  # in a melodic gate: hold the note before it for one more step
SIDECHAIN_CHANGES = ("depth_db", "attack_ms", "hold_ms", "release_ms")  # what a variant may change


@dataclass(frozen=True, slots=True)
class Sidechain:
    """Targets dip in level on every hit of the trigger voice (REQ-BEN-12)."""

    trigger: str
    targets: tuple[str, ...]
    depth_db: float = 6.0
    attack_ms: float = 2.0
    release_ms: float = 200.0
    hold_ms: float = 0.0  # at full depth, between the attack and the release

    @property
    def active(self) -> bool:
        return self.depth_db > 0


@dataclass(frozen=True, slots=True)
class Mastering:
    """Renoise's Maximizer, last on the master track (REQ-MST-01), and the
    integrated loudness it is set to reach (REQ-MST-05)."""

    boost: float  # dB into the Maximizer, set from measurement
    ceiling: float  # dB it holds sample peaks under
    loudness: float | None = None  # LUFS; None: unchecked, as in an excerpt


@dataclass(frozen=True, slots=True)
class Variant:
    """Another way of making the same benchmark (REQ-BEN-07)."""

    name: str
    title: str
    engine: str = ""  # "" = the engine REQ-BEN-10 picks
    sounds: tuple[tuple[str, Sound], ...] = ()  # voice -> its replacement sound
    gains: tuple[tuple[str, float], ...] = ()  # voice -> gain_db
    every_voice_synth: bool = False
    params: tuple[tuple[str, Params], ...] = ()  # voice -> synth controls changed
    sidechain: tuple[tuple[str, float], ...] = ()  # SIDECHAIN_CHANGES field -> its new value
    grids: tuple[tuple[str, str], ...] = ()  # voice -> its replacement grid (REQ-BEN-13)
    feel: tuple[float, ...] = ()  # the score's feel replaced; () keeps it

    @property
    def as_scored(self) -> bool:
        """True when every voice plays the score's own sounds, levels, controls
        and timing. A sidechain change doesn't count: it changes what happens
        to the voices afterwards, not what they play."""
        changed = self.sounds or self.gains or self.params or self.every_voice_synth
        return not (changed or self.grids or self.feel)


@dataclass(frozen=True, slots=True)
class Score:
    id: str
    bpm: float
    bars: int
    voices: tuple[Voice, ...]
    swing: float = STRAIGHT
    seed: int = 1
    tail_s: float = DEFAULT_TAIL_S
    title: str = ""
    hear: str = ""  # the spec's "Hear:" text, for the listening page
    variants: tuple[Variant, ...] = ()  # declared in the score, besides the standard ones
    variant: str = ""  # which one this is; "" = the score as written, before a variant
    project: str = ""  # the group it belongs to (REQ-BEN-11)
    sidechain: Sidechain | None = None
    feel: tuple[float, ...] = EVEN  # lengths of a beat's three triplet pulses (REQ-BEN-13)
    sections: tuple[Section, ...] = ()  # REQ-TRK-01; none: every voice plays every bar
    lead_bars: int = 0  # an excerpt's patterns run on from this many bars before it
    excerpt: Excerpt | None = None  # REQ-TRK-03
    rate: int = 0  # a track's own sample rate (REQ-TRK-06); 0 = the production rate
    sends: tuple[Send, ...] = ()  # shared effects (REQ-MIX-02)
    master: Strip | None = None  # the master strip (REQ-MIX-01)
    mastering: Mastering | None = None  # Renoise's Maximizer (REQ-MST-01, REQ-MST-05)

    @property
    def step_s(self) -> float:
        return 60.0 / self.bpm / 4

    @property
    def beat_s(self) -> float:
        return 60.0 / self.bpm

    @property
    def bar_s(self) -> float:
        return STEPS * self.step_s

    @property
    def triplets(self) -> bool:
        """True when a voice plays on a triplet grid (REQ-BEN-13)."""
        return any(v.triplets for v in self.voices)

    @property
    def length_s(self) -> float:
        return self.bars * STEPS * self.step_s + self.tail_s

    @property
    def melodic(self) -> bool:
        """True when a voice plays notes: in Renoise, a sampled synth (REQ-REN-09)."""
        return any(v.melodic for v in self.voices)

    @property
    def mixed(self) -> bool:
        """True when the score mixes its voices (spec/components/mix.md)."""
        return bool(self.sends or self.master or any(v.strip for v in self.voices))

    @property
    def supercollider_only(self) -> str:
        """Why only SuperCollider can render this score yet, or "" if Renoise can too.
        Renoise builds an arranged track's melodic parts, mix and sidechain
        (REQ-BEN-07, REQ-REN-09 to REQ-REN-11); a benchmark's wait for #30 and #50."""
        if self.sections:
            return ""
        if self.melodic:
            return "a melodic part (glides and filter envelopes)"
        if self.sidechain:
            return "a sidechain"
        if self.mixed:
            return "a mix (strips, sends and automation)"
        return ""

    def voice(self, name: str) -> Voice:
        for voice in self.voices:
            if voice.name == name:
                return voice
        raise ScoreError(f"{self.id} has no voice {name!r}")

    def digest(self, extra: dict[str, Any] | None = None) -> str:
        """Hash of the score and anything else that shapes the render. Whatever
        a score doesn't use is left out, so scores from before it existed keep
        the hashes they had: a sidechain, a feel (REQ-BEN-13), sections, clips
        and excerpts (REQ-TRK-01 to 03), a rate (REQ-TRK-06), chords, cues
        and a mix."""
        shape = asdict(self)
        shape.pop("variants")  # other variants don't shape this render
        shape.pop("project")  # nor does the group it is listed in
        shape["voices"] = [_voice_shape(v) for v in self.voices]
        unused = {
            "sidechain": self.sidechain is None,
            "feel": self.feel == EVEN,
            "sections": not self.sections,
            "lead_bars": not self.lead_bars,
            "excerpt": self.excerpt is None,
            "rate": not self.rate,
            "sends": not self.sends,
            "master": self.master is None,
            "mastering": self.mastering is None,
        }
        for key in (k for k, empty in unused.items() if empty):
            shape.pop(key)
        payload = json.dumps({"score": shape, "extra": extra or {}}, sort_keys=True)
        return hashlib.blake2b(payload.encode(), digest_size=8).hexdigest()


def _voice_shape(voice: Voice) -> dict[str, Any]:
    shape = {**asdict(voice), "sound": recorded(voice.sound)}
    unused = {
        "clips": not voice.clips,
        "bar_one_s": not voice.bar_one_s,
        "chord": not voice.chord,
        "cues": not voice.cues,
        "strip": voice.strip is None,
        "syllables": not voice.syllables,
        "phrases": not voice.phrases,
        "renoise": voice.renoise is None,
    }
    for key in (k for k, empty in unused.items() if empty):
        shape.pop(key)
    if voice.renoise is not None:  # tables from before these keep their hashes
        r = voice.renoise
        for key, used in (("transpose", r.transpose), ("ducked", r.ducked), ("gain_db", r.gain_db)):
            if not used:
                shape["renoise"].pop(key)
    return shape


def clip_start_s(score: Score, voice: Voice, clip: Clip) -> float:
    """Where a clip starts in its recording, in seconds (REQ-TRK-02)."""
    return voice.bar_one_s + (clip.first - 1) * score.bar_s


Kind = tuple[int, int, bool, str]  # slice, pitch, accent, syllable


@dataclass(frozen=True, slots=True)
class Event:
    voice: str
    step: int  # global index into its voice's grid: sixteenths, or triplets (REQ-BEN-13)
    time_s: float  # after swing
    velocity: float
    slice: int = 0  # 1-based break slice, 0 for ordinary hits
    pitch: int = 0  # MIDI note for melodic voices
    accent: bool = False
    tie: bool = False  # held into the next note, which glides instead of retriggering
    length_s: float = 0.0  # how long a melodic note or a clip plays (0 for hits)
    clip: int = 0  # a clip voice's cue: its clip, from 1 (REQ-TRK-02)
    syllable: str = ""  # what a sung note sings (REQ-BEN-19)

    @property
    def kind(self) -> Kind:
        """What makes two hits of a voice sound alike, for templates."""
        return self.slice, self.pitch, self.accent, self.syllable

    def sample(self, rate: int) -> int:
        return round(self.time_s * rate)


# --- loading -------------------------------------------------------------------------


def bars_of(row: str) -> list[list[str]]:
    """A row's bars, each a list of its symbols: split at every "|" (REQ-BEN-17)."""
    return [part.split() for part in row.split(BAR)]


def cells(grid: str, *, hold: bool = False) -> list[str]:
    """A grid's symbols, bar after bar: 16 sixteenths a bar, or 12 eighth-note
    triplets (REQ-BEN-13), over one bar or several split by "|" (REQ-BEN-17)."""
    allowed = (*VELOCITY, ".", *((HOLD,) if hold else ()))
    bars = bars_of(grid)
    sizes = {len(bar) for bar in bars}
    symbols = [s for bar in bars for s in bar]
    if len(sizes) != 1 or sizes - {STEPS, TRIPLETS} or any(s not in allowed for s in symbols):
        shown = " ".join(allowed)
        raise ScoreError(
            f"a grid needs {STEPS} symbols from {shown} in each bar ({TRIPLETS} for "
            f"triplets), with bars split by {BAR!r}: {grid!r}"
        )
    return symbols


def _bars_text(bars: list[list[str]]) -> str:
    """A row written back with single spaces, keeping its bar lines."""
    return f" {BAR} ".join(" ".join(bar) for bar in bars)


def midi(note: str) -> int:
    """'C2' -> 36, 'D#2' -> 39, 'Bb1' -> 34."""
    match = re.fullmatch(r"([A-G])([#b]?)(-?\d)", note)
    if not match:
        raise ScoreError(f"not a note: {note!r} (try C2, D#2, Bb1)")
    letter, sign, octave = match.groups()
    shift = {"#": 1, "b": -1}.get(sign, 0)
    return PITCH_CLASS[letter] + shift + 12 * (int(octave) + 1)


def _row(text: str, allowed: str, name: str) -> str:
    """An accent or slide row, all of its bars' symbols in one line."""
    bars = bars_of(text)
    symbols = [s for bar in bars for s in bar]
    wrong = any(len(bar) != STEPS for bar in bars) or any(s not in allowed for s in symbols)
    if text and wrong:
        raise ScoreError(
            f"voice {name}: a row needs {STEPS} symbols a bar from {allowed!r}: {text!r}"
        )
    return " ".join(symbols)


def _params(raw: dict[str, Any]) -> Params:
    return tuple(sorted((str(k), float(v)) for k, v in raw.items()))


def _feel(raw: object, where: str) -> tuple[float, ...]:
    """A beat's three triplet pulses, as lengths in any unit: [41, 31, 28]."""
    numbers = raw if isinstance(raw, list) else []
    if len(numbers) != PULSES or not all(
        isinstance(v, int | float) and not isinstance(v, bool) and v > 0 for v in numbers
    ):
        raise ScoreError(f"{where}: feel needs {PULSES} lengths above 0, one per pulse of a beat")
    return tuple(float(v) for v in numbers)


def _sound(raw: dict[str, Any], where: str) -> Sound:
    if unknown := set(raw) - set(SOUND_KEYS):
        raise ScoreError(
            f"{where}: a sound takes {', '.join(SOUND_KEYS)}, not {', '.join(sorted(unknown))}"
        )
    words = raw.get("words", ())
    found = Sound(
        str(raw.get("role", "")),
        tuple(str(w) for w in words),
        str(raw.get("synth", "")),
        int(raw.get("pick", 1)),
        str(raw.get("hash", "")),
        str(raw.get("why", "")).strip(),
    )
    return _pinned(found, where) if found.hash else found


def _pinned(found: Sound, where: str) -> Sound:
    """A sound pinned by its hash (REQ-BEN-16): exactly one catalogue sound."""
    if not HASH.fullmatch(found.hash):
        raise ScoreError(f"{where}: hash needs the sound's 64 hex digits: {found.hash!r}")
    if found.synth:
        raise ScoreError(
            f"{where}: a sound pins a hash or asks for a synth, not both "
            '(over a synth, set synth = "")'
        )
    if not found.role:
        raise ScoreError(f"{where}: a pinned sound needs its role, for its level and fallback")
    if not found.why:
        raise ScoreError(f"{where}: a pinned sound needs a why, saying why it was picked")
    return found


def _grids(
    name: str, changes: dict[str, Any], voices: dict[str, Voice]
) -> tuple[tuple[str, str], ...]:
    """A variant's new drum grids, one per voice it changes (REQ-BEN-13)."""
    found = []
    for voice, change in changes.items():
        if "grid" in change:
            if not voices[voice].grid or voices[voice].melodic:
                raise ScoreError(f"variant {name}: only a drum grid can change ({voice})")
            grid = str(change["grid"])
            cells(grid)
            found.append((voice, _bars_text(bars_of(grid))))
    return tuple(found)


def _variant(name: str, raw: dict[str, Any], voices: dict[str, Voice]) -> Variant:
    engine = str(raw.get("engine", ""))
    if engine and engine not in ENGINE_NAMES:
        raise ScoreError(f"variant {name}: engine must be one of {', '.join(ENGINE_NAMES)}")
    changes = raw.get("voices", {})
    if unknown := set(changes) - set(voices):
        raise ScoreError(f"variant {name} changes unknown voices {sorted(unknown)}")
    sounds = []
    for voice, change in changes.items():
        if "sound" in change:
            merged = {**asdict(voices[voice].sound), **change["sound"]}
            sounds.append((voice, _sound(merged, f"variant {name}, voice {voice}")))
    gains = [(v, float(c["gain_db"])) for v, c in changes.items() if "gain_db" in c]
    params = [(v, _params(c["params"])) for v, c in changes.items() if "params" in c]
    sidechain = raw.get("sidechain", {})
    if unknown := set(sidechain) - set(SIDECHAIN_CHANGES):
        raise ScoreError(
            f"variant {name} changes {sorted(unknown)} of the sidechain; "
            f"it can change {', '.join(SIDECHAIN_CHANGES)}"
        )
    feel = _feel(raw["feel"], f"variant {name}") if "feel" in raw else ()
    return Variant(
        name,
        str(raw.get("title", name)),
        engine,
        tuple(sounds),
        tuple(gains),
        params=tuple(params),
        sidechain=tuple((k, float(sidechain[k])) for k in SIDECHAIN_CHANGES if k in sidechain),
        grids=_grids(name, changes, voices),
        feel=feel,
    )


def _bar_pair(raw: object, where: str) -> tuple[int, int]:
    """A first and last bar, [9, 12], with the last no earlier than the first."""
    pair = raw if isinstance(raw, list) else []
    whole = all(isinstance(b, int) and not isinstance(b, bool) for b in pair)
    if len(pair) != 2 or not whole or not 1 <= pair[0] <= pair[1]:  # noqa: PLR2004 - a pair
        raise ScoreError(f"{where} needs a first and last bar from 1 up, like [9, 12]: {raw!r}")
    return int(pair[0]), int(pair[1])


def _clips(name: str, raw: object) -> tuple[Clip, ...]:
    """A clip voice's named bars of its recording (REQ-TRK-02)."""
    if not isinstance(raw, dict):
        raise ScoreError(f"voice {name}: clips names bars, like {{ train = [9, 12] }}")
    found = []
    for clip, bars in raw.items():
        if CUE in clip:
            raise ScoreError(f"voice {name}: a clip's name can't hold {CUE!r}: {clip!r}")
        found.append(Clip(str(clip), *_bar_pair(bars, f"voice {name}, clip {clip}")))
    return tuple(found)


def _clip_voice(voice: Voice) -> Voice:
    """A clip voice plays its recording as it is (REQ-TRK-02)."""
    if not voice.sound.hash:
        raise ScoreError(f"voice {voice.name}: a clip voice pins its recording by its hash")
    if voice.bar_one_s < 0:
        raise ScoreError(f"voice {voice.name}: bar_one_s can't be before the recording starts")
    rules = (voice.velocities, voice.ramp, voice.humanise, voice.chokes, voice.seconds)
    if any(rules) or voice.melodic:
        raise ScoreError(
            f"voice {voice.name}: a clip voice plays its clips as they are, so it takes "
            "no notes, velocities, ramp, humanise, chokes or seconds"
        )
    return voice


def _chord(name: str, raw: object) -> tuple[int, ...]:
    """A chord shape: semitones above each note (REQ-BEN-18)."""
    shape = raw if isinstance(raw, list) else []
    low, high = CHORD_RANGE
    whole = all(isinstance(n, int) and not isinstance(n, bool) for n in shape)
    if not 1 <= len(shape) <= MAX_CHORD or not whole or len(set(shape)) != len(shape):
        raise ScoreError(
            f"voice {name}: chord lists 1 to {MAX_CHORD} different semitones above each "
            "note, like [0, 3, 7, 10]"
        )
    if not all(low <= n <= high for n in shape):
        raise ScoreError(f"voice {name}: a chord's notes are {low} to {high} semitones away")
    return tuple(int(n) for n in shape)


def _cue_pair(pair: object) -> TypeGuard[list[Any]]:
    """True for [bar, clip], like [40, "verse"]."""
    if not isinstance(pair, list) or len(pair) != 2:  # noqa: PLR2004 - a bar and a clip
        return False
    bar, clip = pair
    return isinstance(bar, int) and not isinstance(bar, bool) and isinstance(clip, str)


def _voice_cues(name: str, raw: object) -> tuple[tuple[int, str], ...]:
    """A clip voice's own cues: [bar, clip] pairs, kept in bar order (REQ-TRK-07)."""
    found = []
    for pair in raw if isinstance(raw, list) else [None]:
        if not _cue_pair(pair):
            raise ScoreError(f'voice {name}: cues lists [bar, clip] pairs, like [[40, "verse"]]')
        found.append((int(pair[0]), str(pair[1])))
    return tuple(sorted(found))


def _strip(name: str, raw: dict[str, Any]) -> Strip | None:
    try:
        return mix.strip(raw.get("mix"), raw.get("automate"), f"voice {name}")
    except MixError as exc:
        raise ScoreError(str(exc)) from exc


def _tokens(text: object) -> tuple[str, ...]:
    """A row's entries, bar lines left out: notes or syllables."""
    return tuple(n for n in str(text).split() if n != BAR)


PLUGGED_KEYS = (
    "plugin",
    "patch",
    "kind",
    "turn",
    "route",
    "formula",
    "transpose",
    "ducked",
    "gain_db",
)
PLUGIN_KINDS = ("", "AU", "VST3")
TRANSPOSE_LIMIT = 48  # semitones either way: four octaves
PLUGGED_GAIN_DB = (-30.0, 12.0)  # as far as a level-matching gain goes (REQ-BEN-09)


def _turn(where: str, entry: object) -> Turn:
    """One knob of a recipe: [name, what it shows, raw value from 0 to 1]."""
    if isinstance(entry, list) and len(entry) == 3:  # noqa: PLR2004 - name, shows, raw
        name, shows, raw = entry
        number = isinstance(raw, int | float) and not isinstance(raw, bool) and 0 <= raw <= 1
        if isinstance(name, str) and name.strip() and isinstance(shows, str) and number:
            return Turn(name.strip(), shows, float(raw))
    raise ScoreError(
        f"{where}: turn lists [knob, what it shows, raw value from 0 to 1], "
        'like [["A Osc 1 Type", "Sine", 0.0909]]'
    )


STORAGE_NAME = re.compile(r"[a-z]\w*")  # a Surge XT knob's name in a patch's XML


FORMULA_OUTPUTS = 8  # a Formula modulator's outputs


def _route(where: str, entry: object) -> Route:
    """One modulation routing: [source, the knob's name in the patch, depth],
    and the output of a Formula modulator it takes, from 1, when not the first."""
    if isinstance(entry, list) and len(entry) in (3, 4):
        source, target, depth, *rest = entry
        output = rest[0] if rest else 1
        if (
            isinstance(source, str)
            and isinstance(target, str)
            and STORAGE_NAME.fullmatch(target)
            and isinstance(depth, int | float)
            and not isinstance(depth, bool)
            and math.isfinite(depth)
            and isinstance(output, int)
            and not isinstance(output, bool)
            and 1 <= output <= FORMULA_OUTPUTS
        ):
            if source not in surge.SOURCES:
                known = ", ".join(surge.SOURCES)
                raise ScoreError(f"{where}: route's sources are {known}, not {source!r}")
            return Route(source, target, float(depth), output)
    raise ScoreError(
        f"{where}: route lists [source, the knob's name in the patch, depth], and a "
        f"formula's output from 1 to {FORMULA_OUTPUTS} after it when not the first, "
        'like [["Voice LFO 1", "a_vca_level", -48], ["Scene LFO 1", "a_pan", 1, 4]]'
    )


def _formulas(where: str, raw: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    """A built voice's Formula modulators: each LFO, by its name in the patch, and its Lua."""
    entries = raw.get("formula", {})
    if isinstance(entries, dict) and all(
        surge.LFO.fullmatch(name) and isinstance(code, str) and code.strip()
        for name, code in entries.items()
    ):
        return tuple(entries.items())
    raise ScoreError(
        f"{where}: formula gives an LFO, by its name in the patch (a_lfo0 to a_lfo5 are "
        "scene A's voice LFOs, a_lfo6 to a_lfo11 its scene LFOs, b_ for scene B), "
        'its Lua, like formula = { a_lfo6 = "function process(state) ... end" }'
    )


def _routes(where: str, raw: dict[str, Any]) -> tuple[Route, ...]:
    """A built voice's modulation routings, each source and knob once (REQ-REN-15)."""
    entries = raw.get("route", [])
    if not isinstance(entries, list):
        raise ScoreError(f"{where}: route is a list of modulation routings")
    routes = tuple(_route(where, entry) for entry in entries)
    pairs = [(r.source, r.output, r.target) for r in routes]
    if twice := sorted({p for p in pairs if pairs.count(p) > 1}):
        source, output, target = twice[0]
        which = f"{source}'s output {output}" if output > 1 else source
        raise ScoreError(f"{where} routes {which} to {target} twice")
    return routes


def _plugged(name: str, raw: object) -> Plugged:
    """A voice's renoise table (REQ-REN-15)."""
    where = f"voice {name}: renoise"
    if not isinstance(raw, dict):
        raise ScoreError(f"{where} is a table of its own, [voices.{name}.renoise]")
    unknown = sorted(set(raw) - set(PLUGGED_KEYS))
    if unknown:
        raise ScoreError(f"{where} has no {', '.join(unknown)}: it takes {', '.join(PLUGGED_KEYS)}")
    plugin, patch, kind = raw.get("plugin"), raw.get("patch"), raw.get("kind", "")
    if not isinstance(plugin, str) or not plugin.strip():
        raise ScoreError(f'{where} names the plug-in, as Renoise lists it: plugin = "Surge XT"')
    parts = patch.replace("\\", "/").split("/") if isinstance(patch, str) else []
    if not parts or not parts[-1].endswith(".fxp") or parts[0] == "" or ".." in parts:
        raise ScoreError(
            f"{where} names a patch file inside the plug-in's data folder, like "
            'patch = "patches_factory/Basses/Acid Classic.fxp"'
        )
    if kind not in PLUGIN_KINDS:
        raise ScoreError(f'{where}: kind is "AU" or "VST3", or left out')
    turns = raw.get("turn", [])
    if not isinstance(turns, list):
        raise ScoreError(f"{where}: turn is a list of knobs")
    knobs = tuple(_turn(where, t) for t in turns)
    names = [k.name for k in knobs]
    if twice := sorted({n for n in names if names.count(n) > 1}):
        raise ScoreError(f"{where} turns {', '.join(twice)} twice: a recipe turns each knob once")
    return Plugged(
        plugin.strip(),
        "/".join(parts),
        str(kind),
        knobs,
        _transpose(where, raw),
        _ducked(where, raw),
        _routes(where, raw),
        _formulas(where, raw),
        _plugged_gain(where, raw),
    )


def _transpose(where: str, raw: dict[str, Any]) -> int:
    """How far a plug-in voice's notes are moved, in whole semitones (REQ-REN-15)."""
    transpose = raw.get("transpose", 0)
    whole = isinstance(transpose, int) and not isinstance(transpose, bool)
    if whole and abs(transpose) <= TRANSPOSE_LIMIT:
        return int(transpose)
    raise ScoreError(
        f"{where}: transpose is a whole number of semitones from -{TRANSPOSE_LIMIT} to "
        f"{TRANSPOSE_LIMIT}, like transpose = 24 for two octaves up"
    )


def _ducked(where: str, raw: dict[str, Any]) -> bool:
    """Whether the kick ducks a plug-in voice in the Renoise take (REQ-REN-15)."""
    ducked = raw.get("ducked", False)
    if isinstance(ducked, bool):
        return ducked
    raise ScoreError(f"{where}: ducked is true or false, like ducked = true")


def _plugged_gain(where: str, raw: dict[str, Any]) -> float:
    """The Renoise take's own gain on a plug-in voice, in dB (REQ-REN-15)."""
    gain, (low, high) = raw.get("gain_db", 0.0), PLUGGED_GAIN_DB
    if _number(gain) and low <= gain <= high:
        return float(gain)
    raise ScoreError(f"{where}: gain_db is dB from {low:g} to {high:g}, like gain_db = -6")


def _check_ducked(score: Score) -> None:
    """A voice the Renoise take ducks needs the score's sidechain, and one
    the sidechain doesn't duck or trigger already (REQ-REN-15)."""
    chain = score.sidechain
    for voice in (v for v in score.voices if v.renoise is not None and v.renoise.ducked):
        where = f"voice {voice.name}: renoise: ducked"
        if chain is None:
            raise ScoreError(f"{where} needs the score's [sidechain], which does the ducking")
        role = {chain.trigger: "trigger", **dict.fromkeys(chain.targets, "target")}
        if voice.name in role:
            raise ScoreError(
                f"{where} is for a voice the sidechain leaves alone, not its {role[voice.name]}"
            )


def renoise_take(score: Score) -> Score:
    """The score as the Renoise take plays it (REQ-REN-15): a plug-in voice
    adds its table's gain to its own, and the sidechain ducks every voice
    whose renoise table says ducked, as well as its targets."""
    voices = tuple(
        replace(v, gain_db=v.gain_db + v.renoise.gain_db)
        if v.renoise is not None and v.renoise.gain_db
        else v
        for v in score.voices
    )
    if voices != score.voices:
        score = replace(score, voices=voices)
    chain = score.sidechain
    more = tuple(v.name for v in score.voices if v.renoise is not None and v.renoise.ducked)
    if chain is None or not more:
        return score
    return replace(score, sidechain=replace(chain, targets=chain.targets + more))


def _plays_plugin(voice: Voice) -> None:
    """Only a synth voice plays a plug-in in the Renoise take (REQ-REN-15)."""
    if voice.renoise is not None and (voice.clips or voice.slices or voice.sings):
        raise ScoreError(
            f"voice {voice.name}: only a synth voice plays a plug-in in the Renoise take, "
            "not a recording's clips, a break's slices or a voice that sings (REQ-REN-15)"
        )


def _voice(name: str, raw: dict[str, Any]) -> Voice:
    ramp = raw.get("ramp")
    voice = Voice(
        name=name,
        sound=_sound(raw.get("sound", {}), f"voice {name}"),
        grid=str(raw.get("grid", "")),
        pulse=int(raw.get("pulse", 0)),
        slices=tuple(int(n) for n in raw.get("slices", ())),
        velocities=tuple(float(v) for v in raw.get("velocities", ())),
        ramp=Ramp(**ramp) if ramp else None,
        humanise=float(raw.get("humanise", 0.0)),
        chokes=tuple(str(v) for v in raw.get("chokes", ())),
        seconds=float(raw.get("seconds", 0.0)),
        gain_db=float(raw.get("gain_db", 0.0)),
        notes=_tokens(raw.get("notes", "")),
        accents=_row(str(raw.get("accent", "")), "X.", name),
        slides=_row(str(raw.get("slide", "")), "S.", name),
        params=_params(raw.get("params", {})),
        clips=_clips(name, raw["clips"]) if "clips" in raw else (),
        bar_one_s=float(raw.get("bar_one_s", 0.0)),
        chord=_chord(name, raw["chord"]) if "chord" in raw else (),
        cues=_voice_cues(name, raw["cues"]) if "cues" in raw else (),
        strip=_strip(name, raw),
        syllables=_tokens(raw.get("syllables", "")),
        phrases=_phrases(name, raw["phrases"]) if "phrases" in raw else (),
        renoise=_plugged(name, raw["renoise"]) if "renoise" in raw else None,
    )
    _plays_plugin(voice)
    if voice.phrases:
        if voice.notes or "gate" in raw or voice.accents or voice.slides or voice.syllables:
            raise ScoreError(
                f"voice {name}: a phrase voice writes its gate, notes, accent, slide and "
                "syllables rows in each of its phrases"
            )
    elif voice.notes:
        rows = _rows(f"voice {name}", str(raw.get("gate", "")), str(raw["notes"]), voice)
        voice = replace(voice, grid=rows)
    elif voice.accents or voice.slides or voice.chord or voice.syllables:
        raise ScoreError(f"voice {name}: accent, slide and syllables rows need notes, as chords do")
    if voice.cues and not cueable(voice):
        raise ScoreError(f"voice {name}: cues cue clips or phrases, so the voice needs some")
    if sum(bool(x) for x in (voice.grid, voice.pulse, voice.slices, cueable(voice))) != 1:
        raise ScoreError(f"voice {name}: give exactly one of grid, pulse, slices, clips or phrases")
    if voice.grid:
        cells(voice.grid, hold=voice.melodic)
    return _clip_voice(voice) if voice.clips else voice


def cueable(voice: Voice) -> tuple[Clip | Phrase, ...]:
    """What a voice's cues name: its clips (REQ-TRK-02) or its phrases (REQ-TRK-08)."""
    return voice.clips or voice.phrases


def _rows(where: str, gate: str, notes: str, voice: Voice) -> str:
    """A melodic voice's or phrase's rows, checked: 16 steps a bar, every row as
    many bars long (REQ-BEN-17), a syllable for every note that starts
    (REQ-BEN-19). Returns the gate."""
    if not gate:
        raise ScoreError(f"{where}: a melodic voice needs a gate row")
    bars = bars_of(gate)
    if any(len(bar) != STEPS for bar in bars):
        raise ScoreError(f"{where}: a melodic gate row needs {STEPS} steps a bar")
    if [len(bar) for bar in bars_of(notes)] != [STEPS] * len(bars):
        raise ScoreError(
            f"{where}: notes needs {STEPS} entries a bar, over as many bars as the gate"
        )
    for row in (" ".join(voice.syllables), voice.accents, voice.slides):
        if row and len(row.split()) != STEPS * len(bars):
            raise ScoreError(f"{where}: accent, slide and syllables rows span the gate's bars")
    symbols = cells(gate, hold=True)
    _named(where, voice.notes, symbols)
    _sung(where, symbols, voice.slides.split() or ["."] * len(symbols), voice.syllables)
    return gate


def _named(where: str, notes: tuple[str, ...], symbols: list[str]) -> None:
    """The gate plays at least one note, and every note it plays is a real one."""
    if not any(symbol in VELOCITY for symbol in symbols):
        raise ScoreError(f"{where}: a melodic gate row needs at least one note")
    for note, symbol in zip(notes, symbols, strict=True):
        if note != HOLD or symbol in VELOCITY:  # a held or silent step needn't name a note
            midi(note)


def slid_into(gate: list[str], slides: list[str], step: int) -> bool:
    """True when the note on ``step`` is a tie from the note before it, which
    glides into it instead of a new note starting (BM-BASS-01)."""
    return (
        step > 0
        and gate[step] in VELOCITY
        and gate[step - 1] in VELOCITY
        and slides[step - 1] == "S"
    )


def _sung(where: str, gate: list[str], slides: list[str], syllables: tuple[str, ...]) -> None:
    """Every note that starts has a syllable, and every other step "-" (REQ-BEN-19)."""
    for step, syllable in enumerate(syllables):
        starts = gate[step] in VELOCITY and not slid_into(gate, slides, step)
        place = f"bar {step // STEPS + 1}, step {step % STEPS + 1}"
        if starts and not SYLLABLE.fullmatch(syllable):
            raise ScoreError(
                f"{where}: the note at {place} sings {syllable!r}; a syllable is a vowel "
                f"({' '.join(VOWELS)}) after a consonant ({' '.join(ONSETS[1:])}) or "
                f"none, or {HUM} for a hum"
            )
        if not starts and syllable != HOLD:
            raise ScoreError(
                f"{where}: no note starts at {place}, so its syllable is {HOLD!r}, not {syllable!r}"
            )


def _phrases(name: str, raw: object) -> tuple[Phrase, ...]:
    """A phrase voice's lines, each a table of melodic rows (REQ-TRK-08)."""
    if not isinstance(raw, dict) or not raw:
        raise ScoreError(f"voice {name}: phrases names lines, like [voices.{name}.phrases.hook]")
    return tuple(_phrase(name, str(key), table) for key, table in raw.items())


def _phrase(name: str, key: str, raw: object) -> Phrase:
    where = f"voice {name}, phrase {key}"
    if CUE in key:
        raise ScoreError(f"{where}: a phrase's name can't hold {CUE!r}")
    if not isinstance(raw, dict) or "notes" not in raw:
        raise ScoreError(f"{where} needs gate and notes rows")
    if unknown := set(raw) - PHRASE_ROWS:
        rows = ", ".join(sorted(PHRASE_ROWS))
        raise ScoreError(f"{where} takes the rows {rows}, not {', '.join(sorted(unknown))}")
    line = Voice(
        name=name,
        sound=Sound(),
        notes=_tokens(raw["notes"]),
        accents=_row(str(raw.get("accent", "")), "X.", f"{name}, phrase {key}"),
        slides=_row(str(raw.get("slide", "")), "S.", f"{name}, phrase {key}"),
        syllables=_tokens(raw.get("syllables", "")),
    )
    gate = _rows(where, str(raw.get("gate", "")), str(raw["notes"]), line)
    return Phrase(key, gate, line.notes, line.accents, line.slides, line.syllables)


def _sidechain(raw: dict[str, Any], voices: dict[str, Voice]) -> Sidechain:
    found = Sidechain(
        trigger=str(raw["trigger"]),
        targets=tuple(str(t) for t in raw["targets"]),
        depth_db=float(raw.get("depth_db", 6.0)),
        attack_ms=float(raw.get("attack_ms", 2.0)),
        release_ms=float(raw.get("release_ms", 200.0)),
        hold_ms=float(raw.get("hold_ms", 0.0)),
    )
    if unknown := {found.trigger, *found.targets} - set(voices):
        raise ScoreError(f"the sidechain names unknown voices {sorted(unknown)}")
    if not found.targets or found.trigger in found.targets:
        raise ScoreError("the sidechain needs targets other than its trigger")
    return _shaped(found, "the sidechain")


def _shaped(found: Sidechain, where: str) -> Sidechain:
    if found.depth_db < 0 or found.attack_ms <= 0 or found.release_ms <= 0 or found.hold_ms < 0:
        raise ScoreError(
            f"{where} needs a depth of 0 dB or more, a positive attack and release, "
            "and a hold of 0 ms or more"
        )
    return found


def _changed_sidechain(sidechain: Sidechain | None, variant: Variant) -> Sidechain | None:
    """The score's sidechain with a variant's changes (REQ-BEN-07, REQ-BEN-12)."""
    if not variant.sidechain:
        return sidechain
    if sidechain is None:
        raise ScoreError(f"variant {variant.name} changes a sidechain the score doesn't have")
    changes = dict(variant.sidechain)
    changed = replace(
        sidechain,
        depth_db=changes.get("depth_db", sidechain.depth_db),
        attack_ms=changes.get("attack_ms", sidechain.attack_ms),
        release_ms=changes.get("release_ms", sidechain.release_ms),
        hold_ms=changes.get("hold_ms", sidechain.hold_ms),
    )
    return _shaped(changed, f"variant {variant.name}'s sidechain")


def _section(raw: dict[str, Any], n: int) -> Section:
    where = f"section {n}"
    if not isinstance(raw, dict) or not str(raw.get("name", "")).strip():
        raise ScoreError(f"{where} needs a name, its bars and the voices that play in it")
    play = raw.get("play", [])
    if not isinstance(play, list) or not all(isinstance(p, str) for p in play):
        raise ScoreError(f'{where}: play lists voice names, like ["kick", "source:train"]')
    first, last = _bar_pair(raw.get("bars"), f"{where} ({raw['name']})")
    return Section(str(raw["name"]).strip(), first, last, tuple(play))


def _entry_problem(entry: str, voices: dict[str, Voice]) -> str:
    """What is wrong with one entry of a section's play list, or ""."""
    name, cued, clip = entry.partition(CUE)
    voice = voices.get(name)
    if voice is None:
        return f"names an unknown voice {name!r}"
    if cued and not cueable(voice):
        return f"cues {clip!r} on {name}, which plays no clips or phrases"
    if cued and clip not in {c.name for c in cueable(voice)}:
        return f"cues {clip!r}, which isn't one of {name}'s {_kind_of(voice)}"
    return ""


def _kind_of(voice: Voice) -> str:
    return "clips" if voice.clips else "phrases"


def _check_section(section: Section, voices: dict[str, Voice], score_id: str) -> None:
    where = f"{score_id}: section {section.name!r}"
    for entry in section.play:
        if problem := _entry_problem(entry, voices):
            raise ScoreError(f"{where} {problem}")
    names = [entry.partition(CUE)[0] for entry in section.play]
    if len(set(names)) != len(names):
        raise ScoreError(f"{where} lists a voice twice")


def _arranged(score: Score) -> Score:
    """Sections must run from bar 1 to the last bar, one after another, and
    only a score with sections can have clip or phrase voices (REQ-TRK-01,
    REQ-TRK-02, REQ-TRK-08)."""
    if not score.sections:
        if cued := [v for v in score.voices if cueable(v)]:
            raise ScoreError(
                f"{score.id}: sections cue {_kind_of(cued[0])}, so {cued[0].name} needs sections"
            )
        return score
    voices = {v.name: v for v in score.voices}
    expected = 1
    for section in score.sections:
        if section.first != expected:
            raise ScoreError(
                f"{score.id}: section {section.name!r} starts at bar {section.first}, "
                f"but sections follow each other, so it should start at bar {expected}"
            )
        _check_section(section, voices, score.id)
        expected = section.last + 1
    if expected != score.bars + 1:
        raise ScoreError(f"{score.id}: the sections end at bar {expected - 1}, not {score.bars}")
    for voice in (v for v in score.voices if v.cues):
        _check_cues(score, voice)
    plays(score)  # a section that lets a clip carry on needs one playing
    return score


def _section_at(score: Score, bar: int) -> Section:
    return next(s for s in score.sections if s.first <= bar <= s.last)


def _check_cues(score: Score, voice: Voice) -> None:
    """A voice's own cues name its clips or phrases, fall in sections that list
    it, and don't clash with each other or with a section's cue (REQ-TRK-07)."""
    names = {clip.name for clip in cueable(voice)}
    bars = [bar for bar, _ in voice.cues]
    where = f"{score.id}: {voice.name}"
    if len(set(bars)) != len(bars):
        raise ScoreError(f"{where} cues two {_kind_of(voice)} in one bar")
    for bar, clip in voice.cues:
        if clip not in names:
            raise ScoreError(f"{where} cues {clip!r}, which isn't one of its {_kind_of(voice)}")
        if not 1 <= bar <= score.bars:
            raise ScoreError(f"{where} cues {clip!r} at bar {bar}, outside its {score.bars} bars")
        section = _section_at(score, bar)
        listed = section.cue(voice.name)
        if listed is None:
            raise ScoreError(
                f"{where} cues {clip!r} at bar {bar}, but section {section.name!r} leaves "
                f"{voice.name} out"
            )
        if listed and section.first == bar:
            raise ScoreError(f"{where}: section {section.name!r} already cues {listed!r} there")


def parse(raw: dict[str, Any]) -> Score:
    if "excerpt" in raw:
        return _excerpt_file(raw)
    try:
        voices = tuple(_voice(name, table) for name, table in raw["voices"].items())
        score = Score(
            id=str(raw["id"]),
            bpm=float(raw["bpm"]),
            bars=int(raw["bars"]),
            voices=voices,
            swing=float(raw.get("swing", STRAIGHT)),
            seed=int(raw.get("seed", 1)),
            tail_s=float(raw.get("tail_s", DEFAULT_TAIL_S)),
            title=str(raw.get("title", "")),
            hear=str(raw.get("hear", "")),
            project=str(raw.get("project", "")),
            feel=_feel(raw["feel"], str(raw["id"])) if "feel" in raw else EVEN,
        )
        by_name = {v.name: v for v in voices}
        declared = tuple(
            _variant(str(name), table, by_name) for name, table in raw.get("variants", {}).items()
        )
        sidechain = _sidechain(raw["sidechain"], by_name) if "sidechain" in raw else None
        for variant in declared:
            _changed_sidechain(sidechain, variant)  # a mistake is reported on load
        sections = tuple(_section(table, n) for n, table in enumerate(raw.get("sections", []), 1))
        score = replace(
            score,
            variants=declared,
            sidechain=sidechain,
            sections=sections,
            rate=_rate(raw.get("rate", 0), score.id),
        )
        score = _mixed(score, raw)
    except (KeyError, TypeError) as exc:
        raise ScoreError(f"score is missing or mistypes {exc}") from exc
    if not STRAIGHT <= score.swing < 1:
        raise ScoreError(f"{score.id}: swing must be from 0.5 (straight) to under 1")
    for voice in voices:
        _check_chokes(score, voice)
    _check_ducked(score)
    return _arranged(score)


def _rate(raw: object, score_id: str) -> int:
    """A track's own sample rate, or 0 for the production rate (REQ-TRK-06)."""
    if raw == 0:
        return 0
    if isinstance(raw, bool) or raw not in RATES:
        rates = ", ".join(str(r) for r in RATES)
        raise ScoreError(f"{score_id}: rate is one of {rates}, not {raw!r}")
    return int(str(raw))


def _mixed(score: Score, raw: dict[str, Any]) -> Score:
    """The score's sends and master strip, checked against its strips (REQ-MIX-01, 02)."""
    try:
        sends = mix.sends(raw["sends"]) if "sends" in raw else ()
        table = raw.get("master")
        master = None
        if table is not None:
            settings = {k: v for k, v in dict(table).items() if k != "automate"}
            extra = {k: settings[k] for k in MASTERING_KEYS if k in settings}
            where = "the master"
            master = mix.strip(settings, table.get("automate"), where, extra=extra) or mix.Strip()
        strips = {v.name: v.strip for v in score.voices if v.strip is not None}
        mix.check(strips, sends, master, score.id)
    except MixError as exc:
        raise ScoreError(str(exc)) from exc
    for send in (s for s in sends if s.kind == mix.DELAY):
        if send.setting("beats") * score.beat_s > mix.MAX_DELAY_S:
            raise ScoreError(
                f"{score.id}: send {send.name}'s echo comes after {send.setting('beats'):g} "
                f"beats, longer than the {mix.MAX_DELAY_S:g} seconds a delay holds"
            )
    mastering = _mastering(score.id, raw.get("master") or {})
    return replace(score, sends=sends, master=master, mastering=mastering)


def _mastering(score_id: str, table: Mapping[str, Any]) -> Mastering | None:
    """The master's Maximizer and loudness target (REQ-MST-01, REQ-MST-05)."""
    if "maximizer" not in table:
        if "loudness" in table:
            raise ScoreError(f"{score_id}: the master's loudness needs a maximizer to reach it")
        return None
    raw = table["maximizer"]
    where = f"{score_id}: the master's maximizer"
    if not isinstance(raw, Mapping) or set(raw) != {"boost", "ceiling"}:
        raise ScoreError(f"{where} is {{ boost = dB, ceiling = dB }}, not {raw!r}")
    found = {}
    for key, (low, high) in (("boost", BOOST_DB), ("ceiling", CEILING_DB)):
        value = raw[key]
        if not (_number(value) and low <= value <= high):
            raise ScoreError(f"{where}'s {key} goes from {low:g} to {high:g} dB, not {value!r}")
        found[key] = float(value)
    loudness = table.get("loudness")
    if loudness is not None:
        low, high = LOUDNESS_LUFS
        if not (_number(loudness) and low < loudness < high):
            raise ScoreError(
                f"{score_id}: the master's loudness is integrated LUFS, between {low:g} and "
                f"{high:g}, not {loudness!r}"
            )
        loudness = float(loudness)
    return Mastering(found["boost"], found["ceiling"], loudness)


def _number(value: object) -> TypeGuard[int | float]:
    return isinstance(value, int | float) and not isinstance(value, bool)


def unmixed(score: Score) -> Score:
    """The score with its voices straight to their stems: no strips, sends or
    master. Templates, one-shots and probes measure the voices this way."""
    if not score.mixed:
        return score
    voices = tuple(replace(v, strip=None) for v in score.voices)
    return replace(score, voices=voices, sends=(), master=None, mastering=None)


def _check_chokes(score: Score, voice: Voice) -> None:
    names = {v.name: v for v in score.voices}
    if unknown := set(voice.chokes) - set(names):
        raise ScoreError(f"{score.id}: {voice.name} chokes unknown voices {sorted(unknown)}")
    if clipped := [name for name in voice.chokes if names[name].clips]:
        raise ScoreError(
            f"{score.id}: {voice.name} chokes {clipped[0]}, but a clip plays as it is (REQ-TRK-02)"
        )


# --- excerpts (REQ-TRK-03) ---------------------------------------------------------------


def _excerpt_file(raw: dict[str, Any]) -> Score:
    """An excerpt's score file: its own id, title, "Hear:" and project, and the
    bars of the track it plays."""
    if unknown := set(raw) - EXCERPT_KEYS:
        shown = ", ".join(sorted(unknown))
        raise ScoreError(f"an excerpt takes its music from its track, so it can't set {shown}")
    found = raw["excerpt"]
    if not isinstance(found, dict) or "of" not in found or "id" not in raw:
        raise ScoreError('an excerpt needs an id, and excerpt = { of = "<id>", bars = [a, b] }')
    first, last = _bar_pair(found.get("bars"), f"{raw['id']}: the excerpt")
    return excerpt(
        load(str(found["of"])),
        first,
        last,
        id=str(raw["id"]),
        title=str(raw.get("title", "")),
        hear=str(raw.get("hear", "")),
        project=str(raw.get("project", "")),
    )


def excerpt(
    track: Score,
    first: int,
    last: int,
    *,
    id: str,
    title: str = "",
    hear: str = "",
    project: str = "",
) -> Score:
    """Bars ``first`` to ``last`` of a track as a score of their own. The track's
    patterns run on through the bars before, so each plays what the track
    plays there, and a clip already playing at ``first`` is cued again from
    the bar it has reached. Cues and automation inside the bars come along,
    counted from the excerpt's first bar (REQ-TRK-07, REQ-MIX-03)."""
    if track.excerpt is not None:
        raise ScoreError(f"{id}: an excerpt is of a whole track, and {track.id} is an excerpt")
    if not 1 <= first <= last <= track.bars:
        raise ScoreError(f"{id}: bars {first} to {last} aren't all in {track.id}'s {track.bars}")
    lead = first - 1
    sections = tuple(
        replace(s, first=max(s.first, first) - lead, last=min(s.last, last) - lead)
        for s in track.sections
        if s.last >= first and s.first <= last
    )
    voices = {v.name: _within(v, first, last) for v in track.voices}
    for play in (p for p in plays(track) if p.bar < first < p.bar + p.bars):
        voice = voices[play.voice]
        if voice.clips:
            clip = voice.clips[play.clip]
            reached = clip.first + first - play.bar
            carried = Clip(f"{clip.name} from bar {reached}", reached, clip.last)
            voices[play.voice] = replace(voice, clips=(*voice.clips, carried))
            name = carried.name
        else:
            line = _phrase_from(voice.phrases[play.clip], first - play.bar + 1)
            voices[play.voice] = replace(voice, phrases=(*voice.phrases, line))
            name = line.name
        sections = (_recue(sections[0], play.voice, name), *sections[1:])
    return replace(
        track,
        id=id,
        title=title,
        hear=hear,
        project=project or track.project,
        bars=last - first + 1,
        voices=tuple(_cued_only(voices[v.name], sections) for v in track.voices),
        sections=sections,
        lead_bars=lead,
        excerpt=Excerpt(track.id, first, last),
        sends=tuple(_send_within(s, first, last) for s in track.sends),
        master=mix.cut(track.master, first, last),
        # An excerpt sounds as it does in the master, but the loudness is the
        # whole track's to reach (REQ-MST-05).
        mastering=track.mastering and replace(track.mastering, loudness=None),
    )


def _send_within(send: Send, first: int, last: int) -> Send:
    return replace(send, strip=mix.cut(send.strip, first, last) or send.strip)


def _within(voice: Voice, first: int, last: int) -> Voice:
    """A voice's cues and automation in bars ``first`` to ``last``, counted from
    the first of them."""
    lead = first - 1
    cues = tuple((bar - lead, clip) for bar, clip in voice.cues if first <= bar <= last)
    return replace(voice, cues=cues, strip=mix.cut(voice.strip, first, last))


def _recue(section: Section, voice: str, clip: str) -> Section:
    """The section with ``voice`` cueing ``clip``."""
    play = tuple(f"{voice}{CUE}{clip}" if e.partition(CUE)[0] == voice else e for e in section.play)
    return replace(section, play=play)


def _phrase_from(phrase: Phrase, bar: int) -> Phrase:
    """A phrase from its ``bar``-th bar on: where an excerpt picks it up
    (REQ-TRK-08). A note slid into on that bar's first step starts afresh
    there, on the syllable it was gliding on (REQ-BEN-19)."""
    skip = (bar - 1) * STEPS

    def cut(row: str) -> str:
        return " ".join(row.split()[skip:])

    syllables = phrase.syllables[skip:]
    if syllables and syllables[0] == HOLD and cells(phrase.grid, hold=True)[skip] in VELOCITY:
        before = [s for s in phrase.syllables[:skip] if s != HOLD]
        syllables = (before[-1] if before else HOLD, *syllables[1:])
    return Phrase(
        f"{phrase.name} from bar {bar}",
        _bars_text(bars_of(phrase.grid)[bar - 1 :]),
        phrase.notes[skip:],
        cut(phrase.accents),
        cut(phrase.slides),
        syllables,
    )


def _cued_only(voice: Voice, sections: tuple[Section, ...]) -> Voice:
    """A clip voice with only the clips its sections cue, in the order they are
    first cued, so clips the excerpt doesn't play are neither cut nor hashed.
    One that cues none keeps its first clip: it stays a clip voice, and rests.
    A phrase voice keeps its first phrase, which its level is measured on,
    and then the phrases it cues (REQ-TRK-08)."""
    if not cueable(voice):
        return voice
    marks = [(s.first, name) for s in sections if (name := s.cue(voice.name))]
    cued = dict.fromkeys(name for _, name in sorted([*marks, *voice.cues]))
    if voice.phrases:
        lines = {line.name: line for line in voice.phrases}
        kept = dict.fromkeys([voice.phrases[0].name, *cued])
        return replace(voice, phrases=tuple(lines[name] for name in kept))
    clips = {clip.name: clip for clip in voice.clips}
    return replace(voice, clips=tuple(clips[name] for name in cued) or voice.clips[:1])


def load_text(text: str) -> Score:
    try:
        return parse(tomllib.loads(text))
    except tomllib.TOMLDecodeError as exc:
        raise ScoreError(str(exc)) from exc


def available() -> list[str]:
    """The benchmarks of the projects that are on (spec/components/projects.md)."""
    return projects.current().available()


def _found(benchmark_id: str) -> projects.Found:
    try:
        return projects.current().score(benchmark_id)
    except projects.ProjectError as exc:
        raise ScoreError(str(exc)) from exc


def source(benchmark_id: str) -> str:
    """The score file's text, as written."""
    return _found(benchmark_id).text


def load(benchmark_id: str) -> Score:
    """A score from its project's folder. One that leaves out its project is in
    its folder's; one that names another is refused (REQ-PRJ-01)."""
    found = _found(benchmark_id)
    loaded = load_text(found.text)
    if not loaded.project:
        return replace(loaded, project=found.project.name)
    if loaded.project != found.project.name:
        raise ScoreError(
            f"{benchmark_id} says it is in project {loaded.project!r}, but its folder "
            f"{found.project.folder} is {found.project.name!r}: change one (REQ-PRJ-01)"
        )
    return loaded


# --- events ---------------------------------------------------------------------------


def swung_time(step: int, step_s: float, swing: float) -> float:
    """Every odd sixteenth lands ``swing`` of the way through its 8th note."""
    pair, offbeat = divmod(step, 2)
    return pair * 2 * step_s + (2 * step_s * swing if offbeat else 0.0)


def feel_shares(feel: tuple[float, ...]) -> list[float]:
    """Where each pulse of a beat starts, as a share of the beat: [0, 0.41, 0.72]."""
    total = sum(feel)
    return [sum(feel[:pulse]) / total for pulse in range(PULSES)]


def triplet_time(step: int, beat_s: float, feel: tuple[float, ...]) -> float:
    """A triplet step's time: its beat, plus its pulse's place in the feel (REQ-BEN-13)."""
    beat, pulse = divmod(step, PULSES)
    return (beat + feel_shares(feel)[pulse]) * beat_s


def step_time(score: Score, voice: Voice, step: int) -> float:
    if voice.triplets:
        return triplet_time(step, score.beat_s, score.feel)
    return swung_time(step, score.step_s, score.swing)


def _hits(voice: Voice, bars: int) -> Iterator[tuple[int, float, int]]:
    """(global step, velocity from the symbol, slice) before velocity rules."""
    total = bars * voice.steps
    if voice.pulse:
        yield from ((step, VELOCITY["x"], 0) for step in range(0, total, voice.pulse))
    elif voice.slices:
        repeats = total // 2 // len(voice.slices) + 1  # one slice per 8th note
        for n, number in enumerate(voice.slices * repeats):
            if n * 2 < total:
                yield n * 2, VELOCITY["x"], number
    else:
        symbols = cells(voice.grid)
        for step in range(total):
            symbol = symbols[step % len(symbols)]  # a pattern of one bar or several (REQ-BEN-17)
            if symbol != ".":
                yield step, VELOCITY[symbol], 0


def _velocity(voice: Voice, n: int, step: int, base: float, rng: random.Random) -> float:
    velocity = voice.velocities[n % len(voice.velocities)] if voice.velocities else base
    ramp = voice.ramp
    if ramp:
        bar, position = divmod(step, voice.steps)
        first = voice.steps - ramp.steps
        if (bar + 1) % ramp.every_bars == 0 and position >= first:
            fraction = (position - first) / max(ramp.steps - 1, 1)
            velocity = ramp.start + (ramp.end - ramp.start) * fraction
    if voice.humanise:
        velocity *= 1 + rng.uniform(-voice.humanise, voice.humanise)
    return round(min(max(velocity, 0.0), 1.0), 4)


def _melodic(score: Score, voice: Voice) -> list[Event]:
    """303 rules: a slid note holds for the whole step and, if the next step
    plays, ties into it so that note glides instead of retriggering. A note
    followed by "-" steps is held through them (a pad, BM-SC-01). Steps count
    from the start of an excerpt's lead (REQ-TRK-03). A sung note takes its
    syllable, and a note slid into keeps the one it glides from (REQ-BEN-19)."""
    gate = cells(voice.grid, hold=True)
    length = len(gate)  # one bar or several (REQ-BEN-17)
    accents = voice.accents.split() or ["."] * length
    slides = voice.slides.split() or ["."] * length
    syllables = voice.syllables or (HOLD,) * length
    total = (score.lead_bars + score.bars) * STEPS
    found = []
    sung = ""
    for step in range(total):
        at = step % length
        if gate[at] in (".", HOLD):
            continue
        held = 0  # steps the note is held for after its own, by "-"
        while step + held + 1 < total and gate[(step + held + 1) % length] == HOLD:
            held += 1
        slide = slides[at] == "S" and not held
        following = step + 1 < total and gate[(at + 1) % length] not in (".", HOLD)
        steps = held + 1 if held else (1.0 if slide else NOTE_LENGTH)
        sung = sung if syllables[at] == HOLD else syllables[at]
        found.append(
            Event(
                voice.name,
                step,
                swung_time(step, score.step_s, score.swing),
                1.0,
                pitch=midi(voice.notes[at]),
                accent=accents[at] == "X",
                tie=slide and following,
                length_s=steps * score.step_s,
                syllable=sung,
            )
        )
    return found


def sung_line(voice: Voice, phrase: Phrase) -> Voice:
    """A phrase voice singing one phrase, as a melodic voice (REQ-TRK-08)."""
    return replace(
        voice,
        grid=phrase.grid,
        notes=phrase.notes,
        accents=phrase.accents,
        slides=phrase.slides,
        syllables=phrase.syllables,
        phrases=(),
        cues=(),
    )


def _phrase_events(score: Score, voice: Voice) -> list[Event]:
    """A phrase voice's notes: each phrase from the bar it is cued on, for the
    bars it plays (REQ-TRK-08)."""
    found = []
    for play in (p for p in plays(score) if p.voice == voice.name):
        line = sung_line(voice, voice.phrases[play.clip])
        pattern = replace(score, bars=play.bars, lead_bars=0, sections=())
        offset = (play.bar - 1) * STEPS
        found += [
            replace(e, step=e.step + offset, time_s=step_time(score, line, e.step + offset))
            for e in _melodic(pattern, line)
        ]
    return found


def first_note(score: Score, voice: Voice) -> Event:
    """The first note of a melodic voice's pattern, as the pattern plays it from
    bar 1, or of a phrase voice's first phrase (REQ-TRK-08): its level is
    measured on it (REQ-BEN-09), so a track and its excerpts match their
    voices' levels on the same note."""
    line = sung_line(voice, voice.phrases[0]) if voice.phrases else voice
    pattern = replace(score, bars=line.length // STEPS, lead_bars=0, sections=())
    return _melodic(pattern, line)[0]


def _beats(score: Score, index: int, voice: Voice) -> list[Event]:
    """A drum voice's hits from the start of an excerpt's lead. Every hit takes
    its velocity, so velocity rules and humanising keep their place."""
    rng = random.Random(score.seed * 1000 + index)  # noqa: S311 - musical, not crypto
    found = []
    for n, (step, base, number) in enumerate(_hits(voice, score.lead_bars + score.bars)):
        velocity = _velocity(voice, n, step, base, rng)
        found.append(Event(voice.name, step, step_time(score, voice, step), velocity, number))
    return found


def _in_place(score: Score, voice: Voice, found: list[Event]) -> list[Event]:
    """A voice's events from the score's own bar 1 on (REQ-TRK-03), in the bars
    of the sections that list it (REQ-TRK-01)."""
    if not score.lead_bars and not score.sections:
        return found
    lead = score.lead_bars * voice.steps
    out = []
    for event in found:
        step = event.step - lead
        if step >= 0 and _listed(score, voice, step // voice.steps + 1):
            out.append(replace(event, step=step, time_s=step_time(score, voice, step)))
    return _untied(out)


def _untied(found: list[Event]) -> list[Event]:
    """A note that would slide into one a section leaves out ends instead."""
    steps = {e.step for e in found}
    return [replace(e, tie=False) if e.tie and e.step + 1 not in steps else e for e in found]


def _listed(score: Score, voice: Voice, bar: int) -> bool:
    if not score.sections:
        return True
    section = next(s for s in score.sections if s.first <= bar <= s.last)
    return section.cue(voice.name) is not None


def plays(score: Score) -> list[Play]:
    """Every cue of every clip or phrase voice, in order (REQ-TRK-02, REQ-TRK-08)."""
    return [play for voice in score.voices if cueable(voice) for play in _cues(score, voice)]


def _starts(score: Score, voice: Voice) -> dict[int, int]:
    """Bar -> the clip or phrase cued there: by a section, or by the voice
    itself (REQ-TRK-07)."""
    index = {clip.name: n for n, clip in enumerate(cueable(voice))}
    found = {s.first: index[cue] for s in score.sections if (cue := s.cue(voice.name))}
    found.update((bar, index[clip]) for bar, clip in voice.cues)
    return found


def _cues(score: Score, voice: Voice) -> list[Play]:
    """A clip or phrase plays from its cue until its last bar, another cue, a
    section that leaves the voice out, or the end of the score."""
    starts = _starts(score, voice)
    found: list[Play] = []
    playing: Play | None = None
    for bar in sorted({s.first for s in score.sections} | set(starts)):
        section = _section_at(score, bar)
        listed = section.cue(voice.name)
        if playing and (bar in starts or listed is None or playing.bar + playing.bars <= bar):
            found.append(replace(playing, bars=min(playing.bars, bar - playing.bar)))
            playing = None
        if bar in starts:
            playing = Play(voice.name, starts[bar], bar, cueable(voice)[starts[bar]].bars)
        elif listed == "" and playing is None and not _cued_in(voice, section):
            example = f"{voice.name}{CUE}{cueable(voice)[0].name}"
            raise ScoreError(
                f"{score.id}: section {section.name!r} lets {voice.name} carry on, but none "
                f"of its {_kind_of(voice)} is playing there; cue one, like {example}"
            )
    if playing:
        found.append(replace(playing, bars=min(playing.bars, score.bars + 1 - playing.bar)))
    return found


def _cued_in(voice: Voice, section: Section) -> bool:
    """True when one of the voice's own cues falls inside the section."""
    return any(section.first <= bar <= section.last for bar, _ in voice.cues)


def _clip_events(score: Score) -> list[Event]:
    clipped = {v.name for v in score.voices if v.clips}
    return [
        Event(
            p.voice,
            (p.bar - 1) * STEPS,
            (p.bar - 1) * score.bar_s,
            1.0,
            length_s=p.bars * score.bar_s,
            clip=p.clip + 1,
        )
        for p in plays(score)
        if p.voice in clipped
    ]


def events(score: Score) -> list[Event]:
    found: list[Event] = []
    for index, voice in enumerate(score.voices):
        if voice.clips:
            continue
        if voice.phrases:
            found += _phrase_events(score, voice)
            continue
        own = _melodic(score, voice) if voice.melodic else _beats(score, index, voice)
        found += _in_place(score, voice, own)
    found += _clip_events(score)
    found.sort(key=lambda e: (e.time_s, e.voice))
    return found


def bar_one(score: Score, voice: Voice) -> str:
    """Bar 1 of a voice in grid notation, for checking against the spec."""
    hits = {e.step: e for e in events(score) if e.voice == voice.name and e.step < voice.steps}
    symbols = []
    for step in range(voice.steps):
        hit = hits.get(step)
        if hit is None:
            symbols.append(".")
        elif voice.grid:
            symbols.append(cells(voice.grid)[step])
        else:
            symbols.append("x")
    return " ".join(symbols)


# --- variants (REQ-BEN-07) -------------------------------------------------------------


def standard_variants(score: Score) -> list[Variant]:
    """Equal takes, none of them "main" (REQ-BEN-07). No take repeats another:
    a score whose every voice is a synth already has no synth-kit take, and
    nor does one with a break or clips, which no synth can play (REQ-TRK-02)."""
    supercollider = Variant("supercollider", "in SuperCollider", engine="supercollider")
    if score.supercollider_only:  # it always renders there (REQ-BEN-10, REQ-BEN-12)
        return [supercollider]
    found = [Variant("renoise", "in Renoise", engine="renoise"), supercollider]
    sampled = any(not v.sound.synth for v in score.voices)
    if sampled and not any(v.slices or v.clips for v in score.voices):
        found.append(
            Variant("synth-kit", "every part a SuperCollider synth", every_voice_synth=True)
        )
    return found


def all_variants(score: Score) -> list[Variant]:
    standard = standard_variants(score)
    names = {v.name for v in standard}
    for declared in score.variants:
        if declared.name in names:
            raise ScoreError(f"{score.id}: variant {declared.name} is a standard one")
    return [*standard, *score.variants]


def variant_of(score: Score, name: str) -> tuple[Score, Variant]:
    """The score as this variant makes it, and the variant (for its engine)."""
    found = next((v for v in all_variants(score) if v.name == name), None)
    if found is None:
        names = ", ".join(v.name for v in all_variants(score))
        raise ScoreError(f"{score.id} has no variant {name!r} (have: {names})")
    sounds, gains, params = dict(found.sounds), dict(found.gains), dict(found.params)
    grids = dict(found.grids)
    voices = []
    for voice in score.voices:
        sound = sounds.get(voice.name, voice.sound)
        if found.every_voice_synth and not sound.synth:  # a pinned sound gives way too
            sound = replace(sound, synth="auto", hash="", why="")
        changed = _params({**dict(voice.params), **dict(params.get(voice.name, ()))})
        voices.append(
            replace(
                voice,
                sound=sound,
                grid=grids.get(voice.name, voice.grid),
                gain_db=gains.get(voice.name, voice.gain_db),
                params=changed,
            )
        )
    sidechain = _changed_sidechain(score.sidechain, found)
    feel = found.feel or score.feel
    changed_score = replace(
        score, voices=tuple(voices), variant=found.name, sidechain=sidechain, feel=feel
    )
    return changed_score, found
