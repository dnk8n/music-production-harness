"""Surge XT's sounds, explored outside Renoise (spec/components/renoise.md: REQ-REN-14).

Runs on Dean's Mac, in a worktree, through pedalboard (a JUCE host for Python):

    uv run --with pedalboard==0.9.26 python scripts/surge_lab.py [--block BM-LTFS-01]
        [--voices bass,stabs] [--per-voice 6] [--variants 4] [--wild 2] [--limit N]
        [--fit-budget 1500] [--fit-knobs 24] [--fit-starts 2] [--seed 1]
        [--target BM-LTDJ-01]

1. Survey: every patch Surge XT installed plays a probe note (C3, held for a
   second), and the lab measures it: its level, attack, sustain, release,
   brightness, noise, movement, low end and stereo width. The measurements are
   kept in survey.json and reused for a patch file that hasn't changed.
2. Cast: for each of the block's voices, the patches whose category suits it
   and whose measurements fit it, picked to differ from each other, best first.
   A voice with a match file (the horn's is the song's own horn; the kit's
   are drums from Dean's library) has them ranked by the matcher's distance
   to its reference (REQ-MAT-03) when the reference is on this computer.
3. Vary: on each voice's best patches, Surge XT's own dimensions (oscillator
   and filter models, waveshapers, effects, and the amp envelope for a drum)
   turned a few at a time. A variant that sounds different from its patch and
   still suits the voice is kept. Wild ones turn more of them at once, among
   every dimension the lab knows (filter cutoff and resonance, drive, unison,
   feedback, modulation rates too), and only have to sound different: Dean
   asked to explore Surge XT without holding back (2026-11-29).
4. Fit (a voice with a match file): from the patches closest to its
   reference, every knob of scene A and of the effects turned a little either
   way to hear which change the sound most, then those searched together by
   differential evolution for the patch closest to the reference, as the
   matcher hears it (REQ-MAT-03, in stereo, so space counts). The patch as it
   came is heard twice, to know how much its own play wanders: a knob counts
   only when its nudges move the sound further than that. The search starts
   from the patch as it came, the nudges that came closer, and patches around
   it. The matcher hears every try at the reference's level, so a try that
   fades 20 dB under the patch as it came counts as far as can be: fits had
   faded to silence unheard. --fit-budget 0 skips it. The note a patch plays
   is part of its fit: a drum is heard from three octaves under the lab's
   drum note to two over, a melodic voice an octave or two either way of
   its written pitch, and each patch plays where it comes closest, as the
   score's `transpose` then plays it. The patch the block's score plays now
   is heard too, as it is and moved to its closest note, and a fit starts
   from it as well as from the patches closest to the reference.
   With --target BM-ID, each voice is aimed at the sound the same voice
   plays in another benchmark rendered on this computer, such as
   BM-LTDJ-01 for BM-LTFS-01 (Dean, 2026-12-05), instead of a match file:
   its sample, found by its hash in the catalogue, or its synth's one-shot
   from that benchmark's newest render. A voice it hasn't got keeps its
   match file. Such a run makes no variants unless asked, and goes in
   surge-lab/<block>-<target>, so the block's own page keeps its numbers.
5. Audition: each candidate plays the voice's part of the block, alone, at one
   loudness, as an MP3. A page lists them, and lab.json has a recipe for each:
   the patch file it starts from, the knobs it turned in order (what each
   shows, and its raw value), and the parameters that changed in the patch,
   by storage name, so a pick can go into a score as text (REQ-REN-13).
6. Picks: with --picks, and nothing else run, the score's renoise table for
   each candidate Dean picked (REQ-REN-15), from the last run's lab.json,
   ready to go under its voice:

    uv run python scripts/surge_lab.py --block BM-LTFS-01 --picks "bass 3, kick 2"

Everything goes to data_dir/scratch/surge-lab/<block>: nothing it makes goes in
the repo. A run for some voices keeps the candidates an earlier run made for
the others, and the page and lab.json are written after each voice, so a run
that stops keeps the voices it finished. Surge XT runs in a process of its
own: a patch that crashes it plays silence, the lab says so and goes on, and
Surge XT starts again (Surge XT 1.3.4's Ring Modulator took a whole run down
on Dean's Mac, 2026-12-06). Surge XT takes a new state, or a turned knob, on the next block it
processes (Dean's Mac, 2026-11-29), so the lab processes a quarter of a second
of silence after each change before it plays or reads the state back. A knob
that picks a type is turned first, and a block processed before the rest:
Surge XT gives an oscillator or an effect the new type's own settings on the
next block it processes, and a filter, turned even to the type it has, takes
back the subtype Surge XT last remembered for that type. So the lab turns only
the knobs that move.
"""

from __future__ import annotations

import argparse
import bisect
import contextlib
import hashlib
import html
import json
import math
import multiprocessing
import random
import re
import signal
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np
import pyloudnorm

from mph import config, proc
from mph.bench import audio, feedback, levels, projects, render, sc, score
from mph.config import Config
from mph.proc import Runner
from mph.renoise import surge

if TYPE_CHECKING:  # librosa and scipy load only when a run matches
    from multiprocessing.connection import Connection

    from mph.match.matchfile import Match
    from mph.match.views import Sound

RATE = 48000
SURGE_DATA = surge.DATA
PATCH_FOLDERS = ("patches_factory", "patches_3rdparty")
PLUGIN = "/Library/Audio/Plug-Ins/VST3/Surge XT.vst3"
PLUGIN_NAME = "Surge XT"  # as Renoise lists it, for a score's renoise table
SETTLE_S = 0.25  # Surge XT takes a new state on the next block it processes
CRASH_S = 600.0  # a call Surge XT's process hasn't answered by then counts as a crash
JOIN_S = 10.0  # how long a crashed Surge XT's process gets to end
LEFT_OUT_AFTER = 5  # crashes of one patch's turned states before its knobs are left alone
PROBE = 48  # C3
PROBE_HELD_S = 1.0
PROBE_TAIL_S = 1.5
PROBE_VELOCITY = 100
HIT = 60  # a drum is played at middle C, as the Renoise take plays a hit (REQ-REN-13)
CONTINUOUS = 200  # a parameter that shows this many values or more is continuous
PLAIN_VELOCITY = 0.75  # a plain note's velocity against an accented one's (REQ-REN-13)
HOP_S = 0.005  # the level is measured every 5 ms
SILENT_DB = -60.0
RELEASED_DB = -40.0  # the release ends this far under the loudest
LOUD_DB = -20.0  # frames this close to the loudest count for the spectrum
FFT = 2048
LOW_HZ = 150.0
HEARD_HZ = (30.0, 16000.0)  # the band noise is measured in
AUDITION_BARS = 8
TAIL_S = 2.0
LOUDNESS_LUFS = -18.0
PEAK_DBFS = -1.0
POOL = 48  # the best-fitting patches a voice's picks are chosen from
TRIES = 40  # variants tried for each voice, half of them wild when wild ones are asked for
DIFFERENT = 1.0  # how far a variant must sound from its patch, in measurements' spread
SUITS = 0.35  # the fit a variant, or a drum from any category, must keep
FIT_BUDGET = 1500  # renders a fit searches with, for each patch it starts from
FIT_KNOBS = 24  # the knobs a fit turns: those that change the sound most
FIT_STARTS = 2  # the patches closest to the song's that a fit starts from
FIT_POPULATION = 3  # a generation's candidates, for each knob turned
SPREAD = 0.15  # a fit's first patches lie around the patch as it came, this far either way
MOVED = 0.1  # and each choice is on another of its steps this often
SCREEN_STEP = 0.3  # how far a continuous knob is turned either way, to hear what it does
APART = 0.1  # two fits differ by at least this (RMS of their knobs) to both be kept
DRUM_OCTAVES = (-36, -24, -12, 0, 12, 24)  # a drum is heard an octave apart first...
DRUM_NEAR = 6  # ...then each semitone this near the closest octave
MELODIC_SHIFTS = (-24, -12, 0, 12, 24)  # a melodic voice moves by octaves: it stays in key
SAMPLE_SPAN_S = 1.0  # a target's drum sample is heard for at most this long
ONESHOT_SPAN_S = 8.0  # and a synth's one-shot
FITS_KEPT = 3
QUIETER_DB = 20.0  # a try this far under its patch's hit loudness as it came has faded
FADED = 1e9  # ... and is as far from the reference as can be (finite, for the search's sums)
MIN_POPULATION = 5  # what differential evolution needs to breed
# A fit leaves alone what sets the pitch, how notes are played, the routing,
# and the overall level (a candidate is heard at the song's level anyway).
LEFT_ALONE = frozenset(
    {"pitch", "octave", "keytrack", "velocity", "polyphony", "portamento", "split", "mute",
     "solo", "bypass", "disable", "active", "mode", "routing"}
)  # fmt: skip
KEPT_LEVELS = frozenset({"global volume", "a volume"})
UNASSIGNED = re.compile(r"M\d+: -")  # a macro nothing is assigned to
MP3_BITRATE = "192k"
FFMPEG_TIMEOUT_S = 120.0

# What a voice's sound measures when it suits it: (measurement, lowest, highest).
Ranges = tuple[tuple[str, float, float], ...]
LOGGED = {"attack_s", "release_s", "centroid_hz"}  # compared in octaves
SCALES = {"sustain_db": 12.0, "flatness": 0.25, "low": 0.25, "movement": 0.25, "width": 0.5}

# Surge XT's dimensions, by the words in its parameters' names (Renoise and
# pedalboard both name them "A Osc 1 Type", "FX A1 FX Type" and so on).
MODELS = (("osc", "type"), ("filter", "type"), ("filter", "subtype"), ("waveshaper", "type"))
EFFECTS = (("fx", "type"),)
SHAPES = (("amp", "eg", "decay"), ("amp", "eg", "release"), ("amp", "eg", "attack"))
CHARACTER = (
    ("filter", "cutoff"), ("filter", "resonance"), ("waveshaper", "drive"), ("feedback",),
    ("unison", "detune"), ("unison", "voices"), ("lfo", "rate"), ("osc", "shape"), ("drift",),
)  # fmt: skip
WILD = MODELS + EFFECTS + SHAPES + CHARACTER  # a wild variant may turn any of these
REFUSED = ("audio in", "vocoder")  # values a variant mustn't turn to: they need an input


@dataclass(frozen=True, slots=True)
class Role:
    """What suits a voice: words in a patch's category or folders, the
    measurements that fit it, and the dimensions its variants turn."""

    kinds: tuple[str, ...]
    ranges: Ranges
    drum: bool = False
    turns: tuple[tuple[str, ...], ...] = MODELS + EFFECTS


# The measurements that suit each voice, lowest..highest ("." for any).
FITS = """
voice    attack_s   sustain_db  release_s  centroid_hz  flatness  low      width
kick     0..0.01    .           0.08..0.6  40..400      0..0.3    0.35..1  .
clap     0..0.02    .           0.05..0.6  700..4000    0.2..1    .        .
chh      0..0.01    .           0.02..0.25 4500..15000  0.3..1    .        .
ohh      0..0.01    .           0.2..1     4000..15000  0.3..1    .        .
ride     0..0.01    .           0.4..2.5   3000..12000  0.1..0.8  .        .
rim      0..0.005   .           0.01..0.2  400..3500    0..0.4    .        .
shaker   0..0.03    .           0.03..0.3  4000..13000  0.4..1    .        .
bass     0..0.03    .           .          80..1500     0..0.2    0.15..1  .
stabs    0..0.015   -60..-3     .          300..4000    0..0.25   .        .
organ    0..0.03    -9..0       .          300..4000    0..0.2    .        .
strings  0.03..0.8  -6..0       .          300..5000    0..0.3    .        0.15..2
horn     0.01..0.3  -6..0       .          300..3000    0..0.2    .        .
"""
DRUMS = ("perc", "drum", "kit", "fx")
KINDS = {
    "kick": (*DRUMS, "kick", "bd"),
    "clap": (*DRUMS, "clap", "snare"),
    "chh": (*DRUMS, "hat", "hh", "cymbal"),
    "ohh": (*DRUMS, "hat", "hh", "cymbal"),
    "ride": (*DRUMS, "ride", "cymbal", "bell"),
    "rim": (*DRUMS, "rim", "wood", "click", "block"),
    "shaker": (*DRUMS, "shak", "maraca"),
    "bass": ("bass",),
    "stabs": ("chord", "key", "pluck", "poly", "stab", "organ"),
    "organ": ("organ", "key", "poly", "chord"),
    "strings": ("pad", "string", "poly", "ensemble"),
    "horn": ("brass", "wind", "lead", "horn"),
}


def roles(table: str = FITS) -> dict[str, Role]:
    """Each voice's role, from FITS and KINDS; a drum's variants turn its amp envelope too."""
    header, *rows = [line.split() for line in table.strip().splitlines()]
    found = {}
    for voice, *cells in rows:
        ranges = tuple(
            (name, *(float(v) for v in cell.split("..")))
            for name, cell in zip(header[1:], cells, strict=True)
            if cell != "."
        )
        drum = KINDS[voice][: len(DRUMS)] == DRUMS
        turns = MODELS + EFFECTS + (SHAPES if drum else ())
        found[voice] = Role(KINDS[voice], ranges, drum, turns)  # type: ignore[arg-type]
    return found


ROLES = roles()
PARTS = {"strings": ("strings_a", "strings_b")}  # a lab voice that plays several of the score's


@dataclass(frozen=True, slots=True)
class Note:
    pitch: int  # MIDI
    at_s: float
    length_s: float
    velocity: int  # 1 to 127


@dataclass(frozen=True, slots=True)
class Knob:
    """One of the synth's parameters, as a host sees it."""

    name: str
    steps: int  # 0 for a continuous one
    raw: float  # 0 to 1
    shows: str


class Synth(Protocol):
    """Surge XT as the lab plays it."""

    def load(self, patch: surge.Patch) -> None: ...

    def patch(self) -> surge.Patch: ...

    def play(self, notes: Sequence[Note], seconds: float, rate: int) -> np.ndarray: ...

    def knobs(self) -> list[Knob]: ...

    def turn(self, values: Mapping[str, float]) -> list[Knob]:
        """Each knob turned to its raw value, the types first (see Pedalboard);
        the knobs as they are then, in the order they were turned."""
        ...


class Pedalboard:
    """Surge XT's VST3, hosted by pedalboard (only on the Mac, through uv run --with).

    pedalboard 0.9.26 says every one of Surge XT's parameters is a choice of
    2,147,483,647 steps, and lists 2,080 hidden ones ("MIDI CC 0|0" and on)
    besides its 775 (Dean's Mac, 2026-11-29). Its own parameter dictionary
    leaves the hidden ones out and reads each parameter's values at a
    thousand points, so it is read once, at the start: a parameter with
    fewer than CONTINUOUS values is a choice of that many, and the rest are
    continuous. After that the lab turns knobs through the plug-in's own
    list, which doesn't read them all again; a Surge XT started again after
    a crash (Isolated) is given what the first one read. It settles at the
    rate it last played at, so a fit whose reference isn't at RATE doesn't
    switch Surge XT between two rates for every try."""

    def __init__(self, path: str = PLUGIN, steps: Mapping[str, int] | None = None) -> None:
        import pedalboard  # noqa: PLC0415

        self.plugin = pedalboard.load_plugin(path)
        self.rate = RATE
        if steps is None:
            steps = {}
            for listed in self.plugin.parameters.values():
                values = list(getattr(listed, "valid_values", None) or ())
                steps[str(listed.name)] = len(values) if 1 < len(values) < CONTINUOUS else 0
        self.steps: dict[str, int] = dict(steps)
        self.params = {p.name: p for p in self.plugin._parameters if p.name in self.steps}

    def _settle(self) -> None:
        rate = self.rate
        try:
            self.plugin([], duration=SETTLE_S, sample_rate=rate, num_channels=2)
        except TypeError:  # no MIDI at all: a block of silence in, as an effect takes it
            self.plugin.process(np.zeros((2, round(SETTLE_S * rate)), np.float32), rate)

    def load(self, patch: surge.Patch) -> None:
        self.plugin.raw_state = surge.host_state(self.plugin.raw_state, patch)
        self._settle()

    def patch(self) -> surge.Patch:
        return surge.host_patch(self.plugin.raw_state)

    def play(self, notes: Sequence[Note], seconds: float, rate: int) -> np.ndarray:
        self.rate = rate
        self._settle()
        played = self.plugin(midi(notes), duration=seconds, sample_rate=rate, num_channels=2)
        return np.ascontiguousarray(np.asarray(played, dtype=np.float32).T)

    def knobs(self) -> list[Knob]:
        return [
            Knob(name, self.steps[name], float(p.raw_value), p.string_value)
            for name, p in self.params.items()
        ]

    def turn(self, values: Mapping[str, float]) -> list[Knob]:
        """Surge XT gives an oscillator or an effect a new type's own settings
        on the next block it processes, which would undo the unit's other
        knobs turned with it, so the types are turned and a block processed
        first, then the rest."""
        order = in_turning_order(values)
        types = [name for name in order if model(name)]
        for batch in (types, order[len(types) :]):
            for name in batch:
                self.params[name].raw_value = values[name]
            if batch:
                self._settle()
        now = {k.name: k for k in self.knobs()}
        return [now[name] for name in order]


def midi(notes: Sequence[Note]) -> list[tuple[bytes, float]]:
    """Note-ons and note-offs with their times, a note-off first where both fall."""
    found = [(n.at_s, 1, bytes([0x90, n.pitch, n.velocity])) for n in notes]
    found += [(n.at_s + n.length_s, 0, bytes([0x80, n.pitch, 0])) for n in notes]
    return [(message, at) for at, _, message in sorted(found)]


# --- Surge XT in a process of its own ----------------------------------------------


class Crashed(Exception):
    """Surge XT's process ended, or stopped answering, while it worked."""


def serve(
    conn: Connection, make: Callable[[dict[str, int] | None], Synth], steps: dict[str, int] | None
) -> None:
    """Surge XT's own process (see Isolated): it makes the synth, sends each
    knob's steps, then does what it's asked until the lab closes the pipe. An
    error goes back to the lab, to be raised there as if the call were made
    there."""
    try:
        synth = make(steps)
        conn.send(getattr(synth, "steps", {}))
        while True:
            try:
                call, args = conn.recv()
            except EOFError:
                return
            try:
                answer: tuple[bool, object] = (True, getattr(synth, call)(*args))
            except Exception as exc:  # raised again in the lab
                answer = (False, exc)
            try:
                conn.send(answer)
            except Exception as exc:  # an answer that won't pickle
                conn.send((False, RuntimeError(f"{type(exc).__name__}: {exc}")))
    finally:
        conn.close()


class Isolated:
    """Surge XT in a process of its own, so a crash costs a sound, not the run.

    Surge XT 1.3.4 can bring its host down: its Ring Modulator read past its
    memory while the lab heard the clap's candidates, a bus error that ended
    the run (Dean's Mac, 2026-12-06), and a crash in native code can't be
    caught in the process it happens in. Here a call that ends Surge XT's
    process, or that it doesn't answer within CRASH_S, starts Surge XT
    again, and the patch it was on plays silence until another loads, so the
    lab hears it as silent or faded. A patch that crashed as it came is left
    out for the rest of the run. One whose turned states crashed
    LEFT_OUT_AFTER times still plays as it came, but its knobs are left
    alone: a turn plays silence. Each crash is said, with the patch's name."""

    def __init__(
        self, make: Callable[[dict[str, int] | None], Synth], *,
        say: Callable[[str], None] | None = None, context: Any = None,
    ) -> None:  # fmt: skip
        self.make, self.say = make, say or tell
        self.context = context or multiprocessing.get_context("spawn")
        self.steps: dict[str, int] | None = None
        self.loaded: surge.Patch | None = None
        self.turned = False  # a knob was turned since the patch loaded
        self.broken = False  # Surge XT crashed since the patch loaded
        self.crashes: Counter[str] = Counter()  # by the patch as it loaded
        self.left_out: set[str] = set()  # patches that crashed as they came
        self.untouched: set[str] = set()  # patches whose turned states crashed too often
        self._start()

    def _start(self) -> None:
        self.conn, child = self.context.Pipe()
        self.worker = self.context.Process(
            target=serve, args=(child, self.make, self.steps), daemon=True
        )
        self.worker.start()
        child.close()
        try:
            self.steps = self._answer()
        except Crashed as exc:
            raise RuntimeError(f"Surge XT wouldn't start: {exc}") from None

    def _answer(self) -> Any:
        try:
            if not self.conn.poll(CRASH_S):
                raise Crashed(f"no answer in {CRASH_S:.0f} s")
            return self.conn.recv()
        except (EOFError, OSError):
            raise Crashed(self._ended()) from None

    def _ended(self) -> str:
        """How Surge XT's process ended, such as SIGBUS for a bus error."""
        self.worker.join(JOIN_S)
        code = self.worker.exitcode
        if code is None:
            return "its process stopped answering"
        if code < 0:
            with contextlib.suppress(ValueError):
                return signal.Signals(-code).name
            return f"signal {-code}"
        return f"exit {code}"

    def _call(self, call: str, *args: object) -> Any:
        try:
            self.conn.send((call, args))
            ok, answer = self._answer()
        except (Crashed, OSError) as exc:  # a pipe that broke as it was written to
            self._crashed(call, str(exc) if isinstance(exc, Crashed) else self._ended())
            raise Crashed from None
        if not ok:
            raise answer
        return answer

    def _crashed(self, doing: str, why: str) -> None:
        if self.worker.is_alive():
            self.worker.kill()
        self.worker.join(JOIN_S)
        self.conn.close()
        key = digest(self.loaded) if self.loaded is not None else ""
        self.crashes[key] += 1
        if not self.turned:
            self.left_out.add(key)
        elif self.crashes[key] >= LEFT_OUT_AFTER:
            self.untouched.add(key)
        self.broken = True
        name = patch_name(self.loaded) if self.loaded is not None else "no patch"
        self.say(
            f"  Surge XT crashed ({why}) on {name}, "
            + ("its knobs turned" if self.turned else "as it came")
            + f", asked to {doing}: started again"
            + (", and the patch is left out" if key in self.left_out else "")
            + (", and its knobs are left alone from now on" if key in self.untouched else "")
        )
        self._start()

    def load(self, patch: surge.Patch) -> None:
        self.loaded, self.turned = patch, False
        self.broken = digest(patch) in self.left_out
        if not self.broken:
            with contextlib.suppress(Crashed):
                self._call("load", patch)

    def patch(self) -> surge.Patch:
        if not self.broken:
            with contextlib.suppress(Crashed):
                found: surge.Patch = self._call("patch")
                return found
        if self.loaded is None:
            raise RuntimeError("Surge XT crashed before a patch loaded")
        return self.loaded

    def play(self, notes: Sequence[Note], seconds: float, rate: int) -> np.ndarray:
        if not self.broken:
            with contextlib.suppress(Crashed):
                played: np.ndarray = self._call("play", list(notes), seconds, rate)
                return played
        return np.zeros((round(seconds * rate), 2), np.float32)

    def knobs(self) -> list[Knob]:
        with contextlib.suppress(Crashed):
            found: list[Knob] = self._call("knobs")  # after a crash, the new Surge XT's
            return found
        return []

    def turn(self, values: Mapping[str, float]) -> list[Knob]:
        self.turned = True
        if self.loaded is not None and digest(self.loaded) in self.untouched:
            self.broken = True  # its turned states crash Surge XT: silence, unasked
        if not self.broken:
            with contextlib.suppress(Crashed):
                found: list[Knob] = self._call("turn", dict(values))
                return found
        steps = self.steps or {}
        return [Knob(n, steps.get(n, 0), values[n], "") for n in in_turning_order(values)]

    def close(self) -> None:
        """Surge XT's process ends once the pipe closes."""
        self.conn.close()
        self.worker.join(JOIN_S)
        if self.worker.is_alive():
            self.worker.kill()


def crashed(synth: Synth) -> bool:
    """Whether Surge XT crashed on the patch loaded last (Isolated says so)."""
    return bool(getattr(synth, "broken", False))


def digest(patch: surge.Patch) -> str:
    return hashlib.blake2b(patch.state(), digest_size=16).hexdigest()


def patch_name(patch: surge.Patch) -> str:
    """A patch's name, as its XML holds it."""
    found = re.search(r'<meta\b[^>]*?\bname="([^"]*)"', patch.xml)
    return html.unescape(found.group(1)) if found else "a patch with no name"


# --- the survey ------------------------------------------------------------------


@dataclass(slots=True)
class Found:
    """One patch file, played and measured."""

    path: str  # from Surge XT's data folder, e.g. "patches_factory/Basses/Fat.fxp"
    name: str
    category: str  # its own category, then its folders, lower case
    source: str  # "factory", or the third-party folder (its author)
    stamp: str  # the file's size and time, to know when it changed
    measures: dict[str, float] = field(default_factory=dict)
    error: str = ""

    @property
    def heard(self) -> bool:
        return not self.error and self.measures.get("level_db", SILENT_DB) > SILENT_DB


def patch_files(data: Path) -> list[Path]:
    return sorted(p for folder in PATCH_FOLDERS for p in (data / folder).rglob("*.fxp"))


def stamp(path: Path) -> str:
    info = path.stat()
    return f"{info.st_size}:{int(info.st_mtime)}"


def describe(path: Path, data: Path) -> tuple[Found, surge.Patch | None]:
    """A patch file's name, category and source, and its patch (None if it won't read)."""
    rel = path.relative_to(data)
    folders = " ".join(rel.parts[1:-1]).lower()
    source = "factory" if rel.parts[0] == PATCH_FOLDERS[0] else rel.parts[1]
    found = Found(rel.as_posix(), path.stem, folders, source, stamp(path))
    try:
        name, patch = surge.read_fxp(path.read_bytes())
    except (OSError, ValueError) as exc:  # SurgeError is a ValueError
        found.error = str(exc)
        return found, None
    own = re.search(r'<meta\b[^>]*?\bcategory="([^"]*)"', patch.xml)
    found.name, found.category = name, f"{own.group(1).lower() if own else ''} {folders}".strip()
    return found, patch


def probe(synth: Synth, rate: int) -> np.ndarray:
    note = Note(PROBE, 0.0, PROBE_HELD_S, PROBE_VELOCITY)
    return synth.play([note], PROBE_HELD_S + PROBE_TAIL_S, rate)


def tell(line: str) -> None:
    """A line of the lab's report, out at once: a run the Mac stops keeps what it said."""
    print(line, flush=True)


def survey(
    synth: Synth,
    data: Path,
    kept: Mapping[str, Found],
    limit: int = 0,
    *,
    say: Callable[[str], None] = tell,
    keep: Callable[[list[Found]], None] = lambda found: None,
) -> list[Found]:
    """Every patch file measured: a file that hasn't changed keeps its
    measurements. Every 100 files, ``keep`` is given what is measured so far,
    so a run that stops keeps its work."""
    files = patch_files(data)[: limit or None]
    found, began = [], time.monotonic()
    for n, path in enumerate(files, start=1):
        rel = path.relative_to(data).as_posix()
        if rel in kept and kept[rel].stamp == stamp(path):
            # A name kept before names were read as Surge XT shows them, not
            # as its XML writes them ("808s &amp; More"), is shown as it should be.
            found.append(replace(kept[rel], name=html.unescape(kept[rel].name)))
            continue
        item, patch = describe(path, data)
        if patch is not None:
            try:
                synth.load(patch)
                item.measures = measure(probe(synth, RATE), RATE, PROBE_HELD_S)
            except Exception as exc:  # one patch must not stop the survey
                item.error = f"{type(exc).__name__}: {exc}"
            if crashed(synth):
                item.error = "Surge XT crashed playing it"
        found.append(item)
        if n % 100 == 0:
            say(f"surveyed {n} of {len(files)} patches in {time.monotonic() - began:.0f} s")
            keep(found)
    return found


# --- measuring -------------------------------------------------------------------


def mono(data: np.ndarray) -> np.ndarray:
    return np.asarray(data.mean(axis=1) if data.ndim > 1 else data, dtype=np.float64)


def envelope(flat: np.ndarray, rate: int) -> np.ndarray:
    hop = max(1, round(HOP_S * rate))
    frames = len(flat) // hop
    if not frames:
        return np.zeros(1)
    level: np.ndarray = np.sqrt(np.mean(flat[: frames * hop].reshape(frames, hop) ** 2, axis=1))
    return level


def spectra(flat: np.ndarray, rate: int) -> tuple[np.ndarray, np.ndarray]:
    """The power spectra of the loud frames (within LOUD_DB of the loudest), and their bins."""
    hop = FFT // 2
    count = max(1, (len(flat) - FFT) // hop + 1)
    padded = np.pad(flat, (0, max(0, FFT - len(flat))))
    frames = np.stack([padded[k * hop : k * hop + FFT] for k in range(count)])
    power = np.abs(np.fft.rfft(frames * np.hanning(FFT), axis=1)) ** 2
    loudness = 10 * np.log10(power.sum(axis=1) + 1e-30)
    loud = power[loudness >= loudness.max() + LOUD_DB]
    return loud, np.fft.rfftfreq(FFT, 1 / rate)


def measure(data: np.ndarray, rate: int, held_s: float) -> dict[str, float]:
    """What a played note measures: level (dBFS), attack (s), sustain (dB under
    its loudest, just before the note-off), release (s after the note-off to
    RELEASED_DB under its loudest), brightness (centroid, Hz), noise (spectral
    flatness, 0 to 1), low end (share of power under LOW_HZ), movement (how much
    the spectrum changes frame to frame, 0 to 1) and width (side over mid)."""
    flat = mono(data)
    level = envelope(flat, rate)
    top = float(level.max())
    if top <= 10 ** (SILENT_DB / 20):
        return {"level_db": SILENT_DB}
    hop_s = max(1, round(HOP_S * rate)) / rate
    off = min(len(level) - 1, max(0, round(held_s / hop_s) - 1))
    after = np.nonzero(level[off:] < top * 10 ** (RELEASED_DB / 20))[0]
    loud, freqs = spectra(flat, rate)
    mean = loud.mean(axis=0) + 1e-30
    audible = (freqs > HEARD_HZ[0]) & (freqs < HEARD_HZ[1])
    return {
        "level_db": audio.db(audio.rms(flat)),
        "attack_s": float(np.argmax(level >= 0.9 * top)) * hop_s,
        "sustain_db": audio.db(float(level[off]) / top) if level[off] > 0 else SILENT_DB,
        "release_s": float(after[0] if after.size else len(level) - off) * hop_s,
        "centroid_hz": float((mean * freqs).sum() / mean.sum()),
        "flatness": float(np.exp(np.mean(np.log(mean[audible]))) / np.mean(mean[audible])),
        "low": float(mean[freqs < LOW_HZ].sum() / mean.sum()),
        "movement": movement(loud),
        "width": width(data),
    }


def movement(loud: np.ndarray) -> float:
    """1 minus the mean likeness (cosine) of each loud frame's spectrum to the next."""
    if len(loud) < 2:  # noqa: PLR2004
        return 0.0
    mags = np.sqrt(loud)
    mags /= np.linalg.norm(mags, axis=1, keepdims=True) + 1e-30
    return float(1 - np.mean(np.sum(mags[1:] * mags[:-1], axis=1)))


def width(data: np.ndarray) -> float:
    if data.ndim < 2 or data.shape[1] < 2:  # noqa: PLR2004
        return 0.0
    mid, side = (data[:, 0] + data[:, 1]) / 2, (data[:, 0] - data[:, 1]) / 2
    return float(audio.rms(side) / max(audio.rms(mid), 1e-12))


def fit(role: Role, measures: Mapping[str, float]) -> float:
    """How well measurements suit a voice: 1 inside every range, less the further out."""
    penalty = 0.0
    for name, lowest, highest in role.ranges:
        value, low, high = measures.get(name, 0.0), lowest, highest
        if name in LOGGED:
            floor = 1e-3 if name != "centroid_hz" else 1.0
            value, low, high = (math.log2(max(v, floor)) for v in (value, low, high))
            penalty += max(0.0, low - value, value - high)
        else:
            penalty += max(0.0, low - value, value - high) / SCALES[name]
    return math.exp(-penalty)


def point(measures: Mapping[str, float]) -> np.ndarray:
    """Measurements as a point, each in a unit where a step is about as far to the ear."""
    return np.array(
        [
            math.log2(measures.get("attack_s", 0.0) + 1e-3),
            measures.get("sustain_db", SILENT_DB) / SCALES["sustain_db"],
            math.log2(measures.get("release_s", 0.0) + 1e-2),
            math.log2(max(measures.get("centroid_hz", 1.0), 1.0)),
            measures.get("flatness", 0.0) / SCALES["flatness"],
            measures.get("low", 0.0) / SCALES["low"],
            measures.get("movement", 0.0) / SCALES["movement"],
            measures.get("width", 0.0) / SCALES["width"],
        ]
    )


# --- casting ---------------------------------------------------------------------


def suits(role: Role, found: Found) -> bool:
    """A patch named for the voice's kind of sound, or a drum's that measures
    like it: a drum folder alone doesn't make a kick a hat."""
    words = f"{found.category} {found.path.lower().removesuffix('.fxp')}"  # "fx" isn't ".fxp"
    kinds = role.kinds[len(DRUMS) :] if role.drum else role.kinds
    named = any(kind in words for kind in kinds)
    return named or (role.drum and fit(role, found.measures) >= SUITS)


def diverse(ranked: Sequence[Found], role: Role, count: int) -> list[Found]:
    """Up to ``count`` of ``ranked``: the first, then each time the one furthest
    from those picked, nearer the front counting for more."""
    if not ranked:
        return []
    points = {id(f): point(f.measures) for f in ranked}
    picks = [ranked[0]]
    while len(picks) < min(count, len(ranked)):
        rest = [f for f in ranked if all(f is not p for p in picks)]

        def far(f: Found) -> float:
            gap = min(float(np.linalg.norm(points[id(f)] - points[id(p)])) for p in picks)
            return gap * (0.5 + fit(role, f.measures))

        picks.append(max(rest, key=far))
    return picks


def cast(
    role: Role, found: Sequence[Found], count: int, closeness: Mapping[str, float] | None = None
) -> list[Found]:
    """A voice's patches: suited, heard, the best fitting (or the closest to its
    reference), then picked to differ."""
    pool = [f for f in found if f.heard and suits(role, f)]
    if closeness:
        pool = sorted((f for f in pool if f.path in closeness), key=lambda f: closeness[f.path])
    else:
        pool.sort(key=lambda f: -fit(role, f.measures))
    return diverse(pool[:POOL], role, count)


# --- the block's parts -------------------------------------------------------------


def velocity(event: score.Event, plain: float) -> int:
    return max(1, min(127, round(127 * event.velocity * (1.0 if event.accent else plain))))


def notes_of(loaded: score.Score, events: Sequence[score.Event], name: str) -> list[Note]:
    """A voice's notes as the Renoise take plays them (REQ-REN-13): a chord's
    notes together, a plain note softer than an accented one, a tied note held
    until just after the next starts, and a hit at middle C."""
    own = sorted((e for e in events if e.voice == name), key=lambda e: e.time_s)
    voice = loaded.voice(name)
    shape = voice.chord or (0,)
    plain = PLAIN_VELOCITY if any(e.accent for e in own) else 1.0
    found = []
    for n, event in enumerate(own):
        length = event.length_s or loaded.beat_s / 4
        if event.tie and n + 1 < len(own):
            length = own[n + 1].time_s - event.time_s + 0.01
        pitches = [event.pitch + above for above in shape] if event.pitch else [HIT]
        found += [Note(p, event.time_s, length, velocity(event, plain)) for p in pitches]
    return found


def part(
    loaded: score.Score, events: Sequence[score.Event], voice: str
) -> tuple[list[Note], float]:
    """A lab voice's notes over up to AUDITION_BARS from the first bar it plays
    in, starting at 0, and how long to play them for (with a tail)."""
    names = [n for n in PARTS.get(voice, (voice,)) if any(v.name == n for v in loaded.voices)]
    notes = sorted(
        (n for name in names for n in notes_of(loaded, events, name)), key=lambda n: n.at_s
    )
    if not notes:
        return [], 0.0
    bar_s = 4 * loaded.beat_s
    start = math.floor(notes[0].at_s / bar_s + 1e-9) * bar_s
    end = start + AUDITION_BARS * bar_s
    kept = [replace(n, at_s=n.at_s - start) for n in notes if n.at_s < end]
    last = max(n.at_s + n.length_s for n in kept)
    return kept, min(last, end - start) + TAIL_S


# --- variants ----------------------------------------------------------------------


def words(name: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", name.lower()))


model = surge.picks_type  # the Renoise take turns a recipe the same way (REQ-REN-15)
in_turning_order = surge.in_turning_order


def scene_b(name: str) -> bool:
    """A knob of scene B or its effects, which a patch in one scene doesn't play."""
    return bool(re.match(r"(b |fx b\d)", name.lower()))


def dimensions(role: Role, knobs: Sequence[Knob]) -> dict[tuple[str, ...], list[Knob]]:
    """The synth's knobs for each dimension a voice's variants turn, scene B's left out."""
    found: dict[tuple[str, ...], list[Knob]] = {}
    for turn in role.turns:
        hits = [k for k in knobs if set(turn) <= words(k.name) and not scene_b(k.name)]
        if hits:
            found[turn] = hits
    return found


def new_value(knob: Knob, rng: random.Random) -> float:
    """Somewhere else for a knob: another of a choice's steps, or anywhere on a continuous one."""
    if knob.steps > 1:
        now = round(knob.raw * (knob.steps - 1))
        step = rng.randrange(knob.steps - 1)
        return (step + (step >= now)) / (knob.steps - 1)  # any step but the one it's on
    return rng.random()


def refused(turned: Iterable[Knob]) -> bool:
    return any(k.shows.strip().lower().startswith(REFUSED) for k in turned if k.steps > 1)


@dataclass(slots=True)
class Variant:
    base: Found
    turned: list[Knob]
    measures: dict[str, float]
    changes: dict[str, str]  # from the patch as Surge XT writes it back
    patch: surge.Patch  # the variant, as Surge XT writes it


def try_variant(
    synth: Synth, base: Found, *, dims: Mapping[tuple[str, ...], list[Knob]], most: int,
    rng: random.Random,
) -> Variant | None:  # fmt: skip
    """The loaded patch with one to ``most`` of its dimensions turned,
    measured; None when it turned to something refused or went silent."""
    loaded = synth.patch()
    chosen = rng.sample(sorted(dims), k=min(len(dims), rng.randint(1, most)))
    knobs = [rng.choice(dims[d]) for d in chosen]
    turned = synth.turn({k.name: new_value(k, rng) for k in knobs})
    if refused(turned):
        return None
    measures = measure(probe(synth, RATE), RATE, PROBE_HELD_S)
    if measures["level_db"] <= SILENT_DB:
        return None
    made = synth.patch()
    return Variant(base, turned, measures, surge.changes(loaded, made), made)


def vary(
    synth: Synth, role: Role, bases: Sequence[Found], patches: Mapping[str, surge.Patch], *,
    count: int, wild: int, rng: random.Random,
) -> tuple[list[Variant], list[Variant]]:  # fmt: skip
    """Variants of a voice's best patches that sound different from their
    patch, each lot picked to differ: up to ``count`` that turn the voice's
    own dimensions and still suit it, and up to ``wild`` that turn up to four
    of every dimension the lab knows and needn't suit it."""
    if not bases or not count + wild:
        return [], []
    suited: list[Variant] = []
    strange: list[Variant] = []
    for n in range(TRIES):
        base, free = bases[n % len(bases)], bool(wild and (not count or n % 2))
        synth.load(patches[base.path])
        dims = dimensions(replace(role, turns=WILD) if free else role, synth.knobs())
        most = 4 if free else 3
        variant = try_variant(synth, base, dims=dims, most=most, rng=rng) if dims else None
        if variant is None or not variant.changes:
            continue
        apart = float(np.linalg.norm(point(variant.measures) - point(base.measures)))
        if apart >= DIFFERENT and (free or fit(role, variant.measures) >= SUITS):
            (strange if free else suited).append(variant)
    return pick_variants(suited, role, count), pick_variants(strange, role, wild)


def pick_variants(kept: Sequence[Variant], role: Role, count: int) -> list[Variant]:
    as_found = [Found(f"{v.base.path}#{n}", "", "", "", "", v.measures) for n, v in enumerate(kept)]
    chosen = {
        f.path for f in diverse(sorted(as_found, key=lambda f: -fit(role, f.measures)), role, count)
    }
    return [v for n, v in enumerate(kept) if f"{v.base.path}#{n}" in chosen]


# --- a voice against its reference ----------------------------------------------------


@dataclass(slots=True)
class Ear:
    """A voice's reference, such as the song's own horn, as the matcher hears
    it (REQ-MAT-03, in stereo), and the synth's patch heard against it,
    played as the match plays it (a drum at the note the lab plays drums at),
    moved by ``shift`` semitones unless a hearing says otherwise."""

    synth: Synth
    match: Match
    rate: int
    reference: Sound
    rms: float
    notes: list[Note]
    drum: bool = False
    shift: int = 0

    @classmethod
    def of(cls, cfg: Config, synth: Synth, match_path: Path, *, drum: bool = False) -> Ear:
        """The match's reference, read on this computer (MatchError if it isn't here)."""
        from mph.match import matchfile  # noqa: PLC0415 - librosa, only when matching

        return cls.hearing(cfg, synth, matchfile.load(match_path), drum=drum)

    @classmethod
    def hearing(cls, cfg: Config, synth: Synth, match: Match, *, drum: bool = False) -> Ear:
        """``match``'s reference, read on this computer (MatchError if it isn't here)."""
        from mph.match import fit as fitting  # noqa: PLC0415 - librosa, only when matching
        from mph.match import views  # noqa: PLC0415

        span = fitting.reference_span(cfg, match)
        pitches = (
            [HIT] if drum else [round(69 + 12 * math.log2(hz / 440)) for hz in match.play.notes]
        )
        notes = [Note(p, match.play.at_s, match.play.length_s, PROBE_VELOCITY) for p in pitches]
        seen = views.look(span.audio, span.rate, match.play.notes)
        return cls(synth, match, span.rate, seen, views.rms_of(span.audio), notes, drum)

    def hear(self, shift: int | None = None) -> tuple[dict[str, float], float]:
        """The loaded patch's distance to the song's in each view, unscaled,
        and its hit loudness as it played (REQ-BEN-09), in dB."""
        from mph.match import views  # noqa: PLC0415

        notes = shifted(self.notes, self.shift if shift is None else shift)
        played = self.synth.play(notes, self.match.reference.length_s, self.rate)
        level = views.scaled_to(played, self.rms)  # as the matcher hears a candidate
        heard = views.look(level, self.rate, self.match.play.notes)
        return views.distances(self.reference, heard), levels.hit_loudness(played, self.rate)

    def raw(self, shift: int | None = None) -> dict[str, float]:
        """The loaded patch's distance to the song's in each view, unscaled."""
        return self.hear(shift)[0]

    def total(self, raw: Mapping[str, float], scales: Mapping[str, float]) -> float:
        from mph.match import views  # noqa: PLC0415

        return views.total(raw, scales, dict(self.match.weights))


def shifted(notes: Sequence[Note], semitones: int) -> list[Note]:
    """``notes`` moved by ``semitones``, as a score's ``transpose`` moves them (REQ-REN-15)."""
    return [replace(n, pitch=min(127, max(0, n.pitch + semitones))) for n in notes]


def closest_shift(
    ear: Ear, scales: Mapping[str, float] | None = None
) -> tuple[int, dict[str, float]]:
    """Where the loaded patch comes closest to the reference: how many
    semitones its notes move, and its distances there, unscaled. The shifts
    are weighed on ``scales``, the voice's, or on this patch's own (each
    view's median over its shifts) when there are none yet."""
    heard = heard_shifts(ear)
    best = closest_of(ear, heard, scales)
    return best, heard[best]


def heard_shifts(ear: Ear) -> dict[int, dict[str, float]]:
    """The loaded patch's distances, unscaled, at each shift it is heard at:
    a drum from three octaves down to two up, an octave apart and then a
    semitone apart near the closest; a melodic voice by octaves, so it stays
    in the key. One that plays QUIETER_DB under the loudest of them isn't
    counted: a patch can fall silent out of its keys' range."""
    heard = {s: ear.hear(s) for s in (DRUM_OCTAVES if ear.drum else MELODIC_SHIFTS)}
    if ear.drum:
        near = closest_of(ear, _counted(heard))
        lowest, highest = DRUM_OCTAVES[0], DRUM_OCTAVES[-1]
        for s in range(max(lowest, near - DRUM_NEAR), min(highest, near + DRUM_NEAR) + 1):
            if s not in heard:
                heard[s] = ear.hear(s)
    return _counted(heard)


def _counted(heard: Mapping[int, tuple[dict[str, float], float]]) -> dict[int, dict[str, float]]:
    loudest = max(loudness for _, loudness in heard.values())
    return {s: raw for s, (raw, loudness) in heard.items() if loudness >= loudest - QUIETER_DB}


def closest_of(
    ear: Ear, heard: Mapping[int, Mapping[str, float]], scales: Mapping[str, float] | None = None
) -> int:
    """The shift of ``heard`` whose distance is least on ``scales``, or on
    their own medians; the smaller move where two tie."""
    from mph.match import views  # noqa: PLC0415

    scales = scales or views.scales_of([dict(raw) for raw in heard.values()])
    return min(heard, key=lambda s: (ear.total(heard[s], scales), abs(s)))


def closeness_to_reference(
    ear: Ear, role: Role, found: Sequence[Found], *, patches: Callable[[str], surge.Patch]
) -> tuple[dict[str, float], dict[str, float], dict[str, int]]:
    """Each suitable patch's distance to the voice's reference, at the note
    where it comes closest, for the best fitting POOL of them; the scale of
    each view (its median over them, REQ-MAT-03); and each one's shift."""
    from mph.match import views  # noqa: PLC0415

    pool = sorted(
        (f for f in found if f.heard and suits(role, f)), key=lambda f: -fit(role, f.measures)
    )
    heard, raws, shift_of = {}, {}, {}
    for item in pool[:POOL]:
        ear.synth.load(patches(item.path))
        every = heard_shifts(ear)
        if not crashed(ear.synth):  # a patch that crashed Surge XT is left out
            heard[item.path] = every
            raws[item.path] = every[closest_of(ear, every)]
    scales = views.scales_of(list(raws.values())) if raws else {}
    for path, every in heard.items():  # each patch's notes, on the scale they're shown on
        shift_of[path] = closest_of(ear, every, scales)
        raws[path] = every[shift_of[path]]
    return {path: ear.total(raw, scales) for path, raw in raws.items()}, scales, shift_of


# --- fitting a patch to the song's sound ------------------------------------------------


@dataclass(slots=True)
class Fitted:
    """A patch fitted to the song's sound, and how close it came."""

    base: Found
    turned: list[str]  # the knobs the fit moved, by Surge XT's names, in turning order
    distance: float  # to the song's, each view scaled as the fit scaled it
    start: float  # the patch as it came, on the same scale
    views: dict[str, float]  # the distance in each view, scaled and weighted
    patch: surge.Patch
    changes: dict[str, str]  # from the patch as Surge XT writes it back
    # Each knob it moved as it was turned: (name, what it showed, raw value).
    # pedalboard's readout after a patch loads is stale (#81), so these are
    # read as they turn, not afterwards.
    knobs: list[tuple[str, str, float]] = field(default_factory=list)
    floor: float = -math.inf  # a hit loudness under this has faded (QUIETER_DB under the patch's)


def eligible(knobs: Sequence[Knob]) -> list[Knob]:
    """The knobs a fit may turn: scene A's and its effects', not pitch, play,
    routing, the overall level or a macro nothing is assigned to ("M3: -")."""
    return [
        k
        for k in knobs
        if not scene_b(k.name)
        and k.name.lower() not in KEPT_LEVELS
        and not words(k.name) & LEFT_ALONE
        and not UNASSIGNED.fullmatch(k.name)
    ]


def setting(knob: Knob, x: float) -> float:
    """Where a search value from 0 to 1 puts a knob: a choice snapped to one of its steps."""
    if knob.steps > 1:
        return round(x * (knob.steps - 1)) / (knob.steps - 1)
    return min(1.0, max(0.0, x))


def moves(knob: Knob, x: float) -> bool:
    """Whether a search value puts a knob anywhere but where the patch has it:
    on another step, for a choice."""
    if knob.steps > 1:
        return round(x * (knob.steps - 1)) != round(knob.raw * (knob.steps - 1))
    return setting(knob, x) != knob.raw


def turns(knobs: Sequence[Knob], x: Sequence[float]) -> dict[str, float]:
    """The knobs a search value moves, at their settings, the types first.
    A knob turned to where it is isn't left as it was in Surge XT: a filter's
    type, turned even to the type it has, takes back the subtype Surge XT
    last remembered for that type, which needn't be the patch's."""
    moved = {k.name: setting(k, float(v)) for k, v in zip(knobs, x, strict=True) if moves(k, v)}
    return {name: moved[name] for name in in_turning_order(moved)}


def nudges(knob: Knob) -> set[float]:
    """Where a knob is turned to hear what it does: the steps either side of
    a choice's, or SCREEN_STEP either way on a continuous one."""
    if knob.steps > 1:
        now = round(knob.raw * (knob.steps - 1))
        return {s / (knob.steps - 1) for s in (now - 1, now + 1) if 0 <= s < knob.steps}
    return {max(0.0, knob.raw - SCREEN_STEP), min(1.0, knob.raw + SCREEN_STEP)} - {knob.raw}


@dataclass(slots=True)
class Screen:
    """What turning each knob a little does to a patch's distance to the song's."""

    start: dict[str, float]  # the patch as it came, in each view, unscaled
    scales: dict[str, float]  # each view's median over the patch and every nudge
    change: dict[str, float]  # how far each knob's nudges move the distance, either way
    closer: dict[str, float]  # where each knob whose nudge came closer came closest
    wander: float = 0.0  # how far the patch as it came moves when heard again
    loudness: float = -math.inf  # the patch's hit loudness as it came, in dB (REQ-BEN-09)


def screen(ear: Ear, patch: surge.Patch, knobs: Sequence[Knob]) -> Screen:
    """Every knob turned a little either way from where the patch has it, and
    heard; and the patch as it came heard twice, for how much it wanders."""
    from mph.match import views  # noqa: PLC0415

    ear.synth.load(patch)
    start, loudness = ear.hear()
    ear.synth.load(patch)
    again = ear.raw()  # some patches play a little differently each time
    trials = []
    for knob in knobs:
        for x in sorted(nudges(knob)):
            ear.synth.load(patch)
            ear.synth.turn({knob.name: x})
            trials.append((knob.name, x, ear.raw()))
    scales = views.scales_of([start, again, *(raw for _, _, raw in trials)])
    base = ear.total(start, scales)
    wander = abs(ear.total(again, scales) - base)
    change: dict[str, float] = {}
    best: dict[str, tuple[float, float]] = {}
    for name, x, raw in trials:
        total = ear.total(raw, scales)
        change[name] = max(change.get(name, 0.0), abs(total - base))
        if total < min(base, best.get(name, (math.inf, x))[0]):
            best[name] = (total, x)
    closer = {name: x for name, (_, x) in best.items()}
    return Screen(start, scales, change, closer, wander, loudness)


def first_patches(
    knobs: Sequence[Knob], closer: Mapping[str, float], size: int, rng: np.random.Generator
) -> np.ndarray:
    """A fit's first generation: the patch as it came, each nudge the screen
    heard come closer on its own, and the rest around the patch, each
    continuous knob moved by about SPREAD either way and each choice now and
    then on another of its steps."""
    start = np.array([k.raw for k in knobs], dtype=np.float64)
    first = np.clip(start + rng.normal(0.0, SPREAD, (size, len(knobs))), 0.0, 1.0)
    for j, knob in enumerate(knobs):
        if knob.steps > 1:
            elsewhere = rng.integers(0, knob.steps, size) / (knob.steps - 1)
            first[:, j] = np.where(rng.random(size) < MOVED, elsewhere, start[j])
    first[0] = start
    nudged = [(j, closer[k.name]) for j, k in enumerate(knobs) if k.name in closer]
    for row, (j, x) in enumerate(nudged[: size - 1], start=1):
        first[row] = start
        first[row, j] = x
    return first


def fit_patch(
    ear: Ear, base: Found, patch: surge.Patch, *, count: int, budget: int, seed: int,
    say: Callable[[str], None] = tell, types: bool = True,
) -> list[Fitted]:  # fmt: skip
    """Up to FITS_KEPT patches closer to the song's than ``patch``, each from
    the ``count`` knobs that change its sound most, searched together by
    differential evolution for about ``budget`` renders, and at least APART
    from each other. The patch as it came is heard twice, and a fit must come
    closer than both by more than they differ, so that a patch that plays a
    little differently each time isn't called closer by chance. Every try is
    heard at the reference's level, so one that fades QUIETER_DB under the
    patch as it came counts as FADED: fits had faded to silence unheard.
    Every try plays at the ear's shift. Without ``types`` no knob that picks
    a model is turned: a fit of a patch whose knobs the score already turns
    keeps them as they are, since a new model would reset them."""
    from scipy.optimize import differential_evolution  # noqa: PLC0415 - only when fitting

    synth = ear.synth
    synth.load(patch)
    written, knobs = synth.patch(), eligible(synth.knobs())
    knobs = knobs if types else [k for k in knobs if not model(k.name)]
    screened = screen(ear, patch, knobs)
    change, scales = screened.change, screened.scales
    moves = [k for k in knobs if change[k.name] > screened.wander]  # more than its own play wanders
    chosen = sorted(moves, key=lambda k: -change[k.name])
    chosen = chosen[:count]
    start = ear.total(screened.start, scales)
    if not chosen:
        return []
    tried: list[tuple[float, np.ndarray]] = []
    floor = screened.loudness - QUIETER_DB

    def play(x: np.ndarray) -> None:
        synth.load(patch)
        if moved := turns(chosen, x):
            synth.turn(moved)

    def heard(x: np.ndarray) -> float:
        play(x)
        raw, loudness = ear.hear()
        distance = ear.total(raw, scales) if loudness >= floor else FADED
        tried.append((distance, np.array(x, dtype=np.float64)))
        if len(tried) % 200 == 0:
            closest = min(distance for distance, _ in tried)  # ties never reach the arrays
            say(f"  fit from {base.name}: {len(tried)} renders, closest {closest:.3f}")
        return distance

    again = heard(np.array([k.raw for k in chosen]))
    beat = min(start, again) - abs(start - again)
    shown = ", ".join(k.name for k in chosen[:SHOWN_TURNS])
    say(
        f"  fit from {base.name}: as it came {start:.3f}, heard again {again:.3f}; "
        f"searching {len(chosen)} knobs ({shown}"
        + (f" and {len(chosen) - SHOWN_TURNS} more)" if len(chosen) > SHOWN_TURNS else ")")
    )
    rng = np.random.default_rng(seed)
    size = max(FIT_POPULATION * len(chosen), MIN_POPULATION)
    differential_evolution(
        heard, [(0.0, 1.0)] * len(chosen), init=first_patches(chosen, screened.closer, size, rng),
        maxiter=max(1, budget // size - 1), rng=rng, polish=False, tol=0.0,
    )  # fmt: skip
    found = []
    for distance, x in picks_apart(tried, beat):
        synth.load(patch)
        moved = turns(chosen, x)
        knobs = [(k.name, k.shows.strip(), k.raw) for k in synth.turn(moved)] if moved else []
        if crashed(synth):  # turned again, it crashed Surge XT, or its knobs are left alone
            say(f"  fit from {base.name}: a fit that came {distance:.3f} crashed Surge XT, dropped")
            continue
        raw, made = ear.raw(), synth.patch()
        weighted = {v: dict(ear.match.weights).get(v, 1.0) * raw[v] / scales[v] for v in raw}
        changed = surge.changes(written, made)
        found.append(
            Fitted(base, list(moved), distance, start, weighted, made, changed, knobs, floor)
        )
    return found


def picks_apart(
    tried: Sequence[tuple[float, np.ndarray]], start: float
) -> list[tuple[float, np.ndarray]]:
    """The closest of ``tried`` that beat ``start``, each at least APART from those before it."""
    picks: list[tuple[float, np.ndarray]] = []
    for distance, x in sorted(tried, key=lambda t: t[0]):
        if distance >= start or len(picks) == FITS_KEPT:
            break
        if all(float(np.sqrt(np.mean((x - y) ** 2))) >= APART for _, y in picks):
            picks.append((distance, x))
    return picks


# --- auditions --------------------------------------------------------------------


@dataclass(slots=True)
class Candidate:
    """One sound for a voice, as Dean hears it on the page."""

    voice: str
    number: int
    name: str
    patch: str  # the patch file, from Surge XT's data folder
    changes: dict[str, str]  # its parameters changed, by storage name (REQ-REN-13)
    how: str
    source: str
    measures: dict[str, float]
    fit: float
    closeness: float | None = None
    file: str = ""
    # The knobs turned, in order, as (name, what it shows, raw value): turning
    # an oscillator's or effect's type sets that unit's other settings, which
    # ``changes`` (values only) doesn't carry, so these are what to replay.
    turned: list[tuple[str, str, float]] = field(default_factory=list)
    transpose: int = 0  # semitones its notes move, where it came closest (REQ-REN-15)


def loud(data: np.ndarray, rate: int) -> np.ndarray:
    """``data`` at LOUDNESS_LUFS, then lowered if its peak would pass PEAK_DBFS."""
    meter = pyloudnorm.Meter(rate)
    measured = float(meter.integrated_loudness(data.astype(np.float64)))
    gain = 10 ** ((LOUDNESS_LUFS - measured) / 20) if math.isfinite(measured) else 1.0
    peak = float(np.abs(data).max()) * gain
    if peak > 10 ** (PEAK_DBFS / 20):
        gain *= 10 ** (PEAK_DBFS / 20) / peak
    return (data * gain).astype(np.float32)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "sound"


def audition(
    synth: Synth, runner: Runner, folder: Path, candidate: Candidate, *, patch: surge.Patch,
    notes: Sequence[Note], seconds: float,
) -> None:  # fmt: skip
    """The candidate playing its voice's part, at its transpose, as an MP3 in ``folder``."""
    synth.load(patch)
    played = loud(synth.play(shifted(notes, candidate.transpose), seconds, RATE), RATE)
    wav = folder / f"{candidate.voice}-{candidate.number:02d}.wav"
    audio.write_float(wav, played, RATE)
    mp3 = wav.with_name(f"{wav.stem}-{slug(candidate.name)}.mp3")
    title = f"{candidate.voice} {candidate.number}: {candidate.name}"
    done = runner.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), "-codec:a", "libmp3lame",
         "-b:a", MP3_BITRATE, "-metadata", f"title={title}", str(mp3)]
    )  # fmt: skip
    wav.unlink(missing_ok=True)
    candidate.file = mp3.name if done.ok else ""
    if not done.ok:
        candidate.how += f" (no MP3: {(done.stderr or done.stdout).strip()})"


def preset_candidates(
    voice: str, role: Role, picks: Sequence[Found], closeness: Mapping[str, float], *,
    shift_of: Mapping[str, int] | None = None, first: int = 1,
) -> list[Candidate]:  # fmt: skip
    return [
        Candidate(
            voice,
            n,
            f.name,
            f.path,
            {},
            "as it comes",
            f.source,
            f.measures,
            fit(role, f.measures),
            closeness.get(f.path),
            transpose=(shift_of or {}).get(f.path, 0),
        )
        for n, f in enumerate(picks, start=first)
    ]


def variant_candidates(
    voice: str, role: Role, variants: Sequence[Variant], first: int, *, wild: bool = False,
    shift_of: Mapping[str, int] | None = None,
) -> list[Candidate]:  # fmt: skip
    found, kind = [], "wild" if wild else "turned"
    for n, v in enumerate(variants, start=first):
        turned = ", ".join(f"{k.name} to {k.shows.strip()}" for k in v.turned)
        how = f"{kind}: {turned}"
        to = " + ".join(k.shows.strip() for k in v.turned[:2])  # named by what it turned to
        made = Candidate(
            voice, n, f"{v.base.name}, {kind}: {to}", v.base.path, v.changes, how, v.base.source,
            v.measures, fit(role, v.measures),
            turned=[(k.name, k.shows.strip(), k.raw) for k in v.turned],
            transpose=(shift_of or {}).get(v.base.path, 0),
        )  # fmt: skip
        found.append(made)
    return found


SHOWN_TURNS = 6  # the knobs a fitted candidate's page says it turned


def fitted_candidate(
    voice: str, role: Role, fitted: Fitted, *, number: int, nth: int, target: str,
    measures: dict[str, float], closeness: float | None,
    transpose: int = 0, kept: Sequence[tuple[str, str, float]] = (),
) -> Candidate:  # fmt: skip
    """A fitted patch as Dean hears it: how much closer it came, what it
    turned (its types first, then the knobs that change the sound most), and
    where it is still furthest from the song's. ``kept`` are the knobs the
    score turned on the patch it started from, replayed before the fit's."""
    shows = {name: showed for name, showed, _ in fitted.knobs}
    turned = ", ".join(f"{n} to {shows.get(n, '?')}" for n in fitted.turned[:SHOWN_TURNS])
    more = len(fitted.turned) - SHOWN_TURNS
    gaps = [view for view, _ in sorted(fitted.views.items(), key=lambda kv: -kv[1])[:3]]
    closer = 100 * (1 - fitted.distance / fitted.start) if fitted.start > 0 else 0.0
    how = (
        f"fitted to {target}, {closer:.0f}% closer than as it came, by turning {turned}"
        + (f" and {more} more" if more > 0 else "")
        + f"; furthest still in {', '.join(gaps[:-1])} and {gaps[-1]}"
    )
    knobs = [k for k in kept if k[0] not in fitted.turned] + list(fitted.knobs)
    return Candidate(
        voice, number, f"{fitted.base.name}, fitted {nth}", fitted.base.path, fitted.changes,
        how, fitted.base.source, measures, fit(role, measures), closeness, turned=knobs,
        transpose=transpose,
    )  # fmt: skip


# --- the page ------------------------------------------------------------------------

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Surge XT lab</title>
<style>
:root {{ color-scheme: light dark; --ink: #1d1d1f; --soft: #6e6e73; --line: #d2d2d7;
         --bg: #fbfbfd; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --ink: #f5f5f7; --soft: #a1a1a6; --line: #3a3a3c; --bg: #161617; }}
}}
body {{ font: 15px/1.45 -apple-system, system-ui, sans-serif; color: var(--ink);
       background: var(--bg); max-width: 980px; margin: 0 auto; padding: 16px; }}
h1 {{ font-size: 22px; }} h2 {{ font-size: 18px; margin-top: 28px; }}
p.note {{ color: var(--soft); }}
table {{ border-collapse: collapse; width: 100%; }}
td {{ border-top: 1px solid var(--line); padding: 8px 6px; vertical-align: top; }}
td.n {{ width: 2.5em; font-weight: 600; }} audio {{ width: 260px; }}
.how, .m {{ color: var(--soft); font-size: 13px; }}
</style></head><body>
<h1>Surge XT lab: {block}</h1>
<p class="note">Each voice's part of {block}, alone, every candidate at the same loudness
({lufs} LUFS). "As it comes" is a Surge XT patch untouched; "turned" is one with some of
Surge XT's dimensions turned that still suits the voice; "wild" turns more of them and
needn't; "fitted" is a patch searched for the one closest to the voice's reference
({aimed}). Each plays where it comes closest to its reference: "played 7 semitones
down" is the score's transpose for it. "As the score plays it" is the voice's sound in
the score now. Pick by voice and number, such as "bass 3".</p>
{sections}
</body></html>
"""


def page(block: str, candidates: Sequence[Candidate], target: str = "") -> str:
    sections = []
    for voice in dict.fromkeys(c.voice for c in candidates):
        rows = "".join(row(c) for c in candidates if c.voice == voice)
        sections.append(f"<h2>{html.escape(voice)}</h2>\n<table>{rows}</table>")
    aimed = (
        f"the same voice's sound in {target}, or the song's own horn"
        if target
        else "the song's own horn, or a drum from Dean's library"
    )
    title = f"{block}, aimed at {target}" if target else block
    return PAGE.format(
        block=html.escape(title), lufs=LOUDNESS_LUFS, sections="\n".join(sections),
        aimed=html.escape(aimed),
    )  # fmt: skip


def row(c: Candidate) -> str:
    m = c.measures
    shape = (
        f"attack {1000 * m.get('attack_s', 0):.0f} ms, release {m.get('release_s', 0):.2f} s, "
        f"brightness {m.get('centroid_hz', 0):.0f} Hz, noise {m.get('flatness', 0):.2f}, "
        f"width {m.get('width', 0):.2f}"
    )
    near = f", distance to its reference {c.closeness:.2f}" if c.closeness is not None else ""
    near += f", {moved(c.transpose)}" if c.transpose else ""
    player = (
        f'<audio controls preload="none" src="{html.escape(c.file)}"></audio>' if c.file else ""
    )
    return (
        f'<tr><td class="n">{c.number}</td><td><b>{html.escape(c.name)}</b> '
        f'<span class="m">({html.escape(c.source)})</span><br>'
        f'<span class="how">{html.escape(c.how)}</span><br>'
        f'<span class="m">{shape}, fit {c.fit:.2f}{near}</span></td><td>{player}</td></tr>'
    )


def moved(semitones: int) -> str:
    """Where a transpose plays a candidate, in words: "played 7 semitones down"."""
    many = "" if abs(semitones) == 1 else "s"
    return f"played {abs(semitones)} semitone{many} {'up' if semitones > 0 else 'down'}"


# --- picks, for the score --------------------------------------------------------------

PICK = re.compile(r"([a-z_]+)\s*(\d+)")  # "bass 3", as the page numbers a voice's candidates


def picked(candidates: Sequence[Candidate], picks: str) -> list[Candidate]:
    """The candidates Dean picked, such as "bass 3, kick 2"; ValueError names
    a pick the lab hasn't got, or a voice picked twice."""
    have = {(c.voice, c.number): c for c in candidates}
    chosen: list[Candidate] = []
    for text in filter(None, (t.strip() for t in picks.split(","))):
        named = PICK.fullmatch(text.lower())
        if named is None:
            raise ValueError(f'"{text}" isn\'t a pick: name a voice and its number, like "bass 3"')
        voice, number = named.group(1), int(named.group(2))
        if (voice, number) not in have:
            numbers = [str(n) for v, n in have if v == voice]
            voices = ", ".join(dict.fromkeys(v for v, _ in have))
            there = f"it has {voice} {', '.join(numbers)}" if numbers else f"its voices: {voices}"
            raise ValueError(f"the lab has no {voice} {number}; {there}")
        if any(c.voice == voice for c in chosen):
            raise ValueError(f"{voice} is picked twice: a voice plays one sound")
        chosen.append(have[voice, number])
    if not chosen:
        raise ValueError('no picks: name them by voice and number, like "bass 3, kick 2"')
    return chosen


def quoted(text: str) -> str:
    """``text`` as a TOML string: JSON's escapes are TOML's, but for DEL's."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def table(block: str, c: Candidate, target: str = "") -> str:
    """A pick as the score's renoise tables (REQ-REN-15), one for each of the
    score's voices its lab voice plays: its patch, and the knobs it turned in
    the order it turned them, each with what it showed and its raw value in
    full, since a value cut short can show another than the lab heard."""
    knobs = [
        f"  [{quoted(name)}, {quoted(shows)}, {float(raw)!r}]," for name, shows, raw in c.turned
    ]
    name = " ".join(c.name.split())
    lines = []
    for voice in PARTS.get(c.voice, (c.voice,)):
        lines += [
            f"# {block}'s Surge XT lab{f' aimed at {target}' if target else ''}, "
            f"{c.voice} {c.number}: {name}",
            f"[voices.{voice}.renoise]",
            f"plugin = {quoted(PLUGIN_NAME)}",
            f"patch = {quoted(c.patch)}",
            *(["turn = [", *knobs, "]"] if knobs else []),
            *([f"transpose = {c.transpose}"] if c.transpose else []),
            "",
        ]
    return "\n".join(lines)


def print_picks(out: Path, block: str, picks: str, target: str = "") -> int:
    """The renoise tables of Dean's picks from the lab's last run for ``block``."""
    kept = out / "lab.json"
    if not kept.is_file():
        tell(f"the lab hasn't run for {block}: {kept} isn't there")
        return 2
    try:
        chosen = picked([Candidate(**d) for d in json.loads(kept.read_text("utf-8"))], picks)
    except ValueError as exc:
        tell(str(exc))
        return 2
    tell("\n".join(table(block, c, target) for c in chosen))
    return 0


# --- the whole run -------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Fitting:
    """How a voice is fitted to its reference: the renders each fit searches
    with (0 for none), the knobs it turns, and the patches it starts from."""

    budget: int = FIT_BUDGET
    knobs: int = FIT_KNOBS
    starts: int = FIT_STARTS


@dataclass(slots=True)
class Start:
    """A patch a fit starts from, the shift it plays at, and the knobs the
    score already turns on it (the fit keeps their models)."""

    base: Found
    patch: surge.Patch
    shift: int = 0
    kept: list[tuple[str, str, float]] = field(default_factory=list)


Made = list[tuple[Candidate, surge.Patch]]


@dataclass(slots=True)
class Lab:
    cfg: Config
    synth: Synth
    runner: Runner
    data: Path
    out: Path
    block: str
    rng: random.Random
    say: Callable[[str], None] = tell
    patches: dict[str, surge.Patch] = field(default_factory=dict)
    fitting: Fitting = Fitting(budget=0)
    target: str = ""  # another benchmark whose voices' sounds each voice is aimed at

    def patch(self, path: str) -> surge.Patch:
        if path not in self.patches:
            self.patches[path] = surge.read_fxp((self.data / path).read_bytes())[1]
        return self.patches[path]

    def surveyed(self, limit: int) -> list[Found]:
        cache = self.out.parent / "survey.json"
        kept = (
            {f["path"]: Found(**f) for f in json.loads(cache.read_text("utf-8"))}
            if cache.is_file()
            else {}
        )

        def keep(found: list[Found]) -> None:
            known = {**kept, **{f.path: f for f in found}}  # what an earlier run measured too
            cache.write_text(json.dumps([asdict(f) for f in known.values()], indent=1), "utf-8")

        found = survey(self.synth, self.data, kept, limit, say=self.say, keep=keep)
        keep(found)
        heard, failed = sum(f.heard for f in found), sum(bool(f.error) for f in found)
        self.say(f"survey: {len(found)} patches, {heard} heard, {failed} wouldn't play")
        return found

    def voice(
        self, name: str, found: Sequence[Found], per_voice: int, variants: tuple[int, int]
    ) -> list[Candidate]:
        """A voice's candidates, each played as an MP3: the sound the score
        plays it on now, its patches, then their variants (``variants`` says
        how many suited and how many wild), and for a voice with a reference,
        patches fitted to it. Each plays at the note where it comes closest
        to its reference, when it has one."""
        role, loaded = ROLES[name], score.load(self.block)
        notes, seconds = part(loaded, score.events(loaded), name)
        if not notes:
            self.say(f"{name}: plays nothing in {self.block}")
            return []
        ear = self.ear(name, role)
        made = self.candidates(name, role, ear, found, per_voice=per_voice, variants=variants)
        for old in self.out.glob(f"{name}-*.mp3"):  # what an earlier run played for it
            old.unlink()
        for candidate, patch in made:
            audition(
                self.synth, self.runner, self.out, candidate,
                patch=patch, notes=notes, seconds=seconds,
            )  # fmt: skip
        kinds = [c.how.split(":")[0].split(",")[0] for c, _ in made]
        fits = sum(kind.startswith("fitted") for kind in kinds)
        self.say(
            f"{name}: {kinds.count('as it comes')} patches, {kinds.count('turned')} variants, "
            f"{kinds.count('wild')} wild" + (f", {fits} fitted" if fits else "")
        )
        return [c for c, _ in made]

    def candidates(
        self, name: str, role: Role, ear: Ear | None, found: Sequence[Found], *,
        per_voice: int, variants: tuple[int, int],
    ) -> Made:  # fmt: skip
        """A voice's candidates and the patch each plays, in the page's order."""
        closeness, scales, shift_of = (
            closeness_to_reference(ear, role, found, patches=self.patch) if ear else ({}, {}, {})
        )
        mine = self.scored(name)
        made = self.as_scored(name, role, mine, ear, scales) if mine else []
        picks = cast(role, found, per_voice, closeness)
        bases = {f.path: self.patch(f.path) for f in picks}
        count, wild = variants
        suited, strange = vary(
            self.synth, role, picks[:2], bases, count=count, wild=wild, rng=self.rng
        )
        listed = preset_candidates(
            name, role, picks, closeness, shift_of=shift_of, first=len(made) + 1
        )
        made += list(zip(listed, [bases[f.path] for f in picks], strict=True))
        for lot, kind in ((suited, False), (strange, True)):
            listed = variant_candidates(
                name, role, lot, len(made) + 1, wild=kind, shift_of=shift_of
            )
            made += list(zip(listed, [v.patch for v in lot], strict=True))
        if ear is not None and self.fitting.budget:
            closest = sorted(
                (f for f in found if f.path in closeness), key=lambda f: closeness[f.path]
            )
            starts = [Start(f, self.patch(f.path), shift_of.get(f.path, 0))
                      for f in closest[: self.fitting.starts]]  # fmt: skip
            made += self.fitted(
                ear, name, role, starts=[mine, *starts] if mine else starts, scales=scales,
                first=len(made) + 1,
            )  # fmt: skip
        return made

    def scored(self, name: str) -> Start | None:
        """The Surge XT patch the block's score plays the voice on now, with
        the knobs it turns, at its transpose; None when it plays none."""
        loaded = score.load(self.block)
        voice = next((v for v in loaded.voices if v.name in PARTS.get(name, (name,))), None)
        table = voice.renoise if voice is not None else None
        if table is None or table.plugin != PLUGIN_NAME:
            return None
        self.synth.load(self.patch(table.patch))
        if table.turn:
            self.synth.turn({knob.name: knob.raw for knob in table.turn})
        measures = measure(probe(self.synth, RATE), RATE, PROBE_HELD_S)
        base = Found(table.patch, Path(table.patch).stem, "", "the score", "", measures)
        kept = [(knob.name, knob.shows, knob.raw) for knob in table.turn]
        return Start(base, self.synth.patch(), table.transpose, kept)

    def as_scored(
        self, name: str, role: Role, mine: Start, ear: Ear | None, scales: Mapping[str, float]
    ) -> Made:
        """The score's sound for the voice as it plays now and, when the voice
        has a reference, at the note where it comes closest, if that's
        another; a fit from it starts there."""

        def heard(number: int, shift: int, how: str) -> tuple[Candidate, surge.Patch]:
            self.synth.load(mine.patch)
            near = ear.total(ear.raw(shift), scales) if ear is not None and scales else None
            title = f"{mine.base.name}, as the score plays it" + (
                f", {moved(shift)}" if shift != mine.shift else ""
            )
            made = Candidate(
                name, number, title, mine.base.path, {}, how, mine.base.source,
                mine.base.measures, fit(role, mine.base.measures), near,
                turned=list(mine.kept), transpose=shift,
            )  # fmt: skip
            return made, mine.patch

        found = [heard(1, mine.shift, "as the score plays it now")]
        if ear is not None:
            self.synth.load(mine.patch)
            closest, _ = closest_shift(ear, scales)
            if closest != mine.shift:
                there = heard(2, closest, "as the score plays it, where it comes closest")
                near, own = there[0].closeness, found[0][0].closeness
                if near is None or own is None or near < own:
                    found.append(there)
                    mine.shift = closest
        return found

    def ear(self, name: str, role: Role) -> Ear | None:
        """A voice's reference as the matcher hears it: with a target, the
        sound the same voice plays there, if it has one; otherwise its match
        file. None for a voice with neither, or, saying why, when its
        reference isn't on this computer."""
        from mph.match.matchfile import MatchError  # noqa: PLC0415 - only when matching

        try:
            aimed = target_match(self.cfg, self.target, self.block, name) if self.target else None
            if aimed is not None:
                self.say(f"{name}: aimed at {aimed.reference.what}")
                return Ear.hearing(self.cfg, self.synth, aimed, drum=role.drum)
            path = voice_match(self.block, name)
            return Ear.of(self.cfg, self.synth, path, drum=role.drum) if path.is_file() else None
        except MatchError as exc:
            self.say(f"{name} isn't compared with its reference: {exc}")
            return None

    def fitted(
        self, ear: Ear, name: str, role: Role, *, starts: Sequence[Start],
        scales: Mapping[str, float], first: int,
    ) -> Made:  # fmt: skip
        """Patches fitted to a voice's reference from each start, each heard
        on the same scale as the patches as they come."""
        target = "the song's horn" if name == "horn" else "its reference"
        if self.target and ear.match.project == self.target:
            target = f"{self.target}'s {name}"
        found: Made = []
        for start in starts:
            began, ear.shift = time.monotonic(), start.shift
            fits = fit_patch(
                ear, start.base, start.patch, count=self.fitting.knobs,
                budget=self.fitting.budget, seed=self.rng.randrange(2**31), say=self.say,
                types=not start.kept,
            )  # fmt: skip
            self.say(
                f"{name}: fitted from {start.base.name} in {time.monotonic() - began:.0f} s: "
                + (", ".join(f"{f.distance:.2f}" for f in fits) or "nothing closer")
                + (f" (as it came {fits[0].start:.2f})" if fits else "")
            )
            nth = 0
            for fitted in fits:
                self.synth.load(fitted.patch)
                measures = measure(probe(self.synth, RATE), RATE, PROBE_HELD_S)
                self.synth.load(fitted.patch)  # as Surge XT wrote it back, at its note
                raw, loudness = ear.hear()
                if crashed(self.synth) or loudness < fitted.floor:
                    why = "crashed Surge XT" if crashed(self.synth) else "has faded"
                    self.say(f"{name}: a fit from {start.base.name}, heard again, {why}: dropped")
                    continue
                nth += 1
                closeness = ear.total(raw, scales) if scales else None
                made = fitted_candidate(
                    name, role, fitted, number=first + len(found), nth=nth, target=target,
                    measures=measures, closeness=closeness, transpose=start.shift,
                    kept=start.kept,
                )  # fmt: skip
                found.append((made, fitted.patch))
        ear.shift = 0
        return found

    def tell_dimensions(self) -> None:
        """Which of the synth's parameters each dimension turns, and every
        parameter it has in knobs.json, to find more dimensions from."""
        knobs = self.synth.knobs()
        for turn in WILD:
            hits = dimensions(Role((), (), turns=(turn,)), knobs).get(turn, [])
            self.say(f"dimension {' '.join(turn)}: {', '.join(k.name for k in hits) or 'none'}")
        (self.out / "knobs.json").write_text(
            json.dumps([asdict(k) for k in knobs], indent=1), "utf-8"
        )

    def run(
        self, voices: Sequence[str], per_voice: int, variants: tuple[int, int], limit: int
    ) -> list[Candidate]:
        self.out.mkdir(parents=True, exist_ok=True)
        found = self.surveyed(limit)
        self.tell_dimensions()
        made: list[Candidate] = []
        candidates = self.write([], made)
        for n, name in enumerate(voices):
            made += self.voice(name, found, per_voice, variants)
            candidates = self.write(voices[: n + 1], made)
        self.say(f"wrote {len(candidates)} candidates: {self.out / 'index.html'}")
        return candidates

    def write(self, done: Sequence[str], made: Sequence[Candidate]) -> list[Candidate]:
        """The page and lab.json as they stand: this run's candidates for the
        voices it has done, and an earlier run's for the rest while their
        MP3s are here, so a run that stops keeps the voices it finished."""
        order = list(ROLES)
        candidates = sorted(
            [*self.earlier(done), *made],
            key=lambda c: (order.index(c.voice) if c.voice in order else len(order), c.number),
        )
        (self.out / "index.html").write_text(page(self.block, candidates, self.target), "utf-8")
        (self.out / "lab.json").write_text(
            json.dumps([asdict(c) for c in candidates], indent=1), "utf-8"
        )
        return candidates

    def earlier(self, voices: Sequence[str]) -> list[Candidate]:
        """The candidates an earlier run made for the voices this run doesn't
        play, while their MP3s are still here."""
        kept = self.out / "lab.json"
        if not kept.is_file():
            return []
        return [
            c
            for c in (Candidate(**d) for d in json.loads(kept.read_text("utf-8")))
            if c.voice not in voices and c.file and (self.out / c.file).is_file()
        ]


def voice_match(block: str, voice: str) -> Path:
    """The block's project's match for a voice, such as matches/horn.toml
    (spec/components/matching.md); it needn't exist."""
    return projects.current().score(block).project.folder / "matches" / f"{voice}.toml"


# --- a voice aimed at another benchmark's ------------------------------------------------


def target_match(cfg: Config, target: str, block: str, voice: str) -> Match | None:
    """What a voice is fitted to with --target: the sound the same voice plays
    in ``target`` (Dean, 2026-12-05: BM-LTDJ-01 for BM-LTFS-01). A drum's
    sample is heard for as long as the target lets a hit sound (up to
    SAMPLE_SPAN_S, its ``seconds``, or until the voice that chokes it hits),
    and a patch plays it as the Renoise take plays a hit, for a sixteenth
    note, with the voice's match file's notes and weights (without one, at
    middle C, its pitch not counted). A synth's one-shot is its first note,
    chord and all, as the one-shot plays it. None when the target hasn't the
    voice, or plays it from a recording (the song's horn has its own match
    file)."""
    from mph.match.matchfile import Match, Play, Reference, load  # noqa: PLC0415

    theirs = score.load(target)
    name = PARTS.get(voice, (voice,))[0]
    sound = next((v for v in theirs.voices if v.name == name and not v.clips), None)
    found = target_sound(cfg, target, block, sound) if sound is not None else None
    if sound is None or found is None:
        return None
    path, what = found
    rate, frames = audio.info(path)
    if sound.sound.synth:
        first = score.first_note(theirs, sound)
        notes = tuple(sc.hz(first.pitch + above) for above in sound.chord or (0,))
        span = min(frames / rate, ONESHOT_SPAN_S)
        play = Play(notes, 0.0, min(max(theirs.step_s, first.length_s), span))
        weights: tuple[tuple[str, float], ...] = ()
    else:
        own = voice_match(block, voice)
        like = load(own) if own.is_file() else None
        span = min(frames / rate, SAMPLE_SPAN_S, heard_for(theirs, sound))
        held = theirs.beat_s / 4  # as the Renoise take holds a hit (REQ-REN-13)
        play = Play(like.play.notes if like else (sc.hz(HIT),), 0.0, min(held, span))
        weights = like.weights if like else (("pitch", 0.0),)
    reference = Reference(path=str(path), start_s=0.0, end_s=span, what=what)
    return Match(
        voice, target, Path(f"{target}-{voice}.toml"), sound.sound.synth or "sample", reference,
        play, (), weights=weights,
    )  # fmt: skip


def heard_for(loaded: score.Score, voice: score.Voice) -> float:
    """How long a score lets one of a voice's hits sound: its length limit
    (``seconds``), or until a voice that chokes it hits (the median over its
    hits), whichever is shorter; inf when neither cuts it."""
    limit = voice.seconds or math.inf
    chokers = {v.name for v in loaded.voices if voice.name in v.chokes}
    if not chokers:
        return limit
    events = score.events(loaded)
    cuts = sorted(e.time_s for e in events if e.voice in chokers)
    gaps = []
    for hit in sorted(e.time_s for e in events if e.voice == voice.name):
        after = bisect.bisect_right(cuts, hit + 1e-9)
        if after < len(cuts):
            gaps.append(cuts[after] - hit)
    return min(limit, float(np.median(gaps))) if gaps else limit


def target_sound(
    cfg: Config, target: str, block: str, voice: score.Voice
) -> tuple[Path, str] | None:
    """Where the sound a target's voice plays is on this computer, and what
    it is: a sample by its hash in the catalogue, or a synth's one-shot from
    the target's newest render that kept one (or the block's own, when the
    block plays that voice on the same synth with the same settings)."""
    if voice.sound.hash:
        path = sample_file(cfg, voice.sound.hash)
        what = f"{target}'s {voice.name}, the sample {voice.sound.hash[:12]} in the catalogue"
        return (path, what) if path is not None else None
    if not voice.sound.synth:
        return None
    same = next((v for v in score.load(block).voices if v.name == voice.name), None)
    alike = same is not None and (same.sound.synth, dict(same.params)) == (
        voice.sound.synth, dict(voice.params)
    )  # fmt: skip
    renders = render.renders_dir(cfg)
    for benchmark in (target, block) if alike else (target,):
        for report in feedback.reports(renders, benchmark):
            one = renders / benchmark / str(report["score_hash"]) / "sounds" / f"{voice.name}.wav"
            if one.is_file():
                what = (f"{target}'s {voice.name}, {voice.sound.synth}'s one-shot from "
                        f"{benchmark}'s render {one.parent.parent.name}")  # fmt: skip
                return one, what
    return None


def sample_file(cfg: Config, digest: str) -> Path | None:
    """A catalogue sound's file on this computer, by its hash; None if it isn't here."""
    from mph.match import fit as fitting  # noqa: PLC0415 - librosa, only when matching
    from mph.match.matchfile import Match, MatchError, Play, Reference  # noqa: PLC0415

    asked = Match("sample", "", Path("sample.toml"), "", Reference(hash=digest, end_s=1.0),
                  Play((1.0,)), ())  # fmt: skip
    try:
        return fitting.reference_file(cfg, asked)
    except MatchError:
        return None


def lab_folder(cfg: Config, block: str, target: str = "") -> Path:
    """Where a run keeps what it makes: aimed at a target, a folder of its
    own, so the block's own page keeps the numbers Dean picked by."""
    return cfg.data_dir / "scratch" / "surge-lab" / (f"{block}-{target}" if target else block)


def arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Explore Surge XT's sounds for a block's voices.")
    parser.add_argument("--block", default="BM-LTFS-01")
    parser.add_argument("--voices", default=",".join(ROLES))
    parser.add_argument("--per-voice", type=int, default=6)
    parser.add_argument(
        "--variants", type=int, help="suited variants for each voice (4; 0 with --target)"
    )
    parser.add_argument(
        "--wild", type=int, help="wild variants for each voice (2; 0 with --target)"
    )
    parser.add_argument("--limit", type=int, default=0, help="survey only the first N patch files")
    parser.add_argument(
        "--fit-budget", type=int, default=FIT_BUDGET,
        help="renders each fit of a voice with a match file searches with (0: no fit)",
    )  # fmt: skip
    parser.add_argument("--fit-knobs", type=int, default=FIT_KNOBS, help="knobs a fit turns")
    parser.add_argument(
        "--fit-starts", type=int, default=FIT_STARTS, help="patches a fit starts from"
    )
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument(
        "--picks", help='only print the score\'s tables for these candidates, like "bass 3, kick 2"'
    )
    parser.add_argument(
        "--target",
        default="",
        help="aim each voice at its sound in this benchmark, e.g. BM-LTDJ-01",
    )
    parser.add_argument("--surge-data", default=str(SURGE_DATA))
    parser.add_argument("--plugin", default=PLUGIN)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments(sys.argv[1:] if argv is None else argv)
    unknown = [v for v in args.voices.split(",") if v not in ROLES]
    if unknown:
        tell(f"no voice called {', '.join(unknown)} (there are {', '.join(ROLES)})")
        return 2
    cfg = config.load()
    out = lab_folder(cfg, args.block, args.target)
    if args.picks is not None:
        return print_picks(out, args.block, args.picks, args.target)
    rng = random.Random(args.seed)  # noqa: S311 - for variety, not secrecy
    runner = proc.SubprocessRunner(FFMPEG_TIMEOUT_S)
    synth = Isolated(partial(Pedalboard, args.plugin))
    try:
        lab = Lab(
            cfg, synth, runner, Path(args.surge_data), out, args.block, rng,
            fitting=Fitting(args.fit_budget, args.fit_knobs, args.fit_starts), target=args.target,
        )  # fmt: skip
        lab.run(args.voices.split(","), args.per_voice, varied(args), args.limit)
    finally:
        synth.close()
    return 0


def varied(args: argparse.Namespace) -> tuple[int, int]:
    """How many suited and wild variants each voice gets: 4 and 2, or none
    when aimed at a target, unless asked."""
    suited, wild = (0, 0) if args.target else (4, 2)
    return (
        suited if args.variants is None else args.variants,
        wild if args.wild is None else args.wild,
    )


if __name__ == "__main__":
    sys.exit(main())
