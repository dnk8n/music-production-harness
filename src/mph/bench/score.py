"""Benchmark scores as data (spec/components/benchmarks.md, REQ-BEN-04).

A score is a TOML file: tempo, swing, bars, and one table per voice. Each
voice has a grid (the same notation as the spec) of 16 sixteenths or 12
eighth-note triplets (REQ-BEN-13), or a ``pulse`` that repeats every N
sixteenths across bar lines (polyrhythm), or a list of break ``slices``,
or a break's ``chop``: a slice on any sixteenth, with ``pitch``, ``reverse``
and ``roll`` rows that say how each plays (REQ-BEN-27). Velocity rules
(alternation, ramps, seeded humanisation) are optional. A melodic voice
(BM-BASS-01) has 16 ``notes`` with a ``gate`` grid, plus optional
``accent`` and ``slide`` rows and synth ``params``. ``swing`` moves
sixteenths, and ``feel`` places triplets within their beat. ``events`` turns
a score into hits at exact sample positions, so rendering and measuring both
start from the same list. A voice's sound is a catalogue search, a synth, or
one catalogue sound pinned by its hash with the reason it was picked
(REQ-BEN-16). A melodic voice plays a synth, or a pinned recording of one note
as an instrument (REQ-BEN-25).

A track (spec/components/tracks.md) adds sections that say which voices play
in which bars (REQ-TRK-01), clip voices that play whole bars of a recording,
cued by the sections or by the voice's own ``cues`` (REQ-TRK-02, REQ-TRK-07),
phrase voices whose written lines are cued the same way (REQ-TRK-08),
excerpts: a block of a track's bars as a score of its own (REQ-TRK-03), and a
sample rate of its own (REQ-TRK-06).

Rows can hold several bars, split by ``|`` (REQ-BEN-17), a melodic voice can
play a chord shape on every note (REQ-BEN-18), and a ``syllables`` row makes
it sing (REQ-BEN-19). Its ``knobs`` turn its synth's controls while it plays,
as lanes over the bars (REQ-BEN-24). A score can mix its voices through strips,
sends and automation (spec/components/mix.md, ``mix.py``).

A voice can play like a person (REQ-BEN-20): ghost, maybe, double-tapped and
fumbled notes in its grid, and chances to miss, double or fumble any note and
to nudge every one. Each roll is drawn from the score's seed, the voice's name
and the note's place in its track, so a take repeats (REQ-AUD-05) and an
excerpt plays what its track plays.

A declared variant can change a benchmark's tempo, chop its break, and give a
score without a mix one of its own; ``like`` starts it from another declared
variant (REQ-BEN-07).
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
import re
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import Any, TypeGuard

from mph.bench import mix, projects
from mph.bench.mix import Lane, MixError, Send, Strip
from mph.renoise import surge

STEPS = 16  # sixteenths in a bar: the usual grid
TRIPLETS = 12  # eighth-note triplets in a bar: a triplet grid (REQ-BEN-13)
BEATS = 4  # beats in a bar
PULSES = TRIPLETS // BEATS  # triplet pulses in a beat
GHOST, MAYBE, TWICE, FUMBLED = "g", "?", "d", "f"  # notes a player adds (REQ-BEN-20)
VELOCITY = {"X": 1.0, "x": 0.8, "o": 0.8, GHOST: 0.45, MAYBE: 0.8, TWICE: 0.8, FUMBLED: 0.8}
SECOND_STRIKE = 0.6  # a double tap's second strike, against the first (REQ-BEN-20)
FUMBLE_VELOCITY = 0.7  # a fumbled note, against the note as written
FUMBLE_MS = (10.0, 30.0)  # how late a fumble lands
SURE_FUMBLE_MS = 20.0  # with chance off, a fumble lands in the middle of FUMBLE_MS
MAX_NUDGE_MS = 10.0
SURE_MAYBE = 0.5  # the share of its bars a maybe note plays in, unless the voice says
GAP_S = 0.025  # a voice's strikes are this far apart at least, or a 64th note if longer
SIXTY_FOURTHS = 16  # 64th notes in a beat
CHANCES = ("drop", "double", "fumble", "nudge_ms", "maybe")  # a voice's chances (REQ-BEN-20)
STRAIGHT = 0.5
EVEN: tuple[float, ...] = (1.0, 1.0, 1.0)  # a feel with equal thirds
NOTE_LENGTH = 0.5  # of a step, for notes that don't slide
PITCH_CLASS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
DEFAULT_TAIL_S = 1.0
LEGACY_MAIN = "main"  # the variant of renders from before takes were equal
ENGINE_NAMES = ("renoise", "supercollider")
STANDARD_TAKES = ("renoise", "supercollider", "synth-kit")  # REQ-BEN-07
# What a score says of the recording it pins, which is true of no other one (REQ-BEN-16).
PINNED_KEYS = ("from", "start", "end", "root", "cents", "chord", "bpm", "cuts")
SOUND_KEYS = ("role", "words", "synth", "pick", "hash", "why", *PINNED_KEYS)
# Where a pinned sound came from, as a source and its id there: "freesound 331047".
SOURCE = re.compile(r"[a-z]+ [A-Za-z0-9][A-Za-z0-9._/-]*")
MAX_CENTS = 100.0  # how far a recording's note may be from the note it is nearest to
KNOB_DIGITS = 4  # significant digits of a knob's value as a note starts (REQ-BEN-24)
HASH = re.compile(r"[0-9a-f]{64}")  # a catalogue sound's content hash (BLAKE2b-256)
CUE = ":"  # in a section's play list, "source:train" cues the clip "train" (REQ-TRK-02)
EXCERPT_KEYS = frozenset({"id", "title", "hear", "project", "excerpt"})  # REQ-TRK-03
BAR = "|"  # between the bars of a row that holds several (REQ-BEN-17)
MAX_CHORD = 8  # notes in one chord shape (REQ-BEN-18)
# A master's stages before the limiter, each with the range it may ask for and how that is
# said: the low end summed to mono, and how much each of the others takes off (REQ-MST-09, 10).
STAGES: dict[str, tuple[float, float, str]] = {
    "mono_below": (20.0, 300.0, "the frequency its low end is mono under, from 20 to 300 Hz"),
    "warmth": (0.0, 6.0, "what its curve takes off the highest peaks, from 0 to 6 dB"),
    "glue": (0.0, 6.0, "what its compressor takes off the loudest part, from 0 to 6 dB"),
    "clipper": (0.0, 6.0, "what its clipper may take off a peak, from 0 to 6 dB"),
}
# Renoise's Bus Compressor, as its knobs read (Renoise 3.5.4 on Dean's Mac, 2026-12-23), by
# the score's word for each: from, to, and what it has unless set.
COMPRESSOR: dict[str, tuple[float, float, float | None]] = {
    "threshold": (-60.0, 0.0, None),  # dB
    "ratio": (1.0, 20.0, 2.0),
    "attack_ms": (0.1, 1000.0, 30.0),
    "release_ms": (1.0, 2000.0, 250.0),
    "makeup": (0.0, 30.0, 0.0),  # dB
}
VARIANT_MASTERING_KEYS = (  # a variant's own master's
    *("maximizer", "loudness", "true_peak", "mono_below", "compressor"),
)
MASTERING_KEYS = (*VARIANT_MASTERING_KEYS, "settle", "warmth", "glue", "clipper")
# in [master], besides its strip (REQ-MST-01, 05, 06, 08 to 10)
BOOST_DB = (0.0, 18.0)  # what Renoise 3.5.4's Maximizer shows (renoise-check, 2026-12-12)
CEILING_DB = (-6.0, 0.0)  # it goes to +3 dB, which would clip
LOUDNESS_LUFS = (-40.0, 0.0)
TRUE_PEAK_DBTP = (-6.0, 0.0)  # a master's true-peak limit (REQ-MST-05)
CHORD_RANGE = (-24, 36)  # semitones from the note
RATES = (44100, 48000, 88200, 96000, 176400, 192000)  # a track's own rate (REQ-TRK-06)
ONSETS = ("", "h", "y", "w", "l", "m", "n", "d", "b")  # a syllable's consonant (REQ-BEN-19)
VOWELS = ("a", "e", "i", "o", "u")
HUM = "m"  # a syllable of its own: a hum
SYLLABLE = re.compile(rf"[{''.join(ONSETS)}]?[{''.join(VOWELS)}]|{HUM}")
PHRASE_ROWS = frozenset({"gate", "notes", "accent", "slide", "syllables"})  # REQ-TRK-08
CHOP_ROWS = ("chop", "pitch", "reverse", "roll", "soft")  # a chopped break's rows (REQ-BEN-27)
CHOP_SLICES = 8  # the slices of a break's first bar a chop picks from
MAX_CUTS = 16  # or the pieces a score cuts from a recording itself, at most
MAX_SHIFT = 12  # semitones a chopped slice is pitched up or down, at most
REVERSED = "R"  # in a reverse row: the slice plays backwards
MAX_SOFT_DB = 24  # how much quieter a chopped slice is struck, at most
ROLLS = (2, 3, 4)  # strikes a roll gives its sixteenth
LIKE = "like"  # a declared variant that starts from another's changes (REQ-BEN-07)
WHOLE = "whole"  # a declared variant that is a score of its own (REQ-BEN-07)
SHARED = (  # what it has from the benchmark's score, unless it says otherwise
    *("id", "title", "project", "hear", "bpm", "bars", "seed", "tail_s"),
    *("styles", "tags", "key"),  # what its parts carry (REQ-PRT-03)
)
TEMPOS = (20.0, 400.0)  # a variant's own tempo, in BPM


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
    source: str = ""  # where a pinned sound came from, to fetch it: "freesound 331047"
    start: float = 0.0  # seconds into the recording that a pinned sound starts from
    end: float = 0.0  # and where a note on it ends at the latest (0: wherever it ends)
    root: str = ""  # the note a recording sounds at, for a melodic voice (REQ-BEN-25)
    cents: float = 0.0  # and how far above that note it is
    chord: tuple[int, ...] = ()  # the notes it holds, in semitones from its root, if several
    bpm: float = 0.0  # a pinned break's own tempo, where the catalogue hasn't measured it
    cuts: tuple[tuple[float, float], ...] = ()  # where a chop cuts it, in seconds (REQ-BEN-27)


def recorded(sound: Sound) -> dict[str, Any]:
    """A sound as score hashes and reports record it. ``why`` and where it came
    from are for people and for fetching it, and what a sound doesn't use is
    left out, so renders and the requests passed takes keep (REQ-BEN-15) stay
    put: a sound with no hash is recorded as before hashes could be pinned."""
    found = asdict(sound)
    found.pop("why")
    found.pop("source")
    if not sound.hash:
        found.pop("hash")
    for key in ("start", "end", "root", "cents", "chord", "bpm", "cuts"):
        if not found[key]:
            found.pop(key)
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
    gain_db: float = 0.0  # the Renoise take's fader on it, after its level is matched


@dataclass(frozen=True, slots=True)
class Chop:
    """A break chopped on sixteenths (REQ-BEN-27): the slice that starts on each
    step, and how each one plays. Each is a row of 16 steps a bar, bars split
    by "|", repeating from bar 1 as a pattern does (REQ-BEN-17)."""

    slices: str  # 1 to 8 where a slice starts, "." where none does
    pitch: str = ""  # semitones each is played up or down ("+3", "-5"), "." for none
    reverse: str = ""  # REVERSED where one plays backwards
    roll: str = ""  # 2 to 4 where one is struck that many times in its sixteenth
    soft: str = ""  # how many dB quieter each is struck, "." for none

    def at(self, row: str, step: int) -> str:
        """A row's symbol on a step of the track, "." for a row the chop hasn't."""
        symbols = [s for bar in bars_of(row) for s in bar] if row else []
        return symbols[step % len(symbols)] if symbols else "."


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
    drop: float = 0.0  # the chance a note is missed (REQ-BEN-20)
    double: float = 0.0  # the chance a note is double-tapped
    fumble: float = 0.0  # the chance a note is fumbled: late and soft
    nudge_ms: float = 0.0  # every note moves up to this early or late
    maybe: float = SURE_MAYBE  # the share of its bars a maybe note plays in
    knobs: tuple[Lane, ...] = ()  # its synth's controls as they turn over the bars (REQ-BEN-24)
    chop: Chop | None = None  # a break chopped on sixteenths (REQ-BEN-27)

    @property
    def melodic(self) -> bool:
        return bool(self.notes or self.phrases)

    @property
    def chopped(self) -> bool:
        """True when it plays a break's slices: eight to a bar, or chopped (REQ-BEN-27)."""
        return bool(self.slices or self.chop)

    @property
    def last_slice(self) -> int:
        """The highest numbered of a break's slices it plays, 0 for none."""
        chopped = [s for bar in bars_of(self.chop.slices) for s in bar] if self.chop else []
        return max((*self.slices, *(int(s) for s in chopped if s != ".")), default=0)

    @property
    def sings(self) -> bool:
        """True when its notes carry syllables (REQ-BEN-19): it's a vocal line."""
        return bool(self.syllables) or any(p.syllables for p in self.phrases)

    @property
    def by_chance(self) -> bool:
        """True when chance decides some of its notes (REQ-BEN-20): a chance of
        its own, or maybe or fumbled notes in its grid."""
        rolled = {MAYBE, FUMBLED} & set(self.grid.split())
        return bool(self.drop or self.double or self.fumble or self.nudge_ms or rolled)

    @property
    def performed(self) -> bool:
        """True when its notes aren't simply the grid's: chance, or double taps."""
        return self.by_chance or TWICE in self.grid.split()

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
    pumps: bool = True  # to be heard as pumping; False: only to make room for the trigger

    @property
    def active(self) -> bool:
        return self.depth_db > 0


@dataclass(frozen=True, slots=True)
class Compressor:
    """Renoise's Bus Compressor on the master track, before the Maximizer (REQ-MST-01)."""

    threshold: float  # dB
    ratio: float
    attack_ms: float
    release_ms: float
    makeup: float  # dB


@dataclass(frozen=True, slots=True)
class Mastering:
    """Renoise's Maximizer, last on the master track (REQ-MST-01), the
    integrated loudness it is set to reach (REQ-MST-05), and the stages that
    share its work: mph's own, for a SuperCollider take (REQ-MST-09,
    REQ-MST-10), and Renoise's Bus Compressor, for a Renoise one."""

    boost: float  # dB into the Maximizer, set from measurement
    ceiling: float  # dB it holds sample peaks under
    loudness: float | None = None  # LUFS; None: unchecked, as in an excerpt
    true_peak: float | None = None  # dBTP the delivery holds; None: -1 (REQ-MST-05)
    settle: bool = False  # mph's limiter stops short where it saturates (REQ-MST-08)
    mono_below: float = 0.0  # Hz the low end is mono under, in either engine
    warmth: float = 0.0  # dB, as are the next two: what each takes off before the limiter
    glue: float = 0.0
    clipper: float = 0.0
    compressor: Compressor | None = None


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
    chances: tuple[tuple[str, Params], ...] = ()  # voice -> its chances changed (REQ-BEN-20)
    seed: int | None = None  # the score's seed replaced: another roll
    chance: bool | None = None  # False plays every note as written, in its place
    mastering: Mastering | None = None  # the score's master replaced (REQ-MST-06)
    chops: tuple[tuple[str, Chop], ...] = ()  # voice -> its break chopped (REQ-BEN-27)
    bpm: float | None = None  # the benchmark's tempo replaced
    sends: tuple[Send, ...] = ()  # a mix of its own, for a score without one
    strips: tuple[tuple[str, Strip], ...] = ()  # voice -> its strip in that mix
    throws: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()  # voice -> (send, row)
    whole: Score | None = None  # written out whole: all it plays, none of it the score's

    @property
    def as_scored(self) -> bool:
        """True when every voice plays the score's own sounds, levels, controls
        and timing. A sidechain change doesn't count: it changes what happens
        to the voices afterwards, not what they play, and nor does a mix."""
        changed = self.sounds or self.gains or self.params or self.every_voice_synth
        rolled = self.chances or self.seed is not None or self.chance is not None
        timed = self.grids or self.feel or self.chops or self.bpm is not None
        return not (changed or timed or rolled)

    @property
    def mixes(self) -> bool:
        """True when it gives the score a mix of its own."""
        return bool(self.sends or self.strips or self.throws)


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
    chance: bool = True  # False plays every note as written, in its place (REQ-BEN-20)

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
        Renoise builds an arranged track's melodic parts and sidechain
        (REQ-BEN-07, REQ-REN-09, REQ-REN-11); a benchmark's wait for #30. Any
        score's mix is built in Renoise (REQ-MIX-04, REQ-REN-10), but none turns
        a synth's knobs, plays a tune on one recording, or has the effects, the
        width and the settings only SuperCollider moves so far (REQ-BEN-24,
        REQ-BEN-25, REQ-MIX-06, REQ-MIX-08)."""
        if self.beyond_renoise:
            return self.beyond_renoise
        if self.sections:
            return ""
        if self.melodic:
            return "a melodic part (glides and filter envelopes)"
        if self.sidechain:
            return "a sidechain"
        return ""

    @property
    def beyond_renoise(self) -> str:
        """What the score asks for that no Renoise song of mph's plays yet, or ""."""
        if any(v.knobs for v in self.voices):
            return "knobs that turn while a voice plays"
        if any(v.melodic and v.sound.root for v in self.voices):
            return "a recording played as an instrument"
        if kinds := [s.kind for s in self.sends if s.kind not in mix.RENOISE_KINDS]:
            return f"a {kinds[0]} in its mix"
        strips = [v.strip for v in self.voices] + [s.strip for s in self.sends] + [self.master]
        if any(strip.widens for strip in strips if strip):
            return "a strip's width in its mix"
        moved = {lane.target for strip in strips if strip for lane in strip.lanes}
        if any(s.lanes for s in self.sends) or moved & (set(mix.MOVABLE) - mix.RENOISE_MOVES):
            return "effect settings that move"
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
        and excerpts (REQ-TRK-01 to 03), a rate (REQ-TRK-06), chords, cues,
        a mix, chance (REQ-BEN-20) and a chopped break (REQ-BEN-27)."""
        shape = asdict(self)
        shape.pop("variants")  # other variants don't shape this render
        shape.pop("project")  # nor does the group it is listed in
        shape["voices"] = [_voice_shape(v) for v in self.voices]
        for send in (s for s in shape["sends"] if not s["lanes"]):
            send.pop("lanes")  # sends from before their settings moved keep their hashes
        strips = [*(v.get("strip") for v in shape["voices"]), shape["master"]]
        for strip in [*strips, *(s["strip"] for s in shape["sends"])]:
            if strip is not None and strip["width"] == mix.AS_IT_IS:
                strip.pop("width")  # and so do strips from before they had one
        if self.sidechain is not None and self.sidechain.pumps:
            shape["sidechain"].pop("pumps")  # and sidechains from before one that doesn't
        if self.mastering is not None:  # masters from before these keep their hashes
            for key in _unset(self.mastering):
                shape["mastering"].pop(key)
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
            "chance": self.chance,
        }
        for key in (k for k, empty in unused.items() if empty):
            shape.pop(key)
        payload = json.dumps({"score": shape, "extra": extra or {}}, sort_keys=True)
        return hashlib.blake2b(payload.encode(), digest_size=8).hexdigest()


def _unset(own: Mastering) -> list[str]:
    """What a master leaves out, of the settings that came after its first three."""
    later = {"true_peak": own.true_peak is None, "settle": not own.settle}
    later |= {key: not getattr(own, key) for key in STAGES}
    later["compressor"] = own.compressor is None
    return [key for key, empty in later.items() if empty]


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
        "drop": not voice.drop,
        "double": not voice.double,
        "fumble": not voice.fumble,
        "nudge_ms": not voice.nudge_ms,
        "maybe": voice.maybe == SURE_MAYBE,
        "knobs": not voice.knobs,
        "chop": voice.chop is None,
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


# slice, pitch, accent, syllable, knobs, and a chopped slice's shift and direction
Kind = tuple[int, int, bool, str, Params, int, bool]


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
    offset_s: float = 0.0  # how far chance moved it from its step (REQ-BEN-20)
    strike: int = 0  # 1 for a double tap's second strike
    fumbled: bool = False
    knobs: Params = ()  # where its voice's knobs stand as it starts (REQ-BEN-24)
    shift: int = 0  # semitones a chopped slice is played up or down (REQ-BEN-27)
    backwards: bool = False  # a chopped slice played from its end to its start

    @property
    def kind(self) -> Kind:
        """What makes two hits of a voice sound alike, for templates."""
        return (
            self.slice, self.pitch, self.accent, self.syllable, self.knobs, self.shift,
            self.backwards,
        )  # fmt: skip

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


def _params(raw: Mapping[str, Any], where: str = "params") -> Params:
    found = tuple(sorted((str(k), float(v)) for k, v in raw.items()))
    for name, value in found:
        if not math.isfinite(value):
            raise ScoreError(f"{where}: {name} needs a number, not {value:g}")
    return found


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
        source=str(raw.get("from", "")).strip(),
        start=float(raw.get("start", 0.0)),
        end=float(raw.get("end", 0.0)),
        root=str(raw.get("root", "")),
        cents=float(raw.get("cents", 0.0)),
        chord=_chord(where, raw["chord"]) if "chord" in raw else (),
        bpm=float(raw.get("bpm", 0.0)),
        cuts=_cuts(raw["cuts"], where) if "cuts" in raw else (),
    )
    if found.hash:
        return _pinned(found, where)
    about = (found.source, found.start, found.root, found.cents, found.chord, found.bpm)
    if any((*about, found.cuts)):
        raise ScoreError(
            f"{where}: from, start, root, cents, chord, bpm and cuts are about a sound pinned "
            "by hash"
        )
    return found


def _cuts(raw: object, where: str) -> tuple[tuple[float, float], ...]:
    """The pieces a chop cuts from a recording, each [start, end] in seconds, slice 1
    first and none over another (REQ-BEN-27): a sampler's pads, up to MAX_CUTS. A
    recording's one kick can be on several."""
    pairs = raw if isinstance(raw, list | tuple) else []
    if 1 <= len(pairs) <= MAX_CUTS and all(_is_piece(pair) for pair in pairs):
        found = tuple((float(start), float(end)) for start, end in pairs)
        edges = [0.0, *(edge for pair in sorted(set(found)) for edge in pair)]
        if edges == sorted(edges) and math.isfinite(edges[-1]):
            return found
    raise ScoreError(
        f"{where}: cuts are 1 to {MAX_CUTS} pieces of the recording, each [start, end] in "
        "seconds and none over another, though one can be listed again"
    )


def _is_piece(pair: object) -> bool:
    """True for a [start, end] with something between them."""
    match pair:
        case [start, end]:
            return _number(start) and _number(end) and start < end
    return False


def _sound_table(sound: Sound) -> dict[str, Any]:
    """A sound as a score writes it, for a variant to change part of."""
    found = {k: v for k, v in asdict(sound).items() if v or k not in ("chord", "cuts")}
    found.pop("source")
    return {**found, "from": sound.source}


def changed_sound(own: Mapping[str, Any], change: Mapping[str, Any]) -> dict[str, Any]:
    """A voice's sound table as a variant changes it. What the score says of the
    recording it pins goes when the variant plays something else (REQ-BEN-16)."""
    pinned = own.get("hash", "")
    same = change.get("hash", pinned) == pinned
    return {**{k: v for k, v in own.items() if same or k not in PINNED_KEYS}, **change}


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
    _check_recording(found, where)
    return found


def _check_recording(found: Sound, where: str) -> None:
    """What a pinned sound says about its recording: where it came from, where
    in it to start, and the note it sounds at (REQ-BEN-16, REQ-BEN-25)."""
    if found.source and not SOURCE.fullmatch(found.source):
        raise ScoreError(
            f"{where}: from says where the sound came from as a source and its id there, "
            f'like "freesound 331047", not {found.source!r}'
        )
    timed = min(found.start, found.bpm) >= 0 and math.isfinite(found.start + found.bpm)
    if not timed or not abs(found.cents) <= MAX_CENTS:
        raise ScoreError(
            f"{where}: start is seconds from 0 into the recording, bpm is a break's own tempo, "
            f"and cents is how far it is above its root, up to {MAX_CENTS:g} either way"
        )
    if found.end and not found.start < found.end < math.inf:
        raise ScoreError(f"{where}: end is where a note on the recording ends, after its start")
    if found.root:
        midi(found.root)
    elif found.cents or found.chord:
        raise ScoreError(f"{where}: cents and chord are counted from a recording's root: give one")
    elif found.end:
        raise ScoreError(f"{where}: end is for notes on a recording, so give its root")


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


def _chop(where: str, raw: Mapping[str, Any]) -> Chop:
    """A break's chop and the rows that say how each slice plays (REQ-BEN-27),
    each checked and written back with single spaces."""
    if "chop" not in raw:
        raise ScoreError(
            f"{where}: pitch, reverse, roll and soft rows say how a chop plays, so give a chop"
        )
    rows = {key: _chop_row(where, key, str(raw[key])) for key in CHOP_ROWS if key in raw}
    slices = [s for bar in bars_of(rows["chop"]) for s in bar]
    for key in (k for k in CHOP_ROWS[1:] if k in rows):
        marks = [s for bar in bars_of(rows[key]) for s in bar]
        for step in range(math.lcm(len(slices), len(marks))):
            if marks[step % len(marks)] != "." and slices[step % len(slices)] == ".":
                bar, at = divmod(step, STEPS)
                raise ScoreError(
                    f"{where}: {key} marks step {at + 1} of bar {bar + 1}, where no slice starts"
                )
    return Chop(
        rows["chop"],
        pitch=rows.get("pitch", ""),
        reverse=rows.get("reverse", ""),
        roll=rows.get("roll", ""),
        soft=rows.get("soft", ""),
    )


def _chop_row(where: str, key: str, text: str) -> str:
    """One of a chop's rows: 16 symbols a bar, each a rest or what its row takes."""
    takes: dict[str, tuple[str, Callable[[str], bool]]] = {
        "chop": (f"a slice from 1 to {MAX_CUTS}", _is_slice),
        "pitch": (f"semitones up to {MAX_SHIFT} either way, like +3 or -5", _is_shift),
        "reverse": (f"{REVERSED} to play it backwards", lambda s: s == REVERSED),
        "roll": (f"strikes from {ROLLS[0]} to {ROLLS[-1]}", lambda s: s in {str(n) for n in ROLLS}),
        "soft": (f"dB quieter from 1 to {MAX_SOFT_DB}", _is_soft),
    }
    what, fits = takes[key]
    bars = bars_of(text)
    if not text.strip() or any(
        len(bar) != STEPS or not all(s == "." or fits(s) for s in bar) for bar in bars
    ):
        raise ScoreError(
            f"{where}: each bar of a {key} row has {STEPS} steps, each . or {what}: {text!r}"
        )
    return _bars_text(bars)


def _is_slice(symbol: str) -> bool:
    return symbol.isdigit() and 1 <= int(symbol) <= MAX_CUTS


def _is_soft(symbol: str) -> bool:
    return symbol.isdigit() and 1 <= int(symbol) <= MAX_SOFT_DB


def _is_shift(symbol: str) -> bool:
    try:
        return symbol.lstrip("+-").isdigit() and 0 < abs(int(symbol)) <= MAX_SHIFT
    except ValueError:
        return False


def _check_slices(score: Score, voice: Voice) -> None:
    """A break plays no more pieces than the score cuts from its recording. In any other,
    slices 9 to 16 are its eighths again (REQ-BEN-27)."""
    pieces = len(voice.sound.cuts)
    if pieces and not voice.chopped:
        raise ScoreError(f"{score.id}: voice {voice.name} has cuts, so give it a chop")
    if pieces and voice.last_slice > pieces:
        raise ScoreError(
            f"{score.id}: voice {voice.name} plays slice {voice.last_slice} of {pieces}"
        )


def _check_rolls(score: Score, voice: Voice) -> None:
    """A roll's strikes come at least ``gap_s`` apart (REQ-BEN-20, REQ-BEN-27)."""
    chop = voice.chop
    if chop is None or not chop.roll:
        return
    marks = [s for bar in bars_of(chop.roll) for s in bar]
    for step, mark in enumerate(marks):
        if mark == ".":
            continue
        apart = (step_time(score, voice, step + 1) - step_time(score, voice, step)) / int(mark)
        if apart < gap_s(score) - 1e-9:
            raise ScoreError(
                f"{score.id}: voice {voice.name} rolls {mark} strikes into a sixteenth at "
                f"{score.bpm:g} BPM, {1000 * apart:.0f} ms apart; strikes come at least "
                f"{1000 * gap_s(score):.0f} ms apart"
            )


def _variant_chops(
    name: str, changes: dict[str, Any], voices: dict[str, Voice]
) -> tuple[tuple[str, Chop], ...]:
    """The breaks a variant chops (REQ-BEN-27): rows it doesn't give stay the voice's."""
    found = []
    for voice, change in changes.items():
        if not any(key in change for key in CHOP_ROWS):
            continue
        where = f"variant {name}, voice {voice}"
        own = voices[voice]
        if not own.chopped:
            raise ScoreError(f"{where}: only a break is chopped (REQ-BEN-27)")
        rows: dict[str, Any] = {}
        if own.chop is not None:
            rows = {"chop": own.chop.slices, "pitch": own.chop.pitch}
            rows |= {"reverse": own.chop.reverse, "roll": own.chop.roll, "soft": own.chop.soft}
            rows = {k: v for k, v in rows.items() if v}
        rows |= {key: change[key] for key in CHOP_ROWS if key in change}
        found.append((voice, _chop(where, rows)))
    return tuple(found)


def _variant_mix(
    name: str, raw: dict[str, Any], changes: dict[str, Any]
) -> tuple[
    tuple[Send, ...],
    tuple[tuple[str, Strip], ...],
    tuple[tuple[str, tuple[tuple[str, str], ...]], ...],
]:
    """A variant's own mix: its sends, and each voice's strip and throws."""
    try:
        sends = mix.sends(raw["sends"]) if "sends" in raw else ()
    except MixError as exc:
        raise ScoreError(f"variant {name}: {exc}") from exc
    strips, throws = [], []
    for voice, change in changes.items():
        where = f"variant {name}, voice {voice}"
        if "mix" in change or "automate" in change:
            strip = _strip(f"{voice} in variant {name}", change)
            strips.append((voice, strip or Strip()))
        if "throws" in change:
            rows = change["throws"]
            if not isinstance(rows, Mapping) or not rows:
                raise ScoreError(f"{where}: throws marks the steps a send opens on")
            for row in rows.values():
                _open_spans(1, str(row), where)
            written = tuple((str(s), _bars_text(bars_of(str(r)))) for s, r in rows.items())
            throws.append((voice, written))
    return sends, tuple(strips), tuple(throws)


def declared_tables(raw: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """A score's declared variants as tables, each one ``like`` another started
    from that one's changes, with its own on top (REQ-BEN-07): a voice's keys
    replace the other's for that voice, and any other key replaces the other's."""
    written = {str(k): dict(v) for k, v in raw.get("variants", {}).items()}
    tables = {
        k: {key: v for key, v in table.items() if key != LIKE} for k, table in written.items()
    }
    found = {}
    for name, table in tables.items():
        base = written[name].get(LIKE)
        if base is None:
            found[name] = table
            continue
        other = tables.get(str(base))
        if other is None or LIKE in written[str(base)]:
            raise ScoreError(
                f"variant {name} is like {base!r}, which isn't a variant declared here that "
                "is like no other"
            )
        voices = {v: dict(c) for v, c in other.get("voices", {}).items()}
        for voice, change in table.get("voices", {}).items():
            voices[voice] = {**voices.get(voice, {}), **change}
        merged = {**other, **table}
        if voices:
            merged["voices"] = voices
        found[name] = merged
    return found


def written_out(raw: Mapping[str, Any], table: Mapping[str, Any]) -> dict[str, Any]:
    """The tables of a take written out whole: its own, and what the benchmark is about
    (``SHARED``) from the score's where the take doesn't say (REQ-BEN-07)."""
    about = {key: raw[key] for key in SHARED if key in raw}
    own = {k: v for k, v in table.items() if k not in (WHOLE, "title", "engine")}
    return {**about, **own}


def _is_whole(name: str, table: Mapping[str, Any]) -> bool:
    return _flag(table.get(WHOLE, False), WHOLE, f"variant {name}")


def _whole_take(name: str, table: Mapping[str, Any], raw: Mapping[str, Any]) -> Variant:
    """A take that is a score of its own (REQ-BEN-07), read and checked as one. A track's
    takes share its sections, so it has none."""
    where = f"variant {name}"
    if "sections" in raw or "sections" in table:
        raise ScoreError(f"{where} is written out whole, and a track's takes share its sections")
    if not table.get("voices"):
        raise ScoreError(f"{where} is written out whole, so it lists every voice it plays")
    try:
        own = parse(written_out(raw, table))
    except ScoreError as exc:
        raise ScoreError(f"{where}: {exc}") from exc
    return Variant(name, str(table.get("title", name)), _variant_engine(name, table), whole=own)


def _variant_engine(name: str, raw: Mapping[str, Any]) -> str:
    engine = str(raw.get("engine", ""))
    if engine and engine not in ENGINE_NAMES:
        raise ScoreError(f"variant {name}: engine must be one of {', '.join(ENGINE_NAMES)}")
    return engine


def _variant(name: str, raw: dict[str, Any], voices: dict[str, Voice]) -> Variant:
    engine = _variant_engine(name, raw)
    changes = raw.get("voices", {})
    if unknown := set(changes) - set(voices):
        raise ScoreError(f"variant {name} changes unknown voices {sorted(unknown)}")
    sounds = []
    for voice, change in changes.items():
        if "sound" in change:
            where = f"variant {name}, voice {voice}"
            changed = changed_sound(_sound_table(voices[voice].sound), change["sound"])
            sound = _sound(changed, where)
            _plays_notes(replace(voices[voice], sound=sound), where)
            sounds.append((voice, sound))
    gains = [(v, float(c["gain_db"])) for v, c in changes.items() if "gain_db" in c]
    params = [
        (v, _params(c["params"], f"variant {name}, voice {v}, params"))
        for v, c in changes.items()
        if "params" in c
    ]
    sidechain = raw.get("sidechain", {})
    if unknown := set(sidechain) - set(SIDECHAIN_CHANGES):
        raise ScoreError(
            f"variant {name} changes {sorted(unknown)} of the sidechain; "
            f"it can change {', '.join(SIDECHAIN_CHANGES)}"
        )
    feel = _feel(raw["feel"], f"variant {name}") if "feel" in raw else ()
    seed = int(raw["seed"]) if "seed" in raw else None
    chance = _flag(raw["chance"], "chance", f"variant {name}") if "chance" in raw else None
    mastering = _variant_master(name, engine, raw["master"]) if "master" in raw else None
    sends, strips, throws = _variant_mix(name, raw, changes)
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
        chances=_variant_chances(name, changes, voices),
        seed=seed,
        chance=chance,
        mastering=mastering,
        chops=_variant_chops(name, changes, voices),
        bpm=_variant_bpm(name, raw["bpm"]) if "bpm" in raw else None,
        sends=sends,
        strips=strips,
        throws=throws,
    )


def _variant_bpm(name: str, raw: object) -> float:
    low, high = TEMPOS
    if isinstance(raw, bool) or not isinstance(raw, int | float) or not low <= raw <= high:
        raise ScoreError(f"variant {name}: bpm is a tempo from {low:g} to {high:g}, not {raw!r}")
    return float(raw)


def _variant_master(name: str, engine: str, raw: object) -> Mastering:
    """A variant's own master (REQ-MST-06): the Maximizer, loudness and
    true-peak limit, with the score's master strip kept."""
    where = f"variant {name}"
    if not isinstance(raw, Mapping) or "maximizer" not in raw:
        raise ScoreError(
            f"{where}: its master is {{ maximizer = {{ boost = dB, ceiling = dB }}, "
            f"loudness = LUFS, true_peak = dBTP }}, not {raw!r}"
        )
    if unknown := sorted(set(raw) - set(VARIANT_MASTERING_KEYS)):
        raise ScoreError(
            f"{where}: its master takes {', '.join(VARIANT_MASTERING_KEYS)}; the strip stays the "
            f"score's, so not {', '.join(unknown)}"
        )
    if engine != "renoise":
        raise ScoreError(
            f'{where}: a master is made in Renoise (REQ-MST-01): add engine = "renoise"'
        )
    found = _mastering(where, raw)
    assert found is not None  # noqa: S101 - it has a maximizer
    return found


def _variant_chances(
    name: str, changes: dict[str, Any], voices: dict[str, Voice]
) -> tuple[tuple[str, Params], ...]:
    """The chances a variant gives its voices (REQ-BEN-20): none for a voice
    that plays as recorded."""
    found = []
    for voice, change in changes.items():
        if changed := _chances(change, f"variant {name}, voice {voice}"):
            if voices[voice].chopped or voices[voice].clips:
                raise ScoreError(f"variant {name}: {voice} plays as recorded, with no chances")
            found.append((voice, tuple(sorted(changed.items()))))
    return tuple(found)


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
    if any(rules) or voice.melodic or _chances_set(voice):
        raise ScoreError(
            f"voice {voice.name}: a clip voice plays its clips as they are, so it takes "
            "no notes, velocities, ramp, humanise, chokes, seconds or chances"
        )
    return voice


def _chord(where: str, raw: object) -> tuple[int, ...]:
    """A chord shape: semitones above each note (REQ-BEN-18), or above the root of a
    recording that holds it (REQ-BEN-25)."""
    shape = raw if isinstance(raw, list | tuple) else []
    low, high = CHORD_RANGE
    whole = all(isinstance(n, int) and not isinstance(n, bool) for n in shape)
    if not 1 <= len(shape) <= MAX_CHORD or not whole or len(set(shape)) != len(shape):
        raise ScoreError(
            f"{where}: chord lists 1 to {MAX_CHORD} different semitones above each "
            "note, like [0, 3, 7, 10]"
        )
    if not all(low <= n <= high for n in shape):
        raise ScoreError(f"{where}: a chord's notes are {low} to {high} semitones away")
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
    """The score as the Renoise take plays it (REQ-REN-15): its sidechain
    ducks every voice whose renoise table says ducked, as well as its targets."""
    chain = score.sidechain
    more = tuple(v.name for v in score.voices if v.renoise is not None and v.renoise.ducked)
    if chain is None or not more:
        return score
    return replace(score, sidechain=replace(chain, targets=chain.targets + more))


def _plays_plugin(voice: Voice) -> None:
    """Only a synth voice plays a plug-in in the Renoise take (REQ-REN-15)."""
    if voice.renoise is not None and (voice.clips or voice.chopped or voice.sings):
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
        params=_params(raw.get("params", {}), f"voice {name}, params"),
        clips=_clips(name, raw["clips"]) if "clips" in raw else (),
        bar_one_s=float(raw.get("bar_one_s", 0.0)),
        chord=_chord(f"voice {name}", raw["chord"]) if "chord" in raw else (),
        cues=_voice_cues(name, raw["cues"]) if "cues" in raw else (),
        strip=_strip(name, raw),
        syllables=_tokens(raw.get("syllables", "")),
        phrases=_phrases(name, raw["phrases"]) if "phrases" in raw else (),
        renoise=_plugged(name, raw["renoise"]) if "renoise" in raw else None,
        knobs=_voice_knobs(name, raw["knobs"]) if "knobs" in raw else (),
        chop=_chop(f"voice {name}", raw) if any(k in raw for k in CHOP_ROWS) else None,
        **_chances(raw, f"voice {name}"),
    )
    _plays_plugin(voice)
    voice = _with_rows(voice, raw)
    _plays_notes(voice, f"voice {name}")
    if voice.cues and not cueable(voice):
        raise ScoreError(f"voice {name}: cues cue clips or phrases, so the voice needs some")
    plays = (voice.grid, voice.pulse, voice.slices, voice.chop, cueable(voice))
    if sum(bool(x) for x in plays) != 1:
        raise ScoreError(
            f"voice {name}: give exactly one of grid, pulse, slices, chop, clips or phrases"
        )
    if voice.grid:
        cells(voice.grid, hold=voice.melodic)
    if voice.chopped and (voice.performed or _chances_set(voice)):
        raise ScoreError(f"voice {name}: a break plays its slices as chopped, with no chances")
    return _clip_voice(voice) if voice.clips else voice


def _voice_knobs(name: str, raw: object) -> tuple[Lane, ...]:
    """A voice's knobs as they turn: a lane of [bar, value] points for each of
    its synth's controls that moves (REQ-BEN-24)."""
    if not isinstance(raw, dict) or not raw:
        raise ScoreError(
            f"voice {name}: knobs turn a synth's controls, like "
            "{ cutoff = [[1, 400], [9, 1800]] }"
        )
    try:
        return tuple(mix.turned(str(k), v, f"voice {name}, knob {k}") for k, v in raw.items())
    except MixError as exc:
        raise ScoreError(str(exc)) from exc


def _plays_notes(voice: Voice, where: str) -> None:
    """A recording that plays notes says which one it sounds at (REQ-BEN-25). A
    break's slices and a song's clips play their recording as it is: they have
    starts of their own, and no knobs to turn (REQ-BEN-24)."""
    if (voice.sound.start or voice.knobs) and (voice.chopped or voice.clips):
        what = "start" if voice.sound.start else "knobs"
        raise ScoreError(
            f"{where}: {what} can't be set on a break's slices or a song's clips, which play "
            "their recording as it is"
        )
    if voice.sound.root and not voice.melodic:
        raise ScoreError(f"{where}: a root is for a recording that plays notes")
    if voice.sound.bpm and not voice.chopped:
        raise ScoreError(f"{where}: a sound's bpm is for a break that is chopped")
    if voice.melodic and voice.sound.hash and not voice.sound.root:
        raise ScoreError(
            f"{where}: a recording that plays notes needs its root, the note it sounds at, "
            'like root = "C4" (REQ-BEN-25)'
        )


def _with_rows(voice: Voice, raw: dict[str, Any]) -> Voice:
    """A melodic voice with its gate as its grid, its rows checked; a phrase
    voice writes its rows in its phrases (REQ-TRK-08)."""
    name = voice.name
    if voice.phrases:
        if voice.notes or "gate" in raw or voice.accents or voice.slides or voice.syllables:
            raise ScoreError(
                f"voice {name}: a phrase voice writes its gate, notes, accent, slide and "
                "syllables rows in each of its phrases"
            )
    elif voice.notes:
        rows = _rows(f"voice {name}", str(raw.get("gate", "")), str(raw["notes"]), voice)
        return replace(voice, grid=rows)
    elif voice.accents or voice.slides or voice.chord or voice.syllables:
        raise ScoreError(f"voice {name}: accent, slide and syllables rows need notes, as chords do")
    return voice


def cueable(voice: Voice) -> tuple[Clip | Phrase, ...]:
    """What a voice's cues name: its clips (REQ-TRK-02) or its phrases (REQ-TRK-08)."""
    return voice.clips or voice.phrases


def _chances(raw: dict[str, Any], where: str) -> dict[str, float]:
    """A voice's chances (REQ-BEN-20): drop, double, fumble and maybe from 0 to
    1, and a nudge of 0 to MAX_NUDGE_MS."""
    found = {}
    for key in (k for k in CHANCES if k in raw):
        value = raw[key]
        top = MAX_NUDGE_MS if key == "nudge_ms" else 1.0
        if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= top:
            raise ScoreError(f"{where}: {key} is a number from 0 to {top:g}, not {value!r}")
        found[key] = float(value)
    return found


def _chances_set(voice: Voice) -> bool:
    """True when the voice sets a chance of its own (REQ-BEN-20)."""
    plain = Voice(voice.name, voice.sound)
    return any(getattr(voice, key) != getattr(plain, key) for key in CHANCES)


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
    if GHOST in gate.split():
        raise ScoreError(
            f"{where}: a melodic gate has no ghost notes ({GHOST!r}); its level comes from "
            "the accent row"
        )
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
        pumps=_flag(raw.get("pumps", True), "pumps", "the sidechain"),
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
            chance=_flag(raw.get("chance", True), "chance", str(raw["id"])),
        )
        by_name = {v.name: v for v in voices}
        declared = tuple(
            _whole_take(name, table, raw)
            if _is_whole(name, table)
            else _variant(name, table, by_name)
            for name, table in declared_tables(raw).items()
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
    if score.mastering is None and (own := [v.name for v in declared if v.mastering]):
        raise ScoreError(
            f"{score.id}: variant {own[0]} replaces the master's Maximizer, and the score's "
            "[master] has none: give the score its main master first, the club one (REQ-MST-06)"
        )
    if not STRAIGHT <= score.swing < 1:
        raise ScoreError(f"{score.id}: swing must be from 0.5 (straight) to under 1")
    _check_names(score)
    for voice in voices:
        _check_chokes(score, voice)
        _check_slices(score, voice)
        _check_rolls(score, voice)
    _check_ducked(score)
    arranged = _arranged(score)
    for variant in (v for v in declared if _retold(v)):
        variant_of(arranged, variant.name)  # a mistake is reported on load
    return arranged


def _check_names(score: Score) -> None:
    """More than capitals tell two voices apart: their files are named after them (REQ-BEN-04)."""
    seen: dict[str, str] = {}
    for voice in score.voices:
        other = seen.setdefault(voice.name.casefold(), voice.name)
        if other != voice.name:
            raise ScoreError(
                f"{score.id}: only capitals tell the voices {other} and {voice.name} apart, and "
                "a Mac keeps their files as one, so give one of them another name"
            )


def _retold(variant: Variant) -> bool:
    """True for a variant whose own rows, tempo, mix or cuts can be wrong for the score."""
    cut = any(sound.cuts for _, sound in variant.sounds)
    return bool(variant.chops or variant.mixes or cut) or variant.bpm is not None


def _flag(raw: object, key: str, score_id: str) -> bool:
    if not isinstance(raw, bool):
        raise ScoreError(f"{score_id}: {key} is true or false, not {raw!r}")
    return raw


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
        tables = raw["voices"]
        score = replace(
            score,
            voices=tuple(_thrown(score, v, tables[v.name].get("throws")) for v in score.voices),
        )
    except MixError as exc:
        raise ScoreError(str(exc)) from exc
    _check_mix(replace(score, sends=sends, master=master))
    mastering = _mastering(score.id, raw.get("master") or {})
    return replace(score, sends=sends, master=master, mastering=mastering)


def _check_mix(score: Score) -> None:
    """The score's strips against its sends and master (REQ-MIX-01, 02), and
    each echo within what a delay holds."""
    strips = {v.name: v.strip for v in score.voices if v.strip is not None}
    try:
        mix.check(strips, score.sends, score.master, score.id)
    except MixError as exc:
        raise ScoreError(str(exc)) from exc
    for send in (s for s in score.sends if s.kind == mix.DELAY):
        if (longest := send.highest("beats")) * score.beat_s > mix.MAX_DELAY_S:
            raise ScoreError(
                f"{score.id}: send {send.name}'s echo comes after {longest:g} beats, longer "
                f"than the {mix.MAX_DELAY_S:g} seconds a delay holds"
            )


def _thrown(score: Score, voice: Voice, raw: object) -> Voice:
    """The voice with each send its ``throws`` names open only on the steps its
    row marks X, at the level the voice's mix gives it (REQ-MIX-07). A row
    repeats from the track's first bar, as a pattern's do."""
    if raw is None:
        return voice
    where = f"voice {voice.name}"
    if not isinstance(raw, Mapping) or not raw:
        raise ScoreError(
            f"{where}: throws marks the steps a send opens on, like "
            '{ echo = ". . . . . . . . . . . . X X X X" }'
        )
    strip = voice.strip or Strip()
    for send, row in raw.items():
        spans = _open_spans(score.bars, str(row), where)
        strip = mix.thrown(strip, str(send), spans, bar_s=score.bar_s, where=where)
    return replace(voice, strip=strip)


def _open_spans(bars: int, row: str, where: str) -> list[tuple[float, float]]:
    """The stretches of the track a throws row marks, in bars from 1."""
    written = bars_of(row)
    if any(len(bar) not in (STEPS, TRIPLETS) or set(bar) - set("X.") for bar in written):
        raise ScoreError(
            f"{where}: each bar of a throws row has {STEPS} steps (or {TRIPLETS} in triplets), "
            f"X where the send is open and . where it isn't: {row!r}"
        )
    found = []
    for bar in range(bars if written else 0):
        cells = written[bar % len(written)]
        first = 0
        for open_, run in itertools.groupby(cells, key=lambda cell: cell == "X"):
            size = len(list(run))
            if open_:
                start, end = first / len(cells), (first + size) / len(cells)
                found.append((bar + 1 + start, bar + 1 + end))
            first += size
    return found


def _without_a_maximizer(score_id: str, table: Mapping[str, Any]) -> None:
    """A master with no Maximizer asks for nothing that needs one."""
    if "loudness" in table:
        raise ScoreError(f"{score_id}: the master's loudness needs a maximizer to reach it")
    if "true_peak" in table:
        raise ScoreError(f"{score_id}: the master's true_peak needs a maximizer to hold it")
    if early := [k for k in (*STAGES, "compressor") if k in table]:
        raise ScoreError(
            f"{score_id}: the master's {early[0]} comes before a maximizer, so it needs one"
        )


def _mastering(score_id: str, table: Mapping[str, Any]) -> Mastering | None:
    """The master's Maximizer, the loudness it reaches, whether it may settle
    under it, the true peaks the delivery holds (REQ-MST-01, 05 and 08), and the
    stages that share the Maximizer's or the limiter's work (REQ-MST-09, 10)."""
    settle = "settle" in table and _flag(table["settle"], "settle", f"{score_id}: the master")
    if settle and "loudness" not in table:
        raise ScoreError(f"{score_id}: the master settles under a loudness, so it needs one")
    if "maximizer" not in table:
        _without_a_maximizer(score_id, table)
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
    loudness = _target(table, "loudness", "integrated LUFS", LOUDNESS_LUFS, score_id)
    true_peak = _target(table, "true_peak", "dBTP", TRUE_PEAK_DBTP, score_id)
    stages = _stages(table, score_id)
    compressor = _compressor(table["compressor"], score_id) if "compressor" in table else None
    return Mastering(
        found["boost"],
        found["ceiling"],
        loudness,
        true_peak,
        settle,
        compressor=compressor,
        **stages,
    )


def _stages(table: Mapping[str, Any], score_id: str) -> dict[str, float]:
    """The stages mph masters with before its limiter (REQ-MST-09, REQ-MST-10)."""
    found = {}
    for key, (low, high, said) in STAGES.items():
        value = table.get(key, 0.0)
        if key in table and not (_number(value) and low <= value <= high):
            raise ScoreError(f"{score_id}: the master's {key} is {said}, not {value!r}")
        found[key] = float(value)
    if "loudness" not in table and (idle := [k for k in found if k != "mono_below" and found[k]]):
        raise ScoreError(
            f"{score_id}: the master's {idle[0]} belongs to mph's own mastering, which a "
            "loudness turns on: give it one"
        )
    return found


def _compressor(raw: object, score_id: str) -> Compressor:
    """Renoise's Bus Compressor (REQ-MST-01): its threshold, and the rest unless it's
    the usual."""
    where = f"{score_id}: the master's compressor"
    if not isinstance(raw, Mapping) or "threshold" not in raw or set(raw) - set(COMPRESSOR):
        raise ScoreError(f"{where} takes a threshold in dB, and {', '.join(COMPRESSOR)}: {raw!r}")
    found = {}
    for key, (low, high, usual) in COMPRESSOR.items():
        value = raw.get(key, usual)
        if not (_number(value) and low <= value <= high):
            raise ScoreError(f"{where}'s {key} goes from {low:g} to {high:g}, not {value!r}")
        found[key] = float(value)
    return Compressor(**found)


def _target(
    table: Mapping[str, Any], key: str, what: str, bounds: tuple[float, float], score_id: str
) -> float | None:
    """A master's loudness or true-peak limit, if it sets one."""
    value = table.get(key)
    if value is None:
        return None
    low, high = bounds
    loudness = key == "loudness"  # it stops short of its bounds; a true-peak limit may sit on them
    if not _number(value) or not (low < value < high if loudness else low <= value <= high):
        joined = f"between {low:g} and {high:g}" if loudness else f"from {low:g} to {high:g}"
        raise ScoreError(f"{score_id}: the master's {key} is {what}, {joined}, not {value!r}")
    return float(value)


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
        mastering=track.mastering and _of_a_part(track.mastering),
    )


def _of_a_part(own: Mastering) -> Mastering:
    """A track's master as an excerpt has it: it sounds as it does in the master,
    but the loudness is the whole track's to reach (REQ-MST-05), and so is what
    mph's own stages take off on the way to it (REQ-MST-10)."""
    return replace(own, loudness=None, settle=False, warmth=0.0, glue=0.0, clipper=0.0)


def _send_within(send: Send, first: int, last: int) -> Send:
    strip = mix.cut(send.strip, first, last) or send.strip
    return replace(send, strip=strip, lanes=mix.cut_lanes(send.lanes, first, last))


def _within(voice: Voice, first: int, last: int) -> Voice:
    """A voice's cues and automation in bars ``first`` to ``last``, counted from
    the first of them."""
    lead = first - 1
    cues = tuple((bar - lead, clip) for bar, clip in voice.cues if first <= bar <= last)
    knobs = mix.cut_lanes(voice.knobs, first, last)
    return replace(voice, cues=cues, strip=mix.cut(voice.strip, first, last), knobs=knobs)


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
    elif voice.chop:
        yield from _chop_hits(voice.chop, total)
    else:
        symbols = cells(voice.grid)
        for step in range(total):
            symbol = symbols[step % len(symbols)]  # a pattern of one bar or several (REQ-BEN-17)
            if symbol != ".":
                yield step, VELOCITY[symbol], 0


def _chop_hits(chop: Chop, total: int) -> Iterator[tuple[int, float, int]]:
    """A chop's slices, on the steps they start on (REQ-BEN-27)."""
    symbols = [s for bar in bars_of(chop.slices) for s in bar]
    for step in range(total):
        symbol = symbols[step % len(symbols)]  # several bars, repeating
        if symbol != ".":
            yield step, VELOCITY["x"], int(symbol)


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
    return _melodic(pattern, line)[0]  # its knobs where its params leave them (REQ-BEN-24)


def _beats(score: Score, index: int, voice: Voice) -> list[Event]:
    """A drum voice's hits from the start of an excerpt's lead. Every hit takes
    its velocity, so velocity rules and humanising keep their place."""
    rng = random.Random(score.seed * 1000 + index)  # noqa: S311 - musical, not crypto
    found = []
    for n, (step, base, number) in enumerate(_hits(voice, score.lead_bars + score.bars)):
        velocity = _velocity(voice, n, step, base, rng)
        found.append(Event(voice.name, step, step_time(score, voice, step), velocity, number))
    return _chopped(score, voice, found) if voice.chop else found


def _softer(velocity: float, by_db: int) -> float:
    """A strike's velocity, so many dB quieter; the same number for none."""
    return round(velocity * 10 ** (-by_db / 20), 4) if by_db else velocity


def _chopped(score: Score, voice: Voice, found: list[Event]) -> list[Event]:
    """Each chopped slice with its pitch and direction, and after it the rest
    of its roll's strikes, evenly through its sixteenth (REQ-BEN-27). A strike
    keeps its place in the step as its offset, as a double tap's does."""
    chop = voice.chop
    assert chop is not None  # noqa: S101 - only a chopped break comes here
    out = []
    for event in found:
        shift = chop.at(chop.pitch, event.step)
        soft = chop.at(chop.soft, event.step)
        played = replace(
            event,
            velocity=_softer(event.velocity, 0 if soft == "." else int(soft)),
            shift=0 if shift == "." else int(shift),
            backwards=chop.at(chop.reverse, event.step) == REVERSED,
        )
        out.append(played)
        strikes = chop.at(chop.roll, event.step)
        if strikes == ".":
            continue
        sixteenth = step_time(score, voice, event.step + 1) - step_time(score, voice, event.step)
        apart = sixteenth / int(strikes)
        out += [
            replace(played, time_s=event.time_s + k * apart, offset_s=k * apart, strike=k)
            for k in range(1, int(strikes))
        ]
    return out


def roll(score: Score, voice: str, step: int, what: str) -> float:
    """A number from 0 to 1 for one decision about one note (REQ-BEN-20), drawn
    from the score's seed, the voice's name and the note's step from the
    track's bar 1, so it is the same however the notes are cut or counted."""
    key = f"{score.seed}|{voice}|{step}|{what}".encode()
    return int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "big") / 2**64


@dataclass(frozen=True, slots=True)
class _Take:
    """What chance made of one written note."""

    event: Event
    plays: bool
    offset_s: float = 0.0  # its nudge and any fumble
    fumbled: bool = False
    doubled: bool = False
    slid_into: bool = False  # a melodic note the one before glides into


def gap_s(score: Score) -> float:
    """How close two strikes of a voice may come (REQ-BEN-20): a 64th note or
    GAP_S, whichever is longer."""
    return max(score.beat_s / SIXTY_FOURTHS, GAP_S)


def _decided(score: Score, voice: Voice, own: list[Event]) -> list[_Take]:
    """Which notes play, and how: each decision a roll of its own."""
    symbols = cells(voice.grid, hold=voice.melodic) if voice.grid else []
    rolls = score.chance

    def happens(step: int, what: str, share: float) -> bool:
        return rolls and share > 0 and roll(score, voice.name, step, what) < share

    found = []
    for n, event in enumerate(own):
        symbol = symbols[event.step % len(symbols)] if symbols else "x"
        slid_into = voice.melodic and n > 0 and own[n - 1].tie
        plays = not (symbol == MAYBE and rolls and not happens(event.step, "maybe", voice.maybe))
        plays = plays and not happens(event.step, "drop", voice.drop)
        if slid_into:  # it glides in from the note before: no strike of its own to move
            found.append(_Take(event, plays, slid_into=True))
            continue
        fumbled = symbol == FUMBLED or happens(event.step, "fumble", voice.fumble)
        late_ms = 0.0
        if fumbled and rolls:
            low, high = FUMBLE_MS
            late_ms = low + (high - low) * roll(score, voice.name, event.step, "late")
        elif fumbled:
            late_ms = SURE_FUMBLE_MS
        nudge_ms = 0.0
        if rolls and voice.nudge_ms:
            nudge_ms = (2 * roll(score, voice.name, event.step, "nudge") - 1) * voice.nudge_ms
        doubled = symbol == TWICE or happens(event.step, "double", voice.double)
        found.append(_Take(event, plays, (late_ms + nudge_ms) / 1000, fumbled, doubled))
    return found


def _rolled(score: Score, voice: Voice, own: list[Event]) -> list[Event]:
    """A voice's notes as a player plays them (REQ-BEN-20): some missed, some
    double-tapped or fumbled, every one nudged. Strikes keep their order, at
    least ``gap_s`` apart: a moved note stops short of the next one, and a
    second strike that wouldn't fit isn't played. A melodic note keeps its
    end, and a note slid into keeps its place."""
    if not voice.performed or voice.chopped or not own:
        return own
    taken = [t for t in _decided(score, voice, own) if t.plays]
    gap = gap_s(score)
    half = score.beat_s / (2 * PULSES) if voice.triplets else score.step_s / 2
    out: list[Event] = []
    last = -math.inf
    for n, take in enumerate(taken):
        event = take.event
        after = taken[n + 1] if n + 1 < len(taken) else None
        next_at = after.event.time_s + min(after.offset_s, 0.0) if after else math.inf
        tie = event.tie and after is not None and after.event.step == event.step + 1
        end = event.time_s + event.length_s
        high = min(next_at, end if voice.melodic else math.inf) - gap
        low = max(last + gap, 0.0)
        at = min(max(event.time_s + take.offset_s, low), max(high, low))
        if take.slid_into:
            at = event.time_s
        velocity = round(event.velocity * (FUMBLE_VELOCITY if take.fumbled else 1.0), 4)
        first = replace(
            event,
            time_s=at,
            velocity=velocity,
            offset_s=at - event.time_s,
            fumbled=take.fumbled,
            tie=tie,
            length_s=end - at if voice.melodic else event.length_s,
        )
        second = _second_strike(first, at + half, end, next_at, gap) if take.doubled else None
        if second is None:
            out.append(first)
            last = at
            continue
        cut = replace(first, tie=False, length_s=half) if voice.melodic else first
        out += [cut, second]
        last = second.time_s
    return out


def _second_strike(first: Event, at: float, end: float, next_at: float, gap: float) -> Event | None:
    """A double tap's second strike, half a step after the first, or None when
    it wouldn't keep ``gap`` from the next note (or, for a melodic note, from
    its own end, which it takes over with the note's tie)."""
    if at > next_at - gap:
        return None
    velocity = round(first.velocity * SECOND_STRIKE, 4)
    moved = at - first.time_s + first.offset_s
    second = replace(first, time_s=at, velocity=velocity, offset_s=moved, strike=1, fumbled=False)
    if not first.pitch:
        return second
    until = min(max(end, at + (at - first.time_s)), next_at)
    return replace(second, length_s=until - at) if until - at >= gap else None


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
            on_step = step_time(score, voice, step)
            at = max(on_step + event.offset_s, 0.0)  # a nudge can't start before bar 1
            out.append(replace(event, step=step, time_s=at, offset_s=at - on_step))
    return _untied(out)


def _turned(voice: Voice, found: list[Event]) -> list[Event]:
    """Each note with where its voice's knobs stand on the step it was written on
    (REQ-BEN-24). A note is a sound of its own at each setting, so the value
    keeps few digits: a knob at rest reads the same on every note."""
    if not voice.knobs:
        return found

    def stands(lane: Lane, bar: float) -> float:
        return float(f"{lane.at(bar):.{KNOB_DIGITS}g}")

    return [
        replace(
            e, knobs=tuple((k.target, stands(k, 1 + e.step / voice.steps)) for k in voice.knobs)
        )
        for e in found
    ]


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


def events(score: Score, *, chance: bool = True) -> list[Event]:
    """Every note and cue of the score, in time order. ``chance=False`` plays
    every note as written, in its place, whatever the score says (REQ-BEN-20)."""
    played = score if chance else replace(score, chance=False)
    found: list[Event] = []
    for index, voice in enumerate(score.voices):
        if voice.clips:
            continue
        if voice.phrases:
            found += _turned(voice, _phrase_events(score, voice))
            continue
        own = _melodic(score, voice) if voice.melodic else _beats(score, index, voice)
        found += _turned(voice, _in_place(score, voice, _rolled(played, voice, own)))
    found += _clip_events(score)
    found.sort(key=lambda e: (e.time_s, e.voice, e.strike))
    return found


def rolled(score: Score, found: Sequence[Event]) -> dict[str, dict[str, float]]:
    """What chance did to each voice that plays by chance (REQ-BEN-20), for the
    report: how many notes it was written to play, and of them how many it
    missed, doubled and fumbled, and the furthest it nudged one, in ms."""
    if not score.chance:
        return {}
    written = events(score, chance=False)
    found_by: dict[str, dict[str, float]] = {}
    for voice in (v for v in score.voices if v.by_chance and not (v.chopped or v.clips)):
        mine = [e for e in found if e.voice == voice.name]
        firsts = [e for e in mine if not e.strike]
        notes = sum(1 for e in written if e.voice == voice.name and not e.strike)
        nudged = max((abs(e.offset_s) for e in firsts if not e.fumbled), default=0.0)
        found_by[voice.name] = {
            "notes": notes,
            "missed": notes - len(firsts),
            "doubled": sum(1 for e in mine if e.strike),
            "fumbled": sum(1 for e in firsts if e.fumbled),
            "nudged_ms": round(nudged * 1000, 1),
        }
    return found_by


def bar_one(score: Score, voice: Voice) -> str:
    """Bar 1 of a voice in grid notation, for checking against the spec."""
    played = events(score, chance=False)
    hits = {e.step: e for e in played if e.voice == voice.name and e.step < voice.steps}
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
    nor does one with a break or clips, which are about their recording: no
    synth can play a clip (REQ-TRK-02), and one only stands in for a break
    (REQ-BEN-05)."""
    supercollider = Variant("supercollider", "in SuperCollider", engine="supercollider")
    if score.supercollider_only:  # it always renders there (REQ-BEN-10, REQ-BEN-12)
        return [supercollider]
    found = [Variant("renoise", "in Renoise", engine="renoise"), supercollider]
    sampled = any(not v.sound.synth for v in score.voices)
    if sampled and not any(v.chopped or v.clips for v in score.voices):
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


def told(score: Score, variant: Variant) -> dict[str, Any]:
    """What to hear in a take, and its tempo: the benchmark's unless it has its own
    (REQ-BEN-07)."""
    own = variant.whole or score
    return {"hear": own.hear, "bpm": own.bpm if variant.bpm is None else variant.bpm}


def variant_of(score: Score, name: str) -> tuple[Score, Variant]:
    """The score as this variant makes it, and the variant (for its engine)."""
    found = next((v for v in all_variants(score) if v.name == name), None)
    if found is None:
        names = ", ".join(v.name for v in all_variants(score))
        raise ScoreError(f"{score.id} has no variant {name!r} (have: {names})")
    if found.whole is not None:
        return replace(found.whole, variant=found.name), found
    sounds, gains, params = dict(found.sounds), dict(found.gains), dict(found.params)
    grids, chances, chops = dict(found.grids), dict(found.chances), dict(found.chops)
    strips = dict(found.strips)
    voices = []
    for voice in score.voices:
        sound = sounds.get(voice.name, voice.sound)
        if found.every_voice_synth and not sound.synth:  # a pinned sound gives way too
            sound = Sound(sound.role, sound.words, "auto", sound.pick)
        changed = _params({**dict(voice.params), **dict(params.get(voice.name, ()))})
        played: dict[str, Any] = dict(chances.get(voice.name, ()))
        if voice.name in chops:  # chopped on sixteenths in place of its slices (REQ-BEN-27)
            played |= {"slices": (), "chop": chops[voice.name]}
        voices.append(
            replace(
                voice,
                sound=sound,
                grid=grids.get(voice.name, voice.grid),
                gain_db=gains.get(voice.name, voice.gain_db),
                params=changed,
                strip=strips.get(voice.name, voice.strip),
                **played,
            )
        )
    sidechain = _changed_sidechain(score.sidechain, found)
    feel = found.feel or score.feel
    mastering = score.mastering
    if found.mastering is not None:  # its own master: a streaming one, say (REQ-MST-06)
        assert mastering is not None  # noqa: S101 - it replaces the score's (REQ-MST-06)
        # Its compressor and its Maximizer are measured together, so it has one only if
        # it says so (REQ-MST-01); its low end stays the score's unless it sets another.
        own = found.mastering
        mastering = replace(own, mono_below=own.mono_below or mastering.mono_below)
        mastering = mastering if score.excerpt is None else _of_a_part(mastering)
    changed_score = replace(
        score,
        voices=tuple(voices),
        variant=found.name,
        sidechain=sidechain,
        feel=feel,
        seed=score.seed if found.seed is None else found.seed,
        chance=score.chance if found.chance is None else found.chance,
        mastering=mastering,
        bpm=score.bpm if found.bpm is None else found.bpm,
        sends=found.sends or score.sends,
    )
    return _variant_checked(score, _variant_thrown(changed_score, found), found), found


def _variant_thrown(score: Score, variant: Variant) -> Score:
    """The score with each send a variant's ``throws`` names open on its steps
    (REQ-MIX-07), timed at the variant's own tempo."""
    throws = dict(variant.throws)
    if not throws:
        return score
    try:
        voices = tuple(
            _thrown(score, v, dict(throws[v.name])) if v.name in throws else v for v in score.voices
        )
    except MixError as exc:
        raise ScoreError(f"variant {variant.name}: {exc}") from exc
    return replace(score, voices=voices)


def _variant_checked(score: Score, changed: Score, variant: Variant) -> Score:
    """A variant's score, once what it changes is checked against the score's
    own: a tempo only for a benchmark that plays no recording's bars, a mix
    only for a score without one, and every roll at the variant's tempo."""
    where = f"{score.id}: variant {variant.name}"
    if variant.bpm is not None and any(cueable(v) for v in score.voices):
        raise ScoreError(f"{where} changes the tempo, but a recording's bars keep their own")
    if variant.mixes:
        if score.mixed:
            raise ScoreError(f"{where} gives the score a mix, and it has one of its own")
        _check_mix(changed)
    for voice in changed.voices:
        _check_slices(changed, voice)
        _check_rolls(changed, voice)
    return changed
