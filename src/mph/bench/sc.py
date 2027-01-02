"""SuperCollider in non-realtime mode (ADR-0002, REQ-AUD-02, REQ-AUD-05).

``synthdefs.scd`` is compiled by sclang once per change and cached under
``data_dir/synthdefs/<hash>/``. A render is an OSC score (``osc.py``) run by
``scsynth -N``: every hit is a timed ``/s_new``, chokes are ``/n_set gate 0``,
and each voice writes its own pair of output channels, so stems come out of
one deterministic pass. A melodic note is a ``/s_new`` with its pitch and
accent, released by ``/n_set gate 0``; a slide is an ``/n_set`` of the held
note's pitch, so nothing retriggers (BM-BASS-01).

A sung note (REQ-BEN-19) also gives its vowel and consonant as numbers.
Every hit and every note seeds a random generator that no other sound uses
while it sounds, so its noise is the same wherever it plays (REQ-AUD-05).

A clip (spec/components/tracks.md, REQ-TRK-02) is a ``/s_new`` that plays
the voice's whole recording from the clip's first frame, for as long as the
clip plays, with a short fade at each end. A chopped break's slice
(REQ-BEN-27) plays from its start, faster or slower for its pitch, or
backwards from its end at a negative rate, until the voice's next strike.

Voices play in one group and the sidechain (REQ-BEN-12) in a group after
it: every trigger hit starts an ``mph_duck`` envelope on a private bus, at
the hit's own sample, and an ``mph_ducker`` per target scales that target's
channels by it. A chord (REQ-BEN-18) is a synth for each of its notes,
started, slid and released together. A score with a mix routes its voices
through strips and sends (``scmix.py``), in two passes: stems, sidechain
targets and master first, then the master alone. Processes are spawned only
through ``mph.proc.Runner``.
"""

from __future__ import annotations

import hashlib
import heapq
import itertools
import math
import re
import shutil
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from importlib import resources
from pathlib import Path
from types import MappingProxyType

from mph.bench import sampling, scmix
from mph.bench.kit import WEATHER, Choice
from mph.bench.osc import Arg, Bundle, Message, encode_score
from mph.bench.scmix import (
    AUTO_NODE,
    DUCK_BUS,
    HEAD,
    SIDECHAIN_GROUP,
    TAIL,
    VOICES_GROUP,
    Layout,
)
from mph.bench.score import (
    CHOP_SLICES,
    HUM,
    MAX_CHORD,
    ONSETS,
    START,
    VOWELS,
    Event,
    Score,
    Voice,
    clip_start_s,
)
from mph.components import SC_APP
from mph.proc import Runner

MAC_SCSYNTH = f"{SC_APP}/Contents/Resources/scsynth"
MAC_SCLANG = f"{SC_APP}/Contents/MacOS/sclang"
FIRST_NODE = 1000
FIRST_GENERATOR = 1  # generator 0 is the one a synth has that doesn't pick one
GENERATORS = 1024  # scsynth's -r
ROOM_S = 4.0  # a hit keeps its generator at least this long, and a note once it is released
FRESH = 1000  # how far apart the seeds of a rain's strokes are, each other rain than the last
SLICE_FADE_S = 0.001  # click-free slice edges (BM-DRUM-09)
CLIP_FADE_S = 0.002  # click-free clip cuts (REQ-TRK-02)
WIRE_BUFFERS = 1024  # the acid voice's additive saw needs more than the default 64
# What scsynth prints when a synth couldn't start: a note, or part of the mix,
# would be missing from the render. ("/n_set ... not found" is harmless: a
# release sent to a note that had already ended.)
NOT_STARTED = ("FAILURE IN SERVER /s_new", "alloc failed")
DONE = "compiled.ok"
CHORD_NODE = 10_000_000  # a chord's other notes: 10,000,000 + 8 x its first note's node + k
# The controls mph sets on every hit itself, and those it sets on every note as well, so
# they are no knobs. A drum plays no notes, so a bell's own pitch is one, and so is where in
# a recording a hit of it starts.
SET_PER_HIT = frozenset({"out", "buf", "amp", "gate", "seed", "rid", "root", "slice", "step"})
SET_PER_NOTE = SET_PER_HIT | {"freq", "acc", "part", START}


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Tools:
    scsynth: str
    sclang: str


def find_tools(runner: Runner) -> Tools | None:
    """scsynth and sclang from PATH, else from inside SuperCollider.app.

    Both lookups go through the runner (``which`` of an absolute path checks
    that file), so a fake runner never sees the real disk (REQ-ENG-03).
    """
    scsynth = runner.which("scsynth") or runner.which(MAC_SCSYNTH)
    sclang = runner.which("sclang") or runner.which(MAC_SCLANG)
    return Tools(scsynth, sclang) if scsynth and sclang else None


def synthdef_source() -> str:
    return resources.files("mph.bench").joinpath("synthdefs.scd").read_text("utf-8")


@cache
def controls_of(synthdef: str) -> Mapping[str, float]:
    """A synth's controls and their defaults, read from synthdefs.scd. A synth
    made once for each number of channels ends in it: mph_sampler2."""
    each = re.escape(synthdef.rstrip("12"))
    name = rf'(?:\\{re.escape(synthdef)}|\("{each}" \+\+ channels\)\.asSymbol)'
    found = re.search(rf"SynthDef\({name},\s*\{{\s*\|([^|]*)\|", synthdef_source())
    if not found:
        raise RenderError(f"synthdefs.scd has no SynthDef called {synthdef}")
    controls = {}
    for part in found.group(1).split(","):
        key, _, value = part.partition("=")
        controls[key.strip()] = float(value) if value.strip() else 0.0
    return MappingProxyType(controls)


def knobs_of(synthdef: str, *, notes: bool) -> Mapping[str, float]:
    """The controls of a synth that a knob can turn (REQ-BEN-24): all but those
    mph sets on each hit or note itself, such as its level, and a note's pitch."""
    own = SET_PER_NOTE if notes else SET_PER_HIT
    return {k: v for k, v in controls_of(synthdef).items() if k not in own}


def check_knobs(score: Score, choices: Sequence[Choice]) -> None:
    """A knob turns one of its synth's own controls, or of the player of a
    sample (REQ-BEN-24). A synth that stands in for a recording that isn't here
    takes what it can."""
    for voice, choice in zip(score.voices, choices, strict=True):
        if not (choice.is_sample or voice.sound.synth) or not voice.knobs:
            continue
        has = knobs_of(choice.synthdef, notes=voice.melodic)
        for lane in voice.knobs:
            if lane.target not in has:
                raise RenderError(
                    f"{score.id}: {voice.name} turns {lane.target}, and {choice.synthdef} has "
                    f"no such knob (it has {', '.join(sorted(has))})"
                )


def compile_synthdefs(runner: Runner, tools: Tools, data_dir: Path) -> Path:
    """The folder of compiled .scsyndef files, compiling only when the source changed."""
    source = synthdef_source()
    folder = data_dir / "synthdefs" / hashlib.blake2b(source.encode(), digest_size=8).hexdigest()
    if (folder / DONE).is_file():
        return folder
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "synthdefs.scd"
    script.write_text(source, "utf-8")
    result = runner.run([tools.sclang, str(script), str(folder)])
    if not result.ok or not any(folder.glob("*.scsyndef")):
        detail = (result.stderr or result.stdout).strip()[-500:]
        raise RenderError(f"sclang could not compile the synth voices: {detail}")
    (folder / DONE).write_text("ok\n", "utf-8")
    return folder


# --- the score ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Slice:
    start: int  # frame in the break file
    frames: int


@dataclass(frozen=True, slots=True)
class Plan:
    """Everything a render needs besides the events themselves."""

    score: Score
    choices: Sequence[Choice]
    rate: int
    synthdefs: Path
    slices: Sequence[Slice] = ()
    slice_rate: float = 1.0  # playback-rate factor that fits the break to the tempo
    break_rate: int = 0  # the break file's own sample rate
    gains: Sequence[float] = ()  # linear, one per voice (REQ-BEN-09); empty means 1
    rates: Mapping[str, int] = field(default_factory=dict)  # each recording's own, by its voice,
    # where the score counts seconds into it: a clip's, and one whose ``start`` turns
    seeds: Sequence[int] = ()  # each voice's noise seed; empty means its place in the score
    master_only: bool = False  # a mix's second pass: the master alone (REQ-MIX-04)

    @property
    def layout(self) -> Layout:
        return Layout(self.score, self.master_only)

    @property
    def channels(self) -> int:
        return self.layout.channels

    def seed(self, index: int) -> int:
        """The seed of a voice's noise, which a voice rendered alone keeps."""
        return self.seeds[index] if self.seeds else index + 1

    def alone(self, name: str) -> Plan:
        """This plan with one voice and nothing else, making its noise the same."""
        index = next(n for n, v in enumerate(self.score.voices) if v.name == name)
        return replace(
            self,
            score=replace(self.score, voices=(self.score.voices[index],)),
            choices=(self.choices[index],),
            gains=(self.gains[index],) if self.gains else (),
            seeds=(self.seed(index),),
        )

    def controls(self, index: int, event: Event | None = None) -> dict[str, float]:
        """A voice's synth controls: its synth's own for its role, the score's
        params, and where its knobs stand at a note (REQ-BEN-24). Rain that the
        score gives so many ``seconds`` fades out after them, as a recording does."""
        choice, voice = self.choices[index], self.score.voices[index]
        own = {**choice.params, **dict(voice.params)}
        if choice.synthdef == WEATHER and voice.seconds:
            fades = own.get("release", controls_of(WEATHER)["release"])
            own["length"] = voice.seconds + fades
        return {**own, **dict(event.knobs)} if event else own

    def settings(self, index: int, event: Event | None = None) -> dict[str, float]:
        """A voice's synth controls, and where nothing sets one, its synth's default."""
        return {**controls_of(self.choices[index].synthdef), **self.controls(index, event)}


def chop_speed(plan: Plan, event: Event) -> float:
    """How fast a slice plays: the rate that fits the break to the tempo, times
    its pitch, as a sampler pitches it (REQ-BEN-27)."""
    return plan.slice_rate * 2 ** (event.shift / 12)


def slice_seconds(plan: Plan, event: Event) -> float:
    """How long a slice plays to its own end, at its own speed."""
    return plan.slices[event.slice - 1].frames / plan.break_rate / chop_speed(plan, event)


def _chopped_args(plan: Plan, event: Event, until: float) -> list[Arg]:
    """A chopped slice (REQ-BEN-27): from its start, or backwards from its end,
    until the voice's next strike, where it fades into that one as BM-DRUM-09's
    slices do, or to its own end, which its fade stops on: a slice followed by
    a rest never plays into the next slice's sound."""
    piece = plan.slices[event.slice - 1]
    speed = chop_speed(plan, event)
    seconds = min(slice_seconds(plan, event) - SLICE_FADE_S, until)
    if event.backwards:
        return ["start", piece.start + piece.frames - 1, "dur", seconds, "rate", -speed]
    return ["start", piece.start, "dur", seconds, "rate", speed]


def _standing(plan: Plan, event: Event) -> dict[str, float]:
    """Where a voice's knobs stand at a hit, as what plays it takes them: how far into its
    recording it starts is in frames there, and in seconds in the score (REQ-BEN-24)."""
    found = dict(event.knobs)
    if START in found:
        found[START] = float(round(found[START] * plan.rates[event.voice]))
    return found


def _hit_args(
    plan: Plan,
    index: int,
    voice: Voice,
    event: Event,
    rid: int,
    *,
    until: float = math.inf,
    nth: int = 0,
) -> list[Arg]:
    """A hit's synth arguments. ``until`` is how long the voice's next strike
    comes after it, which ends a chopped slice (REQ-BEN-27), and ``nth`` how many
    of the voice's came before it: no stroke of rain is the same as the last
    (REQ-BEN-05), while every hit of any other synth is."""
    choice = plan.choices[index]
    gain = plan.gains[index] if plan.gains else 1.0
    args: list[Arg] = ["out", plan.layout.out(index), "amp", event.velocity * gain]
    # A synth voice also takes the score's params for it, such as a djembe's stroke,
    # and either takes its knobs where they stand (REQ-BEN-24).
    params = choice.params if choice.is_sample else plan.controls(index)
    for name, value in sorted({**params, **_standing(plan, event)}.items()):
        args += [name, float(value)]
    if not choice.is_sample:
        if event.slice:  # a break mph plays itself, whose ninth slice is its first again
            args += ["slice", (event.slice - 1) % CHOP_SLICES + 1, "step", plan.score.step_s]
        seed = plan.seed(index) + (FRESH * nth if choice.synthdef == WEATHER else 0)
        return [*args, "seed", seed, "rid", rid]
    args += ["buf", index]
    if event.clip:
        clip = voice.clips[event.clip - 1]
        start = round(clip_start_s(plan.score, voice, clip) * plan.rates[voice.name])
        args += ["start", start, "dur", event.length_s, "attack", CLIP_FADE_S]
        args += ["release", CLIP_FADE_S]
    elif event.slice and voice.chop:
        args += _chopped_args(plan, event, until)
        args += ["attack", SLICE_FADE_S, "release", SLICE_FADE_S]
    elif event.slice:
        piece = plan.slices[event.slice - 1]
        # A slice stops where the next one starts, so slices never overlap.
        seconds = min(piece.frames / plan.break_rate / plan.slice_rate, 2 * plan.score.step_s)
        args += ["start", piece.start, "dur", seconds, "rate", plan.slice_rate]
        args += ["attack", SLICE_FADE_S, "release", SLICE_FADE_S]
    elif voice.seconds:
        args += ["dur", voice.seconds]
    return args


def _dies_away_s(plan: Plan, index: int, event: Event) -> float:
    """How long a synth's hit may sound, if its synth has a knob for that."""
    controls = plan.settings(index, event)
    return max(controls.get("length", 0.0), controls.get("decay", 0.0))


def _cut(
    plan: Plan, index: int, event: Event, node: int, *, until: float = math.inf
) -> list[Bundle]:
    """The end of a synth's hit where the score says how long one plays, with the
    voice's ``seconds`` or a ``dur`` knob, which a recording's player has as a
    control: a synth hasn't, so its gate closes then (REQ-BEN-24), but for rain,
    which has a length of its own. A stand-in's chopped slice ends at the voice's
    next strike, ``until`` after it."""
    voice = plan.score.voices[index]
    lasts = event.slice or plan.choices[index].synthdef == WEATHER
    limit = 0.0 if lasts else voice.seconds
    if voice.chop and until < math.inf:
        limit = until
    seconds = dict(event.knobs).get("dur", limit)
    if plan.choices[index].is_sample or not seconds:
        return []
    end = round((event.time_s + seconds) * plan.rate) / plan.rate
    return [Bundle(end, (Message("/n_set", (node, "gate", 0)),))]


def hz(pitch: int) -> float:
    return 440.0 * 2 ** ((pitch - 69) / 12)


def syllable_args(syllable: str) -> list[Arg]:
    """A sung note's vowel and consonant, as the singing synths number them
    (REQ-BEN-19): vowels a e i o u and the hum from 0, consonants from 1 (0 is
    none). A note that sings nothing gives neither."""
    if not syllable:
        return []
    if syllable == HUM:
        return ["vowel", len(VOWELS), "onset", 0]
    return ["vowel", VOWELS.index(syllable[-1]), "onset", ONSETS.index(syllable[:-1])]


def _note_args(
    plan: Plan, index: int, event: Event, *, pitch: int, part: int, rid: int
) -> list[Arg]:
    gain = plan.gains[index] if plan.gains else 1.0
    args: list[Arg] = ["out", plan.layout.out(index), "amp", event.velocity * gain]
    if plan.choices[index].is_sample:  # a recording played as an instrument (REQ-BEN-25)
        args += ["buf", index]
    for name, value in sorted(plan.controls(index, event).items()):
        args += [name, float(value)]
    args += ["freq", hz(pitch), "acc", int(event.accent), "seed", plan.seed(index), "rid", rid]
    return [*args, "part", part, *syllable_args(event.syllable)]


def _sounds_s(plan: Plan, index: int, event: Event, above: int) -> float:
    """How long a note is held: as written, or until its piece of a recording ends, the
    sooner the faster that plays. ``above`` is how far a chord's highest note is over it
    (REQ-BEN-25)."""
    sound, choice = plan.score.voices[index].sound, plan.choices[index]
    if not sound.end or not choice.is_sample:
        return event.length_s
    speed = hz(event.pitch + above) / choice.params["root"]
    return min(event.length_s, (sound.end - sound.start) / speed)


def chord_nodes(node: int, size: int) -> tuple[int, ...]:
    """The nodes of a chord's notes: the event's own, then one id per other note."""
    return (node, *(CHORD_NODE + node * MAX_CHORD + k for k in range(1, size)))


class Generators:
    """A random generator of its own for every hit and every note that sounds
    (REQ-BEN-19, REQ-AUD-05): taken when it starts, and free again once it has died
    away: ROOM_S after a hit starts or a note's gate closes, or longer if its synth
    says that it sounds for longer."""

    def __init__(self) -> None:
        self._free = list(range(FIRST_GENERATOR, GENERATORS))  # a heap
        self._later: list[tuple[float, int]] = []  # (free from, generator), a heap
        self._taken: dict[int, int] = {}  # node -> its generator

    def take(self, node: int, at: float) -> int:
        while self._later and self._later[0][0] <= at:
            heapq.heappush(self._free, heapq.heappop(self._later)[1])
        if not self._free:
            raise RenderError(
                f"more than {GENERATORS - FIRST_GENERATOR} hits and notes sound at once at "
                f"{at:.2f} s, and each needs a random generator of its own"
            )
        self._taken[node] = heapq.heappop(self._free)
        return self._taken[node]

    def give_back(self, node: int, end: float, release: float = 0.0) -> None:
        """``node``'s gate closes at ``end``, and its sound ``release`` s later."""
        heapq.heappush(self._later, (end + max(ROOM_S, release), self._taken.pop(node)))

    def lend(self, node: int, at: float, seconds: float) -> int:
        """A generator for a hit, which sounds for up to ``seconds`` from ``at``."""
        rid = self.take(node, at)
        self.give_back(node, at, seconds)
        return rid


def _note(
    plan: Plan,
    index: int,
    event: Event,
    node: int,
    *,
    held: dict[str, tuple[int, ...]],
    generators: Generators,
) -> tuple[list[Message], list[Bundle]]:
    """A melodic note, or a chord of them (REQ-BEN-18): new synths, or a glide
    on the held ones. Returns the messages for now and a release bundle for
    later, unless the note ties on. Each note of a chord is a part of its
    own, for synths that sound each part a little differently."""
    voice = plan.score.voices[index]
    shape = voice.chord or (0,)
    if event.voice in held:  # slid into: no retrigger
        nodes = held.pop(event.voice)
        turned: tuple[Arg, ...] = tuple(itertools.chain.from_iterable(event.knobs))
        now = [
            Message(
                "/n_set", (n, "freq", hz(event.pitch + step), "acc", int(event.accent), *turned)
            )
            for n, step in zip(nodes, shape, strict=True)
        ]
    else:
        name = plan.choices[index].synthdef
        nodes = chord_nodes(node, len(shape))
        at = event.sample(plan.rate) / plan.rate
        now = []
        for part, (n, step) in enumerate(zip(nodes, shape, strict=True)):
            rid = generators.take(n, at)
            args = _note_args(plan, index, event, pitch=event.pitch + step, part=part, rid=rid)
            now.append(Message("/s_new", (name, n, TAIL, VOICES_GROUP, *args)))
    if event.tie:
        held[event.voice] = nodes
        return now, []
    sounds = _sounds_s(plan, index, event, max(shape))
    end = round((event.time_s + sounds) * plan.rate) / plan.rate
    release = sampling.release_s(plan.choices[index].synthdef, plan.controls(index, event))
    for n in nodes:
        generators.give_back(n, end, release)
    return now, [Bundle(end, tuple(Message("/n_set", (n, "gate", 0)) for n in nodes))]


def reduction(depth_db: float) -> float:
    """How much of the level a dip of ``depth_db`` takes away (REQ-BEN-12)."""
    return 1.0 - 10 ** (-depth_db / 20)


def _duckers(plan: Plan, index: dict[str, int]) -> list[Message]:
    sidechain = plan.score.sidechain
    if sidechain is None or not sidechain.active:
        return []
    depth = reduction(sidechain.depth_db)
    return [
        Message(
            "/s_new",
            (
                "mph_ducker",
                AUTO_NODE,
                TAIL,
                SIDECHAIN_GROUP,
                *("out", plan.layout.out(index[target]), "bus", DUCK_BUS, "depth", depth),
            ),
        )
        for target in sidechain.targets
    ]


def _duck(plan: Plan, event: Event) -> list[Message]:
    """The dip a trigger hit starts, if this voice is the sidechain's trigger."""
    sidechain = plan.score.sidechain
    if sidechain is None or not sidechain.active or event.voice != sidechain.trigger:
        return []
    args: list[Arg] = ["bus", DUCK_BUS, "depth", reduction(sidechain.depth_db)]
    args += ["attack", sidechain.attack_ms / 1000, "hold", sidechain.hold_ms / 1000]
    args += ["release", sidechain.release_ms / 1000]
    return [Message("/s_new", ("mph_duck", AUTO_NODE, HEAD, SIDECHAIN_GROUP, *args))]


def _setup(plan: Plan) -> tuple[list[Message], list[Bundle]]:
    """The start of a render: synth definitions, sounds, groups, the sidechain's
    duckers and, in a mix, its synths and automation."""
    index = {voice.name: n for n, voice in enumerate(plan.score.voices)}
    setup = [Message("/d_loadDir", (str(plan.synthdefs),))]
    setup += [
        Message("/b_allocRead", (n, choice.path))
        for n, choice in enumerate(plan.choices)
        if choice.is_sample
    ]
    layout = plan.layout
    setup += [*scmix.groups(layout), *_duckers(plan, index)]
    if not layout.mixed:
        return setup, []
    scmix.check(plan.score)
    now, later = scmix.automation(layout, plan.rate)
    return [*setup, *scmix.synths(layout), *now], later


def build(plan: Plan, events: Sequence[Event]) -> list[Bundle]:
    """OSC bundles for one render. Times are whole samples, so hits land exactly."""
    index = {voice.name: n for n, voice in enumerate(plan.score.voices)}
    setup, moves = _setup(plan)
    bundles = [Bundle(0.0, tuple(setup)), *moves]
    latest: dict[str, list[int]] = {}  # voice -> its latest note's strikes, for chokes
    held: dict[str, tuple[int, ...]] = {}  # melodic voice -> the notes sliding into the next
    struck: Counter[str] = Counter()  # voice -> its hits so far
    generators = Generators()
    untils = until_next(events)
    for node, event in enumerate(events, start=FIRST_NODE):
        n = index[event.voice]
        voice = plan.score.voices[n]
        at = event.sample(plan.rate) / plan.rate
        if event.pitch:
            now, later = _note(plan, n, event, node, held=held, generators=generators)
            bundles += [Bundle(at, tuple(now)), *later]
            continue
        messages = [
            Message("/n_set", (still, "gate", 0))
            for target in voice.chokes
            for still in latest.get(target, ())
        ]
        name = plan.choices[n].synthdef
        rid = generators.lend(node, at, _dies_away_s(plan, n, event))
        until = untils[node - FIRST_NODE]
        args = _hit_args(plan, n, voice, event, rid, until=until, nth=struck[event.voice])
        struck[event.voice] += 1
        messages.append(Message("/s_new", (name, node, TAIL, VOICES_GROUP, *args)))
        messages += _duck(plan, event)
        bundles += [Bundle(at, tuple(messages)), *_cut(plan, n, event, node, until=until)]
        # A double tap's second strike is the same note again (REQ-BEN-20), so a
        # choke cuts both strikes.
        latest[event.voice] = [*latest.get(event.voice, []), node] if event.strike else [node]
    end = round(plan.score.length_s * plan.rate) / plan.rate
    bundles.append(Bundle(end, (Message("/c_set", (0, 0)),)))
    return bundles


def until_next(events: Sequence[Event]) -> list[float]:
    """How long after each event its voice's next one starts, in samples' time
    as the render places them; infinite for a voice's last."""
    found = [math.inf] * len(events)
    later: dict[str, float] = {}
    for n in range(len(events) - 1, -1, -1):
        event = events[n]
        found[n] = later.get(event.voice, math.inf) - event.time_s
        later[event.voice] = event.time_s
    return found


def render(runner: Runner, tools: Tools, plan: Plan, events: Sequence[Event], out: Path) -> Path:
    """Run scsynth NRT; returns the multichannel 32-bit float file: two channels a
    voice, then in a mix two for each sidechain target and two for the master
    (or only the master's two, in a mix's second pass). scsynth cuts a longer WAV
    than a WAV can be short without a word, so such a pass is an RF64, which counts
    in 64 bits (REQ-TRK-06)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    _has_room(plan, out.parent)
    score_file = out.with_suffix(".osc")
    score_file.write_bytes(encode_score(build(plan, events)))
    memory = scmix.memory_kb(plan.score, plan.rate)
    argv = [tools.scsynth, "-o", str(plan.channels), "-w", str(WIRE_BUFFERS), "-m", str(memory)]
    argv += ["-r", str(GENERATORS)]
    argv += ["-N", str(score_file), "_", str(out)]
    kind = "WAV" if plan.layout.fits(plan.rate) else "RF64"
    result = runner.run([*argv, str(plan.rate), kind, "float"])
    if not result.ok or not out.is_file():
        detail = (result.stderr or result.stdout).strip()[-500:]
        raise RenderError(f"scsynth render failed: {detail}")
    said = f"{result.stdout}\n{result.stderr}".splitlines()
    missed = [line.strip() for line in said if any(s in line for s in NOT_STARTED)]
    if missed:
        raise RenderError(
            f"scsynth couldn't start every synth ({len(missed)} failed), so the render "
            f"would be missing sounds; the first said: {missed[0]}"
        )
    return out


def _has_room(plan: Plan, folder: Path) -> None:
    """Whether the disk has room for a pass, and for its parts in files of their own
    beside it, said before it starts (REQ-TRK-06)."""
    needed, free = 2 * plan.layout.wav_bytes(plan.rate), shutil.disk_usage(folder).free
    if needed > free:
        raise RenderError(
            f"{plan.score.id} needs {needed / 1e9:.1f} GB of disk to render its {plan.channels} "
            f"channels at {plan.rate} Hz, and {free / 1e9:.1f} GB is free: make some room first "
            "(`mph prune` lists the renders that can go)"
        )


def version(runner: Runner, tools: Tools) -> str:
    result = runner.run([tools.scsynth, "-v"])
    return (result.stdout or result.stderr).strip().splitlines()[0] if result.ok else "unknown"
