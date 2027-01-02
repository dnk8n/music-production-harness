"""Rendering one benchmark end to end (REQ-BEN-03, REQ-BEN-06, REQ-BEN-09, REQ-BEN-10).

score -> kit -> sounds (synth voices rendered once by SuperCollider) -> level
gains -> engine -> stems and master -> checks -> delivered AIFF -> ``report.json``.

The engine is Renoise when its bridge tool is installed (ADR-0009): mph
builds a small song with one track per voice, renders it, renders it again,
then renders each track alone for its stem. Without Renoise, SuperCollider
renders everything in one NRT pass, as in step 3. A benchmark with a melodic
voice (BM-BASS-01), a sidechain or a mix renders in SuperCollider. An
arranged track's Renoise take plays its melodic voices from samples of
their synths (REQ-REN-09), mixes them with Renoise's own devices (REQ-REN-10)
and ducks them with an automated Gainer (REQ-REN-11). Either way, each voice
is also rendered alone as a *template* for measuring. Everything for one
render lives in ``data_dir/renders/<id>/<score hash>/``.

A track's clip voices (spec/components/tracks.md, REQ-TRK-02) play bars of a
recording at its own tempo and level: Renoise loads each clip cut, sample for
sample, into ``work/clips``; SuperCollider plays the recording from each
clip's first frame. Each cue is checked against the recording itself rather
than a template.

A voice whose knobs turn (REQ-BEN-24) has a template for each setting its notes
start at, rendered in a pass of its own, as there can be hundreds. Its accents
and its level are measured with its knobs at rest, at the score's params.

A score with a mix (spec/components/mix.md) renders in SuperCollider in two
passes (REQ-MIX-04): the first writes each voice as it enters its strip (the
stems every check measures), the sidechain's targets before their dip, and
the master; the second writes the master alone, for the determinism check.
A SuperCollider take of a mastered track is then mastered by mph's own
limiter, to the score's loudness (REQ-MST-08).

The report also says what chance did to each voice that plays by chance
(REQ-BEN-20) and how syncopated each part is (REQ-BEN-21).
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import shutil
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from mph import __version__, checkout, retention
from mph.bench import (
    audio,
    checks,
    feedback,
    kit,
    levels,
    limiter,
    mastering,
    rerender,
    sampling,
    sc,
    scd,
    shape,
    syncopation,
    variety,
)
from mph.bench.score import (
    START,
    Event,
    Kind,
    Mastering,
    Play,
    Score,
    Variant,
    Voice,
    all_variants,
    clip_start_s,
    events,
    first_note,
    load,
    plays,
    renoise_take,
    rolled,
    unmixed,
    variant_of,
)
from mph.bench.score import (
    Plugged as PluggedTable,
)
from mph.catalogue.scanner import utc_now
from mph.config import AudioPolicy, Config
from mph.deliver import deliver
from mph.proc import Runner
from mph.renoise import bridge, luadata, surge
from mph.renoise import plan as song_plan

TEMPLATE_GAP_S = 2.0  # each template hit gets at least this long to itself
TURNED_GAP_S = 0.5  # and this long for a voice whose knobs turn, which has many more
TEMPLATE_HOLD_S = 0.75  # and is held at most this long, so a pad's release ends before the next
LEGATO_SLACK_S = 1e-6  # a note that starts as the one before falls silent isn't legato
NOTE_PART = 0.5  # of a step: how much of each note the accent check compares
PROBE_PITCH = 72  # C5: high enough that aliasing would show
PROBE_S = 1.0
PROBE_TAIL_S = 0.2
GLIDE_FROM_S = 0.3  # the slide starts here
GLIDE_HOLD_S = 0.6  # and the note slid into is held this long
GLIDE_MEASURE_S = 0.15  # its last part, once the glide and filter have settled
GLIDE_SEARCH = 2**0.5  # look for the pitch within half an octave of the target
# A pad plays its root alone, undetuned, strings without vibrato and an organ
# without its fifth or chorus, so the energy between harmonics is aliasing.
# A singing voice (REQ-BEN-19) sings without breath, hiss or a waver in its pitch,
# a horn without its air, its growl or the ground's reflection, a 303 without its
# drive (probed at its furthest on its own) and a kalimba without its box. A note
# that swells is up before it is measured: its rise spreads each harmonic too.
# A rave synth (REQ-BEN-28) holds one steady note: no second pitch under it, no
# fall or sweep of its pitch or filter, no organ and no sampler's grit.
ONE_NOTE = {
    "chord": 0.0,
    "held": 1.0,
    "detune": 0.0,
    "chorus": 0.0,
    "under": 0.0,
    "drop": 0.0,
    "fade": 0.0,
    "move": 0.0,
    "swoop": 0.0,
    "pwm": 0.0,
    "depth": 0.0,
    "organ": 0.0,
    "chiff": 0.0,
    "bits": 24.0,
    "crush": 1.0,
    "tape": 0.0,
}
PROBE_PARAMS = {
    **ONE_NOTE,
    "attack": 0.05,
    "cutoff": 8000.0,
    "resonance": 0.9,
    "envmod": 0.0,
    "accent": 0.0,
    "vibrato": 0.0,
    "fifth": 0.0,
    "breath": 0.0,
    "hiss": 0.0,
    "waver": 0.0,
    "air": 0.0,
    "growl": 0.0,
    "ground": 0.0,
    "drive": 0.0,
    "square": 0.0,
    "tines": 0.0,
    "knock": 0.0,
}
TUNE = "tune"  # a chopped break's own, in semitones from the pitch that fits its tempo
# The driven probe's: a filter that holds still, and one note.
AT_REST = {**ONE_NOTE, "envmod": 0.0, "accent": 0.0}
STEADY_PARAMS = {"vibrato": 0.0, "waver": 0.0}  # the glide probe's: a pitch that holds still
DELIVERY_CEILING_DBTP = -1.0  # benchmarks aren't mastered: keep them clear of clipping
RENDERS = "renders"
VOCAL = "vocal"  # the role of a recorded voice: a spoken line, a shout
ONESHOT_S = 2.0  # room for a synth voice's one-shot
PLUGIN_RING_S = 4.0  # and more for a plug-in's note to ring out, as it's measured (REQ-REN-15)
ONESHOT_FLOOR = 10 ** (-100 / 20)  # trailing silence below this is trimmed
ENGINES = ("auto", "renoise", "supercollider")
RENOISE_TIMEOUT_S = 600.0  # to start, build and save a job's songs
RENOISE_SECONDS_PER_SECOND = 1.0  # and each second it renders may take this long again
RENOISE_NULL_DB = -120.0  # REQ-AUD-05: Renoise renders null-test, not bit-identical
CLIP_TEMPO_SLACK_BPM = 0.01  # REQ-TRK-02: a clip plays at its recording's own tempo
CLIP_WINDOW_S = 0.5  # each cue is checked over this long near its start and its end
CLIP_EDGE_S = 0.02  # clear of the fades at a cue's ends
CLIP_SEARCH_S = 0.01  # how far either way a cue is looked for
CLIP_PART = 0.25  # the loudest window in a cue's first and last quarter is checked
SAMPLE_GAP_S = 0.25  # silence between a synth's samples in the render that makes them
SAMPLE_MARGIN_S = 0.01  # kept after each sample's release (REQ-REN-09)
FULL_SCALE = 1.0  # Renoise clips a float sample above this when it loads it (REQ-REN-09)
RENOISE_DEVICES = "renoise-devices.json"  # what the bridge tool found of Renoise's devices
RING_DB = -60.0  # a plug-in's note rings until it is this far under its peak (REQ-REN-15)
LEVEL_TAKES = ("", "-again")  # each plug-in voice's level note, rendered twice (REQ-REN-15)
CHANCE_LEVEL_RENDERS = 8  # and a voice that plays by chance this many times in all


@dataclass(frozen=True, slots=True)
class Outcome:
    folder: Path
    report: dict[str, object]

    @property
    def passed(self) -> bool:
        return bool(self.report["passed"])


@dataclass(slots=True)
class Rendered:
    """What an engine hands back for measuring and delivery."""

    master: audio.Audio
    # Rendered again, to compare with ``steady`` if there is one, else the master. A trial
    # renders its master once, and has no stems and no templates (REQ-BEN-26).
    again: audio.Audio | None = None
    stems: audio.Parts = field(default_factory=audio.Parts)
    reference: audio.Parts = field(default_factory=audio.Parts)  # each voice's own templates
    templates: list[Event] = field(default_factory=list)
    tools: dict[str, str] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)  # extra files for the report
    extra_checks: list[checks.Check] = field(default_factory=list)  # engine-specific
    dry: audio.Parts = field(default_factory=audio.Parts)  # sidechain targets, unducked
    releases: dict[str, float] = field(default_factory=dict)  # a plug-in voice's, as it rang
    sounds: dict[str, dict[str, object]] = field(default_factory=dict)  # a plug-in voice's kit
    steady: audio.Audio | None = None  # the master without the voices that play by chance
    chance: tuple[str, ...] = ()  # those voices, muted in ``steady`` and ``again``


@dataclass(frozen=True, slots=True)
class Setup:
    """Everything shared by both engines for one render."""

    score: Score
    choices: Sequence[kit.Choice]
    rate: int
    folder: Path
    found: Sequence[Event]
    plan: sc.Plan  # also used by Renoise for the break's slices and rate
    sounds: dict[str, Path]  # voice -> sound file (sample in place, or synth one-shot)


@dataclass(frozen=True, slots=True)
class Plugged:
    """The plug-in voices as their plug-in plays them (REQ-REN-15)."""

    setup: Setup  # with their gains
    plugins: dict[str, song_plan.Plugin] = field(default_factory=dict)
    rang: dict[str, float] = field(default_factory=dict)  # how long each note rang after its off
    sounds: dict[str, dict[str, object]] = field(default_factory=dict)  # each one's kit entry
    chance: tuple[str, ...] = ()  # the voices whose note came out different in a second render


def renders_dir(cfg: Config) -> Path:
    return cfg.data_dir / RENDERS


# --- breaks ---------------------------------------------------------------------------


def _slicing(score: Score, choices: Sequence[kit.Choice]) -> tuple[list[sc.Slice], float, int]:
    for voice, choice in zip(score.voices, choices, strict=True):
        if voice.chopped and choice.is_sample:
            signal, rate = audio.read(Path(choice.path))
            own = choice.bpm == voice.sound.bpm  # the score's word for it, taken as it is
            bpm = choice.bpm if own else audio.fit_tempo(choice.bpm, score.bpm)
            if choice.cuts:  # where the score says (REQ-BEN-27)
                points = [(round(a * rate), round((b - a) * rate)) for a, b in choice.cuts]
            else:
                cut = audio.hit_slices if voice.chop else audio.slice_points
                points = cut(audio.mono(signal), rate, bpm)
                if voice.last_slice > len(points):  # its spares: the same again
                    points = [*points, *points]
            tuned = 2 ** (dict(voice.params).get(TUNE, 0.0) / 12)  # as a sampler tunes it
            return [sc.Slice(s, n) for s, n in points], score.bpm / bpm * tuned, rate
    return [], 1.0, 0


def slice_edges(score: Score, found: Sequence[Event]) -> list[float]:
    return [e.time_s for e in found if e.slice and e.step]


# --- templates ------------------------------------------------------------------------


def _slid_into(own: Sequence[Event], event: Event) -> bool:
    """A note the previous one ties into: it glides in, with no onset of its own."""
    before = [e for e in own if e.time_s < event.time_s]
    return bool(before) and before[-1].tie


def _onsets(own: Sequence[Event]) -> list[Event]:
    return [e for e in own if not (e.pitch and _slid_into(own, e))]


def _timed(voice: Voice, own: Sequence[Event], release_s: float) -> list[Event]:
    """The onsets the timing check matches (REQ-BEN-01): all but those the voice's
    sound before them covers, held or in its release. A steady pitch looks the same a
    period later, and a hit that fades in for as long as a match listens is under
    whatever still plays, so a match there would measure the sound before, not the
    engine. A hit that starts at once is heard over the one before."""
    found = []
    sounding = -math.inf  # until when the voice's notes or hits so far sound
    for event in sorted(own, key=lambda e: e.time_s):
        controls = {**dict(voice.params), **dict(event.knobs)}
        if event.pitch:
            onset, covered = not _slid_into(own, event), True
            lasts = event.length_s + release_s
        else:
            onset, covered = True, controls.get("attack", 0.0) >= audio.TEMPLATE_MAX_S
            limit = controls.get("dur", voice.seconds) or math.inf  # 0: all of the recording
            lasts = limit + controls.get("release", 0.0)
        if onset and not (covered and event.time_s < sounding - LEGATO_SLACK_S):
            found.append(event)
        sounding = max(sounding, event.time_s + lasts)
    return found


def _kinds(own: Sequence[Event]) -> list[Event]:
    """One event per distinct sound of a voice: one, one per break slice, or one
    per pitch, accent, syllable (REQ-BEN-19) and setting of its knobs
    (REQ-BEN-24). Every accented note also gets an unaccented twin, so the
    accent can be measured against the same note, both with the knobs at rest."""
    seen: dict[Kind, Event] = {}
    for event in _onsets(own):
        seen.setdefault(event.kind, replace(event, tie=False))
    for event in list(seen.values()):
        if event.accent:
            for accent in (True, False):
                twin = replace(event, accent=accent, knobs=())
                seen.setdefault(twin.kind, twin)
    return [seen[k] for k in sorted(seen)]


def _templated(score: Score) -> list[Voice]:
    """The voices measured against templates: all but clip voices, which are
    checked against their recording (REQ-TRK-02)."""
    return [v for v in score.voices if not v.clips]


def releases(score: Score, plan: sc.Plan) -> dict[str, float]:
    """Each melodic voice's release, in seconds: how long a note sounds after
    its gate closes (spec/components/renoise.md, REQ-REN-09), at the longest
    its knobs turn it to."""
    return {
        voice.name: sampling.release_s(
            plan.choices[n].synthdef, {**plan.controls(n), **furthest(voice)}
        )
        for n, voice in enumerate(score.voices)
        if voice.melodic
    }


def fresh(plan: sc.Plan) -> tuple[str, ...]:
    """The voices that mph's rain plays, each stroke of which is another (REQ-BEN-30)."""
    return tuple(c.voice for c in plan.choices if c.synthdef == kit.WEATHER)


def comparable(found: Sequence[Event], fresh: Sequence[str]) -> list[Event]:
    """What a template can be held against (REQ-BEN-01): every hit and note, but of a
    voice whose every stroke is another only the first, which its template is."""
    first = {name: next((e for e in found if e.voice == name), None) for name in fresh}
    return [e for e in found if e.voice not in first or e is first[e.voice]]


def furthest(voice: Voice) -> dict[str, float]:
    """The highest value each of a voice's knobs turns to (REQ-BEN-24)."""
    return {lane.target: max(value for _, value in lane.points) for lane in voice.knobs}


def _held(event: Event) -> float:
    """How long a template note is held: as scored, up to TEMPLATE_HOLD_S. A
    match uses at most its first quarter second, and a long pad held for its
    whole length would still be ringing when the next template starts."""
    return min(event.length_s, TEMPLATE_HOLD_S)


def _slot_s(
    voice: Voice, own: Sequence[Event], releases: Mapping[str, float] | None = None
) -> float:
    """How long each of a voice's templates gets to itself: TEMPLATE_GAP_S,
    or longer when a note held TEMPLATE_HOLD_S and then released would still
    sound then, as a long pad's or a horn's would (REQ-BEN-01). A voice whose
    knobs turn has a template for nearly every note, so each gets only as long
    as its longest note needs, where the score says how long its notes last."""
    release = (releases or {}).get(voice.name, 0.0)
    if voice.knobs and (voice.melodic or voice.seconds):
        longest = max((_held(e) for e in own), default=0.0)
        return max(TURNED_GAP_S, max(longest, voice.seconds) + release + SAMPLE_MARGIN_S)
    return max(TEMPLATE_GAP_S, TEMPLATE_HOLD_S + release + SAMPLE_MARGIN_S)


def template_events(
    score: Score, found: Sequence[Event], releases: Mapping[str, float] | None = None
) -> list[Event]:
    """Each voice's distinct sounds, alone, at full velocity, one per slot.
    ``releases`` has each melodic voice's release in seconds."""
    out = []
    for voice in _templated(score):
        own = [e for e in found if e.voice == voice.name]
        slot = _slot_s(voice, own, releases)
        kinds = _kinds(own)
        out += [
            replace(e, step=0, time_s=n * slot, velocity=1.0, length_s=_held(e))
            for n, e in enumerate(kinds)
        ]
    return sorted(out, key=lambda e: (e.time_s, e.voice))


def template_score(score: Score, templates: Sequence[Event]) -> Score:
    """Each voice alone and dry: no chokes, sidechain, sections or mix."""
    longest = max((e.time_s for e in templates), default=0.0) + TEMPLATE_GAP_S
    dry = unmixed(score)
    voices = tuple(replace(v, chokes=()) for v in dry.voices)
    # Templates sit side by side, so a sidechain would duck one with another's hit.
    return replace(
        dry, bars=0, tail_s=longest, voices=voices, sidechain=None, sections=(), lead_bars=0
    )


def spaced_templates(
    score: Score, found: Sequence[Event], releases: Mapping[str, float] | None = None
) -> list[Event]:
    """Templates one after another on whole steps, so one small Renoise song
    holds them all. Each voice's are rendered alone (REQ-BEN-10)."""
    out: list[Event] = []
    step = 0
    for voice in _templated(score):
        own = [e for e in found if e.voice == voice.name]
        steps = math.ceil(_slot_s(voice, own, releases) / score.step_s)
        for kind in _kinds(own):
            at = step * score.step_s
            out.append(replace(kind, step=0, time_s=at, velocity=1.0, length_s=_held(kind)))
            step += steps
    return out


def _template(
    heard: audio.Audio, templates: Sequence[Event], voice: str, kind: Kind, rate: int
) -> audio.Audio:
    """One of a voice's sounds alone, from its templates as ``heard``: up to
    TEMPLATE_GAP_S of it, or until its next one starts."""
    hit = next(e for e in templates if e.voice == voice and e.kind == kind)
    later = [e.time_s - hit.time_s for e in templates if e.voice == voice and e.time_s > hit.time_s]
    start = hit.sample(rate)
    return heard[start : start + round(min(TEMPLATE_GAP_S, *later, math.inf) * rate)]


# --- measuring ------------------------------------------------------------------------


def _matched(
    score: Score,
    found: Sequence[Event],
    *,
    stems: Mapping[str, audio.Audio],
    reference: Mapping[str, audio.Audio],
    templates: Sequence[Event],
    rate: int,
    releases: Mapping[str, float],
    by_chance: Sequence[str],
) -> tuple[dict[str, list[audio.Match]], dict[str, float]]:
    """Each templated voice's hits found in its stem (REQ-BEN-01), and its
    templates' peak. A voice whose plug-in plays by chance has no hits found:
    its notes start anywhere in their cycle (REQ-REN-15). Its stem and its
    templates are read once each, from their files (REQ-TRK-06)."""
    matches: dict[str, list[audio.Match]] = {}
    peaks: dict[str, float] = {}
    for voice in _templated(score):
        own = [e for e in found if e.voice == voice.name]
        timed = _timed(voice, own, releases.get(voice.name, 0.0))
        times = [e.time_s for e in own]
        if voice.name not in by_chance:
            matches[voice.name] = []
        if not timed:
            continue
        alone, stem = reference[voice.name], stems[voice.name]
        for kind in sorted({e.kind for e in timed}):
            tpl = _template(alone, templates, voice.name, kind, rate)
            peaks[voice.name] = max(peaks.get(voice.name, 0.0), float(np.abs(tpl).max()))
            if voice.name in by_chance:
                continue
            group = [e for e in timed if e.kind == kind]
            matches[voice.name] += audio.match_hits(stem, tpl, group, rate, voice_times=times)
    return matches, peaks


def _accents(
    reference: Mapping[str, audio.Audio], templates: Sequence[Event], voice: str, rate: int
) -> list[tuple[audio.Audio, audio.Audio]]:
    """Each accented note a voice plays, and the same note unaccented, both with its
    knobs at rest, where the score sets them (REQ-BEN-24)."""
    accented = [t for t in templates if t.voice == voice and t.accent and not t.knobs]
    if not accented:
        return []
    alone = reference[voice]
    return [
        (
            _template(alone, templates, voice, t.kind, rate),
            _template(alone, templates, voice, replace(t, accent=False).kind, rate),
        )
        for t in accented
    ]


def _leaving_out(check: checks.Check, untimed: Sequence[str]) -> checks.Check:
    """A check on the hits found by template, saying which voices it leaves
    out because their plug-in plays by chance (REQ-REN-15)."""
    if not untimed:
        return check
    plays = "plays" if len(untimed) == 1 else "play"
    why = f"without {', '.join(untimed)}, which {plays} by chance (REQ-REN-15)"
    return replace(check, note="; ".join(filter(None, (check.note, why))))


def measure(
    score: Score,
    found: Sequence[Event],
    *,
    stems: Mapping[str, audio.Audio],
    reference: Mapping[str, audio.Audio],
    templates: Sequence[Event],
    rate: int,
    as_scored: bool = True,
    releases: Mapping[str, float] | None = None,
    fresh: Sequence[str] = (),
    by_chance: Sequence[str] = (),
    plugged: Sequence[str] = (),
) -> list[checks.Check]:
    """The checks on a take's stems. ``releases`` has each melodic voice's
    release in seconds, for what counts as a legato note (REQ-BEN-01), and
    ``fresh`` names the voices whose every stroke is another (REQ-BEN-30).
    ``by_chance`` names the voices whose plug-in plays by chance: their notes
    start anywhere in their cycle, so no template fits them to the sample,
    and they aren't timed (REQ-REN-15). ``plugged`` names every voice that
    plays a plug-in, whose patch decides how loud each velocity plays
    (REQ-REN-13)."""
    matches, peaks = _matched(
        score,
        comparable(found, fresh),
        stems=stems,
        reference=reference,
        templates=templates,
        rate=rate,
        releases=releases or {},
        by_chance=by_chance,
    )
    untimed = [v.name for v in _templated(score) if v.name in by_chance]
    found_checks = [
        _leaving_out(checks.timing(matches), untimed),
        _leaving_out(checks.velocity(matches, plugged), untimed),
    ]
    found_checks += checks.swing(score, matches)
    found_checks += checks.feel(score, matches)
    found_checks += checks.chokes(score, found, stems, peaks, rate)
    found_checks += checks.humanise(score, matches)
    for voice in (v for v in score.voices if v.melodic):
        own = [e for e in found if e.voice == voice.name]
        # A voice that plays by chance plays each template its own way, so an
        # accented note can't be told from its plain twin by them (REQ-REN-15).
        chancy = voice.name in by_chance
        pairs = [] if chancy else _accents(reference, templates, voice.name, rate)
        # Declared variants push controls to the ends of their range, where an accent
        # needn't get brighter (the filter is already open), so only the controls as
        # scored are held to it.
        found_checks += checks.accents(
            voice.name,
            pairs,
            rate,
            round(score.step_s * NOTE_PART * rate),
            brighter=as_scored,
        )
        if slid := [e for e in own if _slid_into(own, e)]:
            found_checks += checks.slides(voice.name, stems[voice.name], slid, rate)
    for voice in score.voices:
        if voice.chopped:
            edges = slice_edges(score, [e for e in found if e.voice == voice.name])
            found_checks.append(checks.edges(voice.name, stems[voice.name], edges, rate))
    return found_checks


# --- engines --------------------------------------------------------------------------


def pick_engine(requested: str, home: Path, *, only: str = "") -> str:
    """The engine to render in. ``only`` says why the score needs SuperCollider,
    if it does (``Score.supercollider_only``)."""
    if requested not in ENGINES:
        raise sc.RenderError(f"engine must be one of {', '.join(ENGINES)}")
    if only:
        if requested == "renoise":
            raise sc.RenderError(
                f"this benchmark has {only}, which only SuperCollider can play so far"
            )
        return "supercollider"
    if requested == "supercollider":
        return requested
    state = bridge.status(home)
    if requested == "renoise" and state != "ready":
        raise sc.RenderError(
            "Renoise can't render yet: run `mph renoise install`, then restart Renoise"
        )
    return "renoise" if state == "ready" else "supercollider"


def can_render(variant: Variant, home: Path, score: Score) -> str:
    """Why this take of a score can't render here, or "" when it can (REQ-BEN-07)."""
    if variant.engine != "renoise":
        return ""  # SuperCollider, or the engine REQ-BEN-10 picks, which falls back to it
    if only := score.supercollider_only:
        return f"{only} renders only in SuperCollider so far"
    if bridge.status(home) != "ready":
        return "Renoise isn't set up here (run `mph renoise install`)"
    return _no_surge(score)


def _no_surge(score: Score) -> str:
    """Why a score's Renoise take can't play here for want of Surge XT, or "". A track
    from a brief can play it on a computer whose owner never chose it (REQ-REN-15)."""
    playing = [v.name for v in score.voices if v.renoise and "surge" in v.renoise.plugin.lower()]
    if not playing or surge.installed():
        return ""
    return (
        f"Surge XT isn't installed here, and in Renoise it plays {', '.join(playing)} "
        "(run `mph install surge-xt --yes`: it's free)"
    )


def take(benchmark_id: str, variant: str, engine: str, home: Path) -> tuple[Score, Variant, str]:
    """A take's score, its variant, and the engine it renders in. Only the
    Renoise take plays a voice's plug-in, so only its score keeps them, and
    its sidechain ducks the plug-in voices the score says it does
    (REQ-REN-15)."""
    loaded = load(benchmark_id)
    score, chosen_variant = variant_of(loaded, variant or first_take(loaded, home, engine).name)
    asked = chosen_variant.engine or engine
    chosen = pick_engine(asked, home, only=score.supercollider_only)
    if chosen == "renoise" and (why := _no_surge(score)):
        if asked == "renoise":
            raise sc.RenderError(why)
        chosen = "supercollider"
    if chosen == "renoise":
        score = renoise_take(score)
    else:
        score = replace(score, voices=tuple(replace(v, renoise=None) for v in score.voices))
    return score, chosen_variant, chosen


def take_inputs(cfg: Config, score: Score, engine: str) -> str:
    """What shapes this take, as its report records it (REQ-BEN-14)."""
    return rerender.inputs(score, engine, asdict(cfg.audio))


def first_take(score: Score, home: Path, engine: str = "auto") -> Variant:
    """The first take that can render here, in the engine asked for if one was."""
    takes = [v for v in all_variants(score) if not can_render(v, home, score)]
    if engine != "auto":
        takes = [v for v in takes if v.engine == engine] or [v for v in takes if not v.engine]
    return next(iter(takes), all_variants(score)[0])


def _fit(data: audio.Audio, frames: int) -> audio.Audio:
    """Trim or zero-pad to an exact length, so renders line up sample for sample."""
    if len(data) >= frames:
        return data[:frames]
    return np.vstack([data, np.zeros((frames - len(data), data.shape[1]), dtype=data.dtype)])


def _passes(
    runner: Runner, tools: sc.Tools, setup: Setup
) -> tuple[audio.Parts, audio.Parts, audio.Audio, audio.Audio]:
    """The stems, the sidechain's targets before their dip, the master, and the
    master again. A mix renders in two passes (REQ-MIX-04); otherwise the
    master is the stems' sum, and the targets are rendered again with the
    sidechain bypassed (REQ-BEN-12). Each part goes from its pass to a file of
    its own (REQ-TRK-06)."""
    score, plan, found, work = setup.score, setup.plan, setup.found, setup.folder / "work"
    names = [v.name for v in score.voices]
    first = sc.render(runner, tools, plan, found, work / "render.wav")
    stems = audio.in_folder(setup.folder / "stems", names)
    if not score.mixed:
        audio.apart(first, stems.paths)
        again = audio.in_folder(work / "again", names)
        audio.apart(sc.render(runner, tools, plan, found, work / "again.wav"), again.paths)
        return stems, _bypassed(runner, tools, setup), audio.mixdown(stems), audio.mixdown(again)
    dry, master = audio.in_folder(work / "dry", plan.layout.targets), work / "master.wav"
    audio.apart(first, [*stems.paths, *dry.paths, master])  # as the pass's channels run
    second = replace(plan, master_only=True)
    over = sc.render(runner, tools, second, found, work / "again.wav")
    return stems, dry, audio.read(master)[0], audio.read(over)[0]


def _trial(runner: Runner, tools: sc.Tools, setup: Setup) -> audio.Audio:
    """A trial's one pass: its master, with no stem kept (REQ-BEN-26). A score with
    no mix has no master strip, so its voices are rendered apart and added up."""
    messages, plan = _master_pass(setup)
    path = sc.render(runner, tools, plan, setup.found, messages.with_suffix(".wav"))
    if setup.score.mixed:
        return audio.read(path)[0]
    voices = audio.in_folder(path.parent / "voices", [v.name for v in setup.score.voices])
    audio.apart(path, voices.paths)
    return audio.mixdown(voices)


def _render_supercollider(
    runner: Runner, tools: sc.Tools, setup: Setup, *, stems: bool = True
) -> Rendered:
    score, plan, found, work = setup.score, setup.plan, setup.found, setup.folder / "work"
    made_by = {"scsynth": sc.version(runner, tools)}

    def code() -> dict[str, str]:  # from the pass that made the master (REQ-BEN-23)
        name = f"{score.id} {score.title}"
        return {"supercollider": scd.write(setup.folder, *_master_pass(setup), name)}

    if not stems:
        return Rendered(master=_trial(runner, tools, setup), tools=made_by, files=code())
    parts, dry, master, again = _passes(runner, tools, setup)
    templates = template_events(score, comparable(found, fresh(plan)), releases(score, plan))
    return Rendered(
        master=master,
        again=again,
        stems=parts,
        reference=_references(runner, tools, plan, templates, work),
        templates=templates,
        tools=made_by,
        files=code(),
        extra_checks=probe(runner, tools, setup.plan, work) + _ducking(setup, parts, dry),
        dry=dry,
    )


def _references(
    runner: Runner, tools: sc.Tools, plan: sc.Plan, templates: Sequence[Event], work: Path
) -> audio.Parts:
    """Every voice's templates, rendered: in one pass, but for the voices whose
    knobs turn, whose hundreds would make every other voice's file as long
    (REQ-BEN-24), so each of those has a pass of its own."""
    score = plan.score
    turned = [v.name for v in score.voices if v.knobs]
    together = [t for t in templates if t.voice not in turned]
    found = audio.in_folder(work / "templates", [v.name for v in score.voices])
    if together or not turned:
        whole = replace(plan, score=template_score(score, together))
        file = sc.render(runner, tools, whole, together, work / "templates.wav")
        audio.apart(file, found.paths)
    passes = {}
    for name in turned:
        own = [t for t in templates if t.voice == name]
        alone = plan.alone(name)
        alone = replace(alone, score=template_score(alone.score, own))
        passes[name] = sc.render(runner, tools, alone, own, work / f"templates-{name}.wav")
    return audio.Parts(passes).over(found)


def _master_pass(setup: Setup) -> tuple[Path, sc.Plan]:
    """The OSC score of the pass that makes the master, and its plan (as
    ``_passes`` renders it): a mix's second pass, which renders the master
    alone; otherwise the one pass, with each voice on its own channels."""
    work = setup.folder / "work"
    if setup.score.mixed:
        return work / "again.osc", replace(setup.plan, master_only=True)
    return work / "render.osc", setup.plan


def _bypassed(runner: Runner, tools: sc.Tools, setup: Setup) -> audio.Parts:
    """The sidechain's targets rendered again with the sidechain bypassed."""
    score, plan, work = setup.score, setup.plan, setup.folder / "work"
    chain = score.sidechain
    if chain is None or not chain.active:
        return audio.Parts()
    bypassed = replace(plan, score=replace(score, sidechain=replace(chain, depth_db=0.0)))
    voices = audio.in_folder(work / "dry", [v.name for v in score.voices])
    audio.apart(sc.render(runner, tools, bypassed, setup.found, work / "dry.wav"), voices.paths)
    return audio.in_folder(work / "dry", chain.targets)


def _ducking(
    setup: Setup, stems: audio.Parts, dry: audio.Parts, by_chance: Sequence[str] = ()
) -> list[checks.Check]:
    """REQ-BEN-12: the dip, measured as the ducked targets against the targets
    before it, and in the whole mix when it is there to pump. In a mix the
    voices are summed as they enter their strips. A
    target whose plug-in plays by chance is measured in the whole mix only:
    its stem and its dry render are two renders, which part at every note,
    so its own dips can't be told from chance (REQ-REN-15)."""
    score, plan = setup.score, setup.plan
    chain = score.sidechain
    if chain is None or not chain.active:
        return []
    hits = [e.sample(plan.rate) / plan.rate for e in setup.found if e.voice == chain.trigger]
    targets = [t for t in chain.targets if _under(setup, t, hits)]
    if not targets:
        return []
    found = []
    for target in (t for t in targets if t not in by_chance):
        found += checks.sidechain(chain, target, stems[target], dry[target], hits, rate=plan.rate)
    if not chain.pumps:  # it only makes room for the trigger, so there's no pump to hear
        return found
    # The whole mix, ducked and as bypass would have it, weighted as loudness is,
    # after the hits where a target sounds, without the vocals riding on top.
    music = [name for name in stems if name not in riding(score)]
    ducked = audio.k_weighted(audio.mixdown(stems, music), plan.rate)
    bypass = audio.k_weighted(audio.mixdown(dry.over(stems), music), plan.rate)
    heard = audio.mixdown(dry, targets)
    under, after = (
        audio.window_changes(
            ducked, bypass, hits, rate=plan.rate, start_s=lo, end_s=hi, heard=heard
        )
        for lo, hi in (checks.MIX_UNDER_KICK_S, checks.MIX_AFTER_KICK_S)
    )
    mixed = checks.sidechain_mix(under, after, len(hits))
    if chancy := [t for t in targets if t in by_chance]:
        plays = "plays" if len(chancy) == 1 else "play"
        why = f"measured here only: {', '.join(chancy)} {plays} by chance (REQ-REN-15)"
        mixed = [replace(c, note="; ".join(filter(None, (c.note, why)))) for c in mixed]
    return found + mixed


def riding(score: Score) -> set[str]:
    """The voices left out of the whole-mix pump (REQ-BEN-12): vocals the
    sidechain leaves alone, recordings like a remix's vocals or a spoken line,
    or synths that sing, ride on top of it."""
    targets = score.sidechain.targets if score.sidechain else ()
    vocals = {v.name for v in score.voices if v.clips or v.sings or v.sound.role == VOCAL}
    return vocals - set(targets)


def _under(setup: Setup, target: str, hits: Sequence[float]) -> bool:
    """True when one of the target's notes is held under a trigger hit. An
    excerpt can leave a target out, and a pad may only play where the kick
    rests: then there's no dip to hear or measure (REQ-BEN-12)."""
    step = setup.score.step_s
    spans = [(e.time_s, e.time_s + max(e.length_s, step)) for e in setup.found if e.voice == target]
    return any(start <= hit < end for start, end in spans for hit in hits)


def _probe_render(
    runner: Runner, tools: sc.Tools, plan: sc.Plan, voice: Voice, *, notes: list[Event], out: Path
) -> audio.Audio:
    """Some notes from one voice, alone and dry, with that voice's controls set as given."""
    dry = unmixed(plan.score)
    voices = tuple(replace(voice, strip=None) if v.name == voice.name else v for v in dry.voices)
    length = max(e.time_s + e.length_s for e in notes) + PROBE_TAIL_S
    score = replace(dry, voices=voices, bars=0, tail_s=length, sections=(), lead_bars=0)
    data, _ = audio.read(sc.render(runner, tools, replace(plan, score=score), notes, out))
    return audio.split(data, [v.name for v in voices])[voice.name]


def probe(runner: Runner, tools: sc.Tools, plan: sc.Plan, work: Path) -> list[checks.Check]:
    """Each melodic voice alone, in up to three short renders: a high, open,
    resonant note, measured for energy between its harmonics (aliasing,
    REQ-AUD-04), and for a voice with drive its own highest note at the
    furthest its knobs go; and the score's first slide, with the note slid
    into held until it settles, measured for pitch with any vibrato or waver
    off. A recording isn't made of one note's harmonics, so it has no
    aliasing probe (REQ-BEN-25)."""
    found: list[checks.Check] = []
    for index, voice in enumerate(plan.score.voices):
        if not voice.melodic:
            continue
        own = [e for e in events(plan.score) if e.voice == voice.name]
        if not plan.choices[index].is_sample:
            found += [
                _aliasing(runner, tools, plan, probed, name=name, pitch=pitch, work=work)
                for name, probed, pitch in _probed(plan, index, own)
            ]
        pair = next(((a, b) for a, b in itertools.pairwise(own) if a.tie), None)
        if pair is not None:
            found.append(_glide(runner, tools, plan, voice, pair=pair, work=work))
    return found


def _probed(plan: sc.Plan, index: int, own: Sequence[Event]) -> list[tuple[str, Voice, int]]:
    """The notes a synth voice is probed for aliasing on: what each is called,
    the voice with its controls set for it, and its pitch."""
    voice = replace(plan.score.voices[index], chord=(), knobs=())  # one note alone (REQ-BEN-18)
    opened = {**dict(voice.params), **PROBE_PARAMS}
    found = [(voice.name, replace(voice, params=tuple(sorted(opened.items()))), PROBE_PITCH)]
    driven = {**plan.controls(index), **furthest(plan.score.voices[index]), **AT_REST}
    if driven.get("drive", 0.0) > 0 and own:
        highest = max(e.pitch for e in own)
        driven_voice = replace(voice, params=tuple(sorted(driven.items())))
        found.append((f"{voice.name}, driven,", driven_voice, highest))
    return found


def _aliasing(
    runner: Runner,
    tools: sc.Tools,
    plan: sc.Plan,
    voice: Voice,
    *,
    name: str,
    pitch: int,
    work: Path,
) -> checks.Check:
    note = Event(voice.name, 0, 0.0, 1.0, pitch=pitch, length_s=PROBE_S)
    out = work / f"probe-{name.replace(', ', '-').rstrip(',')}.wav"
    stem = _probe_render(runner, tools, plan, voice, notes=[note], out=out)
    level = audio.inharmonic_db(stem, plan.rate, sc.hz(pitch), (0.2, PROBE_S - 0.05))
    return checks.aliasing(name, level)


def _glide(
    runner: Runner,
    tools: sc.Tools,
    plan: sc.Plan,
    voice: Voice,
    *,
    pair: tuple[Event, Event],
    work: Path,
) -> checks.Check:
    first, second = pair
    notes = [
        replace(first, step=0, time_s=0.0, velocity=1.0, knobs=()),
        replace(second, step=1, time_s=GLIDE_FROM_S, velocity=1.0, length_s=GLIDE_HOLD_S, knobs=()),
    ]
    steady = replace(  # one note of a chord, as the aliasing probe plays (REQ-BEN-18)
        voice,
        params=tuple(sorted({**dict(voice.params), **STEADY_PARAMS}.items())),
        chord=(),
        knobs=(),
    )
    stem = _probe_render(
        runner, tools, plan, steady, notes=notes, out=work / f"glide-{voice.name}.wav"
    )
    end = GLIDE_FROM_S + GLIDE_HOLD_S
    settled = stem[round((end - GLIDE_MEASURE_S) * plan.rate) : round(end * plan.rate)]
    target = sc.hz(second.pitch)
    heard = audio.pitch_hz(settled, plan.rate, target / GLIDE_SEARCH, target * GLIDE_SEARCH)
    return checks.glide(voice.name, abs(1200 * math.log2(heard / target)) if heard else math.inf)


def renoise_tracks(
    setup: Setup,
    clips: dict[str, list[Path]] | None = None,
    synths: dict[str, song_plan.Synth] | None = None,
    plugins: Mapping[str, song_plan.Plugin] | None = None,
) -> list[song_plan.Track]:
    """One track per voice. A clip voice's track loads its cut clips (REQ-TRK-02),
    a melodic voice's its synth's samples (REQ-REN-09), and a voice that plays
    a plug-in the plug-in (REQ-REN-15)."""
    plan = setup.plan
    tracks = []
    for n, (voice, choice) in enumerate(zip(setup.score.voices, setup.choices, strict=True)):
        semitones, starts, numbers = 0.0, tuple[int, ...](), tuple[int, ...]()
        copies, lengths = tuple[song_plan.Copy, ...](), tuple[float, ...]()
        if voice.chopped:
            semitones = 12 * math.log2(plan.slice_rate)
            starts = tuple(sorted({s.start for s in plan.slices}))
            numbers = tuple(starts.index(s.start) + 1 for s in plan.slices)
        if voice.chop and choice.is_sample:
            copies = chop_copies(setup, voice, Path(choice.path), semitones)
            lengths = tuple(s.frames / plan.break_rate / plan.slice_rate for s in plan.slices)
        cut = (clips or {}).get(voice.name, [])
        synth = (synths or {}).get(voice.name)
        plugin = (plugins or {}).get(voice.name)
        own = voice.clips or synth is not None or plugin is not None
        tracks.append(
            song_plan.Track(
                name=voice.name,
                sample="" if own else str(setup.sounds[choice.voice]),
                gain=plan.gains[n] if plan.gains else 1.0,
                semitones=semitones,
                slices=starts,
                numbers=numbers if numbers != tuple(range(1, len(numbers) + 1)) else (),
                clips=tuple((str(f), c.name) for f, c in zip(cut, voice.clips, strict=True))
                if voice.clips
                else None,
                synth=synth,
                plugin=plugin,
                copies=copies,
                lengths=lengths,
            )
        )
    return tracks


def chop_copies(
    setup: Setup, voice: Voice, sample: Path, semitones: float
) -> tuple[song_plan.Copy, ...]:
    """A chopped break's other instruments in Renoise (REQ-REN-16): one for each
    pitch and direction its slices play at, besides plain. A reversed one plays
    the break's first bar backwards, which is written once into ``work/`` at
    the break's own rate and depth, sliced where the slices end."""
    plan = setup.plan
    wanted = sorted(
        {(e.shift, e.backwards) for e in setup.found if e.voice == voice.name} - {(0, False)},
        key=lambda pair: (pair[1], pair[0]),
    )
    if not wanted:
        return ()
    starts = tuple(sorted({s.start for s in plan.slices}))
    bar = max(s.start + s.frames for s in plan.slices)
    backwards = ""
    if any(reverse for _, reverse in wanted):
        target = setup.folder / "work" / f"{voice.name} reversed{sample.suffix}"
        backwards = str(audio.reversed_copy(sample, bar, target))
    ends = tuple(sorted({bar - (s.start + s.frames) for s in plan.slices}))
    copies = []
    for shift, reverse in wanted:
        words = [*(["reversed"] if reverse else []), *([f"{shift:+d}"] if shift else [])]
        copies.append(
            song_plan.Copy(
                name=" ".join([voice.name, *words]),
                sample=backwards if reverse else str(sample),
                semitones=semitones + shift,
                slices=ends if reverse else starts,
                shift=shift,
                backwards=reverse,
            )
        )
    return tuple(copies)


def synth_samples(runner: Runner, tools: sc.Tools, setup: Setup) -> dict[str, song_plan.Synth]:
    """Each melodic voice's sounds sampled from its synth, for Renoise (REQ-REN-09):
    every pitch it plays, plain and accented, on every syllable it sings
    (REQ-BEN-19), a chord whole at its root, one after another in one
    SuperCollider render, each held for its longest note plus the synth's
    release, at full velocity and unit gain. They go in the render folder's
    ``sounds/<voice>/``. A voice that plays nothing in this take has nothing
    to sample, and its track keeps the synth's one-shot; a voice that plays a
    plug-in (REQ-REN-15) has none either."""
    score, plan = setup.score, setup.plan
    notes: list[Event] = []
    windows: dict[str, list[tuple[sampling.Sound, float, float]]] = {}
    timing: dict[str, tuple[float, float]] = {}
    sung: dict[str, list[str]] = {}  # each voice's syllables, in the order it first sings them
    for voice, choice in zip(score.voices, plan.choices, strict=True):
        own = [e for e in setup.found if e.voice == voice.name]
        if not voice.melodic or not own or voice.renoise is not None:  # nothing to sample
            continue
        params = {**choice.params, **dict(voice.params)}
        release = sampling.release_s(choice.synthdef, params)
        timing[voice.name] = release, sampling.glide_s(choice.synthdef, params)
        at, windows[voice.name] = 0.0, []
        sung[voice.name] = list(dict.fromkeys(e.syllable for e in own))
        for sound, held in sorted(sampling.sounds(own).items()):
            pitch, accent, syllable = sound
            notes.append(
                Event(
                    voice.name, 0, at, 1.0, pitch=pitch, accent=accent, length_s=held,
                    syllable=syllable,
                )
            )  # fmt: skip
            span = held + release + SAMPLE_MARGIN_S
            windows[voice.name].append((sound, at, span))
            at += span + SAMPLE_GAP_S
    if not notes:
        return {}
    end = max(at + span for found in windows.values() for _, at, span in found)
    solo = replace(plan, score=replace(template_score(score, notes), tail_s=end), gains=())
    work = setup.folder / "work"
    stems = audio.in_folder(work / "samples", [v.name for v in score.voices])
    audio.apart(sc.render(runner, tools, solo, notes, work / "samples.wav"), stems.paths)
    synths = {
        name: _sampled(setup, name, found, stems[name], order=sung[name], timing=timing[name])
        for name, found in windows.items()
    }
    shutil.rmtree(work / "samples")
    return synths


def _sampled(
    setup: Setup,
    name: str,
    found: Sequence[tuple[sampling.Sound, float, float]],
    stem: audio.Audio,
    *,
    order: Sequence[str],
    timing: tuple[float, float],
) -> song_plan.Synth:
    """One voice's samples, cut from its render into ``sounds/<voice>/``.
    Renoise clips a float sample above full scale when it loads it, so when
    any of them peaks above it they are all lowered by the same factor to
    peak at full scale, and the factor goes back on their volume (REQ-REN-09)."""
    rate = setup.plan.rate
    cuts = [stem[round(at * rate) : round(at * rate) + round(span * rate)] for _, at, span in found]
    boost = max([FULL_SCALE, *(float(np.abs(cut).max(initial=0.0)) for cut in cuts)]) / FULL_SCALE
    zones: dict[tuple[str, bool], list[song_plan.Zone]] = {}
    for ((pitch, accent, syllable), _, _), cut in zip(found, cuts, strict=True):
        label = "".join((f"-{syllable}" if syllable else "", "-accent" if accent else ""))
        path = setup.folder / "sounds" / name / f"{pitch}{label}.wav"
        audio.write_float(path, cut / boost, rate)
        zone = song_plan.Zone(str(path), song_plan.renoise_note(pitch))
        zones.setdefault((syllable, accent), []).append(zone)
    families = tuple(
        song_plan.Family(tuple(zones[key]), key[1], key[0])
        for key in sorted(zones, key=lambda k: (order.index(k[0]), k[1]))
    )
    return song_plan.Synth(families, *timing, boost=boost)


def cut_clips(setup: Setup) -> dict[str, list[Path]]:
    """Each clip of each clip voice cut from its recording, sample for sample at
    the recording's own rate, into ``work/clips`` (REQ-TRK-02, REQ-AUD-02)."""
    score, folder = setup.score, setup.folder / "work" / "clips"
    found: dict[str, list[Path]] = {}
    for voice in (v for v in score.voices if v.clips):
        rate = setup.plan.rates[voice.name]
        found[voice.name] = []
        for n, clip in enumerate(voice.clips, start=1):
            first = round(clip_start_s(score, voice, clip) * rate)
            data = audio.read_frames(
                setup.sounds[voice.name], first, round(clip.bars * score.bar_s * rate)
            )
            path = folder / voice.name / f"{n:02d}.wav"
            audio.write_float(path, data, rate)
            found[voice.name].append(path)
    return found


def _ducked(score: Score) -> tuple[str, ...]:
    """The voices an active sidechain ducks (REQ-BEN-12)."""
    chain = score.sidechain
    return chain.targets if chain is not None and chain.active else ()


def null_apart(score: Score, chance: Sequence[str]) -> bool:
    """Whether the null test takes two renders of its own (REQ-AUD-05): without
    the voices that play by chance (REQ-REN-15), and before the Maximizer, which
    turns differences far under the test's limit into larger ones when it works
    hard. Otherwise the delivered render is compared with one more."""
    return bool(chance) or score.mastering is not None


def renoise_job(
    setup: Setup,
    clips: dict[str, list[Path]] | None = None,
    synths: dict[str, song_plan.Synth] | None = None,
    plugins: Mapping[str, song_plan.Plugin] | None = None,
    rang: Mapping[str, float] | None = None,
    *,
    chance: Sequence[str] = (),
    stems: bool = True,
) -> tuple[dict[str, Any], list[Event]]:
    """The songs to build and render: the score, with each voice's stem dry and
    each ducked voice once more without its duck (REQ-REN-03), and the
    templates, each voice's alone (REQ-BEN-10). ``rang`` has how long each
    plug-in voice's note rang after its note-off, and ``chance`` the voices
    whose plug-in plays by chance: the master is rendered twice more without
    them, for the null test (REQ-REN-15), and before the Maximizer if it has one
    (REQ-AUD-05). Without ``stems`` the song renders its master and no more: a
    trial (REQ-BEN-26)."""
    score, folder, work = setup.score, setup.folder, setup.folder / "work"
    tracks = renoise_tracks(setup, clips, synths, plugins)
    # The first render of a freshly built song starts ~30 samples late, so warm up first.
    warm_up: dict[str, Any] = {"file": str(work / "warm-up.wav")}
    renders: list[Any] = [warm_up, {"file": str(work / "render.wav")}]
    if stems:
        renders += _part_renders(score, work, chance)
    main = song_plan.song(
        score,
        setup.found,
        tracks,
        rate=setup.rate,
        save=str(folder / f"{score.id}.xrns"),
        renders=renders,
    )
    if not stems:
        return {"songs": [main]}, []
    templates = spaced_templates(
        score, setup.found, {**releases(score, setup.plan), **(rang or {})}
    )
    solo_score = template_score(score, templates)
    heard = _template_voices(templates)
    reference = song_plan.song(
        solo_score,
        templates,
        [replace(t, clips=()) if t.clips else t for t in tracks],  # clips have no templates
        rate=setup.rate,
        save=str(work / "templates.xrns"),
        renders=[warm_up]
        + [
            {"file": str(work / _template_file(v.name)), "solo": n}
            for n, v in enumerate(score.voices, start=1)
            if v.name in heard
        ],
        seconds=solo_score.length_s,
    )
    return {"songs": [main, reference]}, templates


def _part_renders(score: Score, work: Path, chance: Sequence[str]) -> list[dict[str, Any]]:
    """What a render in full makes besides its master: the null test's renders,
    each voice's stem, and each ducked voice without its duck."""
    renders: list[dict[str, Any]] = []
    if null_apart(score, chance):
        null: dict[str, Any] = {"mode": "null"} if score.mastering is not None else {}
        if chance:
            null["mute"] = [n for n, v in enumerate(score.voices, start=1) if v.name in chance]
        renders.append({"file": str(work / "steady.wav"), **null})
        renders.append({"file": str(work / "again.wav"), **null})
    else:
        renders.append({"file": str(work / "again.wav")})
    renders += [
        {"file": str(work / f"stem-{v.name}.wav"), "solo": n, "mode": "stem"}
        for n, v in enumerate(score.voices, start=1)
    ]
    renders += [
        {"file": str(work / f"dry-{v.name}.wav"), "solo": n, "mode": "dry"}
        for n, v in enumerate(score.voices, start=1)
        if v.name in _ducked(score)
    ]
    return renders


def _template_voices(templates: Sequence[Event]) -> list[str]:
    """The voices that have templates, in the order they come."""
    return list(dict.fromkeys(t.voice for t in templates))


def _template_file(voice: str) -> str:
    """The render of the templates song with only ``voice`` heard (REQ-BEN-10)."""
    return f"templates-{voice}.wav"


def renoise_timeout_s(job: dict[str, Any]) -> float:
    """How long a job may take: time to start and save, and time for each
    second of audio it renders, so an 8-minute track gets longer than a
    benchmark (spec/components/tracks.md)."""
    rendered_s = sum(
        len(song["renders"]) * float(song["lines"]) * 60.0 / song["bpm"] / song["lpb"]
        for song in job["songs"]
    )
    return RENOISE_TIMEOUT_S + RENOISE_SECONDS_PER_SECOND * float(rendered_s)


def _keep_devices(folder: Path, outcome: dict[str, Any]) -> None:
    """What the bridge tool found of each kind of Renoise device the song used,
    and what each of the song's mixer devices showed once built (REQ-REN-03),
    kept beside the render, whether it built or not."""
    kinds = outcome.get("devices")
    if kinds:
        found = {"kinds": kinds, "built": outcome.get("shown") or []}
        (folder / RENOISE_DEVICES).write_text(json.dumps(found, indent=2) + "\n", "utf-8")


def _plugged(score: Score) -> set[str]:
    """The voices that play a plug-in: only a Renoise take keeps their tables
    (REQ-REN-15)."""
    return {v.name for v in score.voices if v.renoise is not None}


def _read_render(path: Path, rate: int, leads: Mapping[str, float] | None = None) -> audio.Audio:
    """A render, read and then deleted: renders are made again on demand
    (ADR-0010). ``leads`` has how long each render's song's lead-in lasts,
    which is cut off, so the music starts at its first sample (REQ-REN-13)."""
    data, found = audio.read(path)
    if found != rate:
        raise sc.RenderError(f"Renoise rendered {path.name} at {found} Hz, not {rate}")
    path.unlink()
    return data[round((leads or {}).get(str(path), 0.0) * rate) :]


def _lead_ins(job: Mapping[str, Any]) -> dict[str, float]:
    """Each render file of a job, and how long its song's lead-in lasts (REQ-REN-13)."""
    return {
        str(wanted["file"]): song_plan.lead_in_s(song)
        for song in job["songs"]
        for wanted in song["renders"]
    }


def _framed_by(voices: Sequence[Voice]) -> dict[tuple[str, str], str]:
    """Each plug-in the voices play, with its format ("" for the first found),
    and the first voice that plays it."""
    found: dict[tuple[str, str], str] = {}
    for voice in voices:
        if voice.renoise is not None:
            found.setdefault((voice.renoise.plugin, voice.renoise.kind), voice.name)
    return found


def framing_job(setup: Setup, voices: Sequence[Voice]) -> dict[str, Any]:
    """A song of its own that loads each plug-in the voices play, bare, on the
    track of the first voice that plays it, so the result shows Surge XT's
    state as Renoise frames it (REQ-REN-15)."""
    tracks = [
        song_plan.Track(voice, "", 1.0, plugin=song_plan.Plugin(name, kind))
        for (name, kind), voice in _framed_by(voices).items()
    ]
    save = str(setup.folder / "work" / "plug-ins.xrns")
    bare = template_score(setup.score, [])
    return {"songs": [song_plan.song(bare, [], tracks, rate=setup.rate, save=save, renders=[])]}


def framings(outcome: Mapping[str, Any], voices: Sequence[Voice]) -> dict[tuple[str, str], str]:
    """Each plug-in's state as Renoise framed it in the framing job, by plug-in and format."""
    presets = {
        str(p.get("track")): str(p.get("preset") or "")
        for song in outcome.get("shown") or []
        for p in song.get("plugins") or []
    }
    found = {}
    for (name, kind), voice in _framed_by(voices).items():
        try:
            found[name, kind] = surge.preset_chunk(presets.get(voice, ""))
        except surge.SurgeError as missing:
            raise sc.RenderError(f"Renoise showed no state for {name}: {missing}") from None
    return found


def patches(voices: Sequence[Voice]) -> dict[str, surge.Patch]:
    """Each plug-in voice's patch, read from its file in Surge XT's data folder,
    with the formulas and modulation routings its score writes into it (REQ-REN-15)."""
    found = {}
    for voice in voices:
        table = voice.renoise
        assert table is not None  # noqa: S101 - only plug-in voices come here
        if "surge" not in table.plugin.lower():
            raise sc.RenderError(
                f"{voice.name}: mph reads Surge XT's patches, not {table.plugin}'s"
            )
        path = surge.DATA / table.patch
        try:
            _, patch = surge.read_fxp(path.read_bytes())
            routes = ((r.source, r.target, r.depth, r.output) for r in table.route)
            built = surge.with_formulas(patch, dict(table.formula))
            found[voice.name] = surge.with_routes(built, routes)
        except OSError:
            raise sc.RenderError(f"{voice.name}: Surge XT has no patch {path}") from None
        except surge.SurgeError as bad:
            raise sc.RenderError(f"{voice.name}: {path}: {bad}") from None
    return found


def _replaced_by(patch: surge.Patch) -> Callable[[surge.Patch], surge.Patch]:
    return lambda _: patch


def plugin_instruments(
    voices: Sequence[Voice],
    read: Mapping[str, surge.Patch],
    framed: Mapping[tuple[str, str], str],
) -> dict[str, song_plan.Plugin]:
    """Each voice's plug-in: its patch put in the state as Renoise frames it,
    then the knobs the score turns, by raw value, the types first, and how
    far its notes are moved (REQ-REN-15)."""
    found = {}
    for voice in voices:
        table = voice.renoise
        assert table is not None  # noqa: S101 - only plug-in voices come here
        chunk = surge.with_patch(framed[table.plugin, table.kind], _replaced_by(read[voice.name]))
        turns = {t.name: t for t in table.turn}
        order = surge.in_turning_order(turns)
        settings = tuple(song_plan.Setting(n, turns[n].raw, "raw", turns[n].shows) for n in order)
        types = sum(surge.picks_type(n) for n in order)
        found[voice.name] = song_plan.Plugin(
            table.plugin, table.kind, chunk, settings, types=types, transpose=table.transpose
        )
    return found


def _own(setup: Setup, voice: str) -> list[Event]:
    return [e for e in setup.found if e.voice == voice]


def level_job(
    setup: Setup,
    voices: Sequence[Voice],
    plugins: Mapping[str, song_plan.Plugin],
    takes: Sequence[str] = LEVEL_TAKES,
    save: str = "levels.xrns",
) -> tuple[dict[str, Any], list[Event]]:
    """A song that plays each plug-in voice's first note (a drum's hit) on its
    plug-in at unit volume, rendered voice by voice, once for each of
    ``takes``, with room for its release: two renders that differ show a voice
    whose plug-in plays by chance (REQ-REN-15). The note is hit as the take
    hits a plain one: at full velocity, or softer in a melodic voice with
    accents (REQ-REN-13), as SuperCollider's one-shot is an unaccented note."""
    score, work = setup.score, setup.folder / "work"
    hits = [
        replace(hit, velocity=hit.velocity * song_plan.plain_velocity(_own(setup, hit.voice)))
        if hit.pitch
        else hit
        for hit in oneshot_hits(score, [v.name for v in voices])
    ]
    tail = max(ONESHOT_S, *(h.length_s for h in hits)) + PLUGIN_RING_S
    solo = replace(template_score(score, hits), tail_s=tail)
    tracks = [song_plan.Track(v.name, "", 1.0, plugin=plugins[v.name]) for v in voices]
    renders: list[dict[str, luadata.Data]] = [{"file": str(work / "level-warm-up.wav")}]
    renders += [  # after a warm-up: a fresh song's first render starts late (REQ-REN-03)
        {"file": str(work / f"level-{v.name}{take}.wav"), "solo": n}
        for n, v in enumerate(voices, start=1)
        for take in takes
    ]
    saved = str(work / save)
    return {
        "songs": [song_plan.song(solo, hits, tracks, rate=setup.rate, save=saved, renders=renders)]
    }, hits


def _rang_s(data: audio.Audio, rate: int, held_s: float) -> float:
    """How long a note rang after its note-off, until it was RING_DB under its peak."""
    loudness = np.abs(data).max(axis=1) if data.size else np.zeros(1)
    peak = float(loudness.max())
    if peak <= 0:
        return 0.0
    last = int(np.nonzero(loudness > peak * 10 ** (RING_DB / 20))[0][-1])
    return max(0.0, (last + 1) / rate - held_s)


def plugged_loudness(renders: Sequence[audio.Audio], by_chance: bool, rate: int) -> float:
    """A plug-in voice's loudness from its level renders (REQ-REN-15): its
    note as first rendered, or, for a voice that plays by chance, every
    render of it at their mean power, since each plays the note its own way."""
    first = levels.hit_loudness(_trim(renders[0], rate), rate)
    if not by_chance:
        return first
    more = (levels.hit_loudness(_trim(r, rate), rate) for r in renders[1:])
    return levels.mean_loudness([first, *more])


def _plugged_why(table: PluggedTable, apart: float) -> str:
    """Why a plug-in voice sounds as it does, for its kit entry (REQ-REN-15)."""
    why = "the score names this patch and the knobs it turns"
    if apart > RENOISE_NULL_DB:
        why += (
            f"; it plays by chance (its note rendered twice came out {apart:g} dBFS apart),"
            " so the checks that hold one render of it to another leave it out, and its"
            f" level is the mean of {CHANCE_LEVEL_RENDERS} renders of its note (REQ-REN-15)"
        )
    if table.transpose:
        why += f"; its notes are moved {table.transpose:+d} semitones, as the score says"
    if table.ducked:
        why += "; the kick ducks it in this take, as the score says (REQ-BEN-12)"
    return why


def _plug_in(
    cfg: Config,
    runner: Runner,
    home: Path,
    setup: Setup,
    *,
    clock: bridge.Clock | None,
    session: bridge.Session,
) -> Plugged:
    """The plug-in voices' instruments, and their levels and releases as their
    plug-in plays them, from two small jobs before the song's (REQ-REN-15),
    and which of them play by chance: those whose note came out different
    when it was rendered again."""
    score, work = setup.score, setup.folder / "work"
    voices = [v for v in score.voices if v.renoise is not None]
    if not voices:
        return Plugged(setup)
    name = f"{score.id}-{setup.folder.name}"

    def run(job: dict[str, Any], what: str) -> dict[str, Any]:
        timeout_s = renoise_timeout_s(job)
        return bridge.run_job(
            cfg,
            runner,
            home,
            f"{name}-{what}",
            job,
            timeout_s=timeout_s,
            clock=clock,
            session=session,
        )

    read = patches(voices)  # before Renoise starts: a missing patch stops the render first
    framed = framings(run(framing_job(setup, voices), "plug-ins"), voices)
    plugins = plugin_instruments(voices, read, framed)
    job, hits = level_job(setup, voices, plugins)
    run(job, "levels")
    heard = _level_renders(work, setup.rate, job, voices, LEVEL_TAKES)
    apart_of = {v.name: checks.null_db(*heard[v.name]) for v in voices}
    if chancy := [v for v in voices if apart_of[v.name] > RENOISE_NULL_DB]:
        # Each render plays such a voice's note its own way: two left the
        # Bells' level up to 9 dB adrift from take to take (2026-12-12).
        more = tuple(f"-{n}" for n in range(len(LEVEL_TAKES), CHANCE_LEVEL_RENDERS))
        job, _ = level_job(setup, chancy, plugins, more, save="levels-chance.xrns")
        run(job, "levels-chance")
        for name, renders in _level_renders(work, setup.rate, job, chancy, more).items():
            heard[name] += renders
    gains, rang, sounds, chance = {}, {}, {}, []
    for voice, hit in zip(voices, hits, strict=True):
        data, apart = heard[voice.name][0], apart_of[voice.name]
        by_chance = apart > RENOISE_NULL_DB
        trimmed = _trim(data, setup.rate)
        audio.write_float(setup.folder / "sounds" / f"{voice.name}.wav", trimmed, setup.rate)
        table = voice.renoise
        assert table is not None  # noqa: S101 - only plug-in voices
        loudness = plugged_loudness(heard[voice.name], by_chance, setup.rate)
        matched = levels.gain_db(voice, loudness)
        gains[voice.name] = round(matched + table.gain_db, 2)  # then its fader (REQ-REN-15)
        rang[voice.name] = _rang_s(data, setup.rate, hit.length_s or song_plan.hit_held_s(score))
        if by_chance:
            chance.append(voice.name)
        sounds[voice.name] = {
            "sound": f"{table.plugin}: {table.patch}",
            "turned": [[t.name, t.shows] for t in table.turn],
            "routed": [[r.source, r.target, r.depth, r.output] for r in table.route],
            "formulae": [name for name, _ in table.formula],
            "transpose": table.transpose,
            "ducked": table.ducked,
            "hash": hashlib.sha256(plugins[voice.name].chunk.encode()).hexdigest()[:16],
            "why": _plugged_why(table, apart),
            "gain_db": gains[voice.name],
            "chance": by_chance,
            **_too_quiet(voice, loudness),
        }
    gain_of = dict(zip((v.name for v in score.voices), setup.plan.gains, strict=True))
    gain_of |= {voice: levels.linear(db) for voice, db in gains.items()}
    plan = replace(setup.plan, gains=tuple(gain_of[v.name] for v in score.voices))
    return Plugged(replace(setup, plan=plan), plugins, rang, sounds, tuple(chance))


def _level_renders(
    work: Path, rate: int, job: Mapping[str, Any], voices: Sequence[Voice], takes: Sequence[str]
) -> dict[str, list[audio.Audio]]:
    """Each voice's renders of its level note, as long as its first, once the
    level job has run; the warm-up's render is thrown away."""
    (work / "level-warm-up.wav").unlink(missing_ok=True)
    leads = _lead_ins(job)
    heard: dict[str, list[audio.Audio]] = {}
    for voice in voices:
        renders = [_read_render(work / f"level-{voice.name}{t}.wav", rate, leads) for t in takes]
        heard[voice.name] = [renders[0], *(_fit(r, len(renders[0])) for r in renders[1:])]
    return heard


def renoise_build(
    cfg: Config,
    runner: Runner,
    home: Path,
    setup: Setup,
    tools: sc.Tools | None,
    *,
    clock: bridge.Clock | None,
    session: bridge.Session,
    stems: bool = True,
) -> tuple[Plugged, dict[str, Any], list[Event]]:
    """A Renoise take's job, its plug-in voices set up first (REQ-REN-15), and its
    templates' notes. The first of its songs is the take's own."""
    (setup.folder / "work").mkdir(parents=True, exist_ok=True)
    plugged = _plug_in(cfg, runner, home, setup, clock=clock, session=session)
    ready = plugged.setup
    job, templates = renoise_job(
        ready,
        cut_clips(ready),
        synth_samples(runner, tools, ready) if tools is not None else {},
        plugged.plugins,
        plugged.rang,
        chance=plugged.chance,
        stems=stems,
    )
    return plugged, job, templates


def _render_renoise(
    cfg: Config,
    runner: Runner,
    home: Path,
    setup: Setup,
    tools: sc.Tools | None,
    *,
    clock: bridge.Clock | None,
    session: bridge.Session | None,
    stems: bool = True,
) -> Rendered:
    score, work = setup.score, setup.folder / "work"
    session = bridge.Session() if session is None else session  # one Renoise for every job
    plugged, job, templates = renoise_build(
        cfg, runner, home, setup, tools, clock=clock, session=session, stems=stems
    )
    setup = plugged.setup
    name = f"{score.id}-{setup.folder.name}"
    try:
        outcome = bridge.run_job(
            cfg,
            runner,
            home,
            name,
            job,
            timeout_s=renoise_timeout_s(job),
            clock=clock,
            session=session,
        )
    except bridge.BridgeError as failed:
        _keep_devices(setup.folder, failed.outcome)
        raise
    _keep_devices(setup.folder, outcome)
    frames = round(score.length_s * setup.rate)
    leads = _lead_ins(job)

    def take(file: str, length: int) -> audio.Audio:
        return _fit(_read_render(work / file, setup.rate, leads), length)

    (work / "warm-up.wav").unlink(missing_ok=True)
    files = {"project": f"{score.id}.xrns"}
    if (setup.folder / RENOISE_DEVICES).is_file():
        files["renoise_devices"] = RENOISE_DEVICES
    trial = Rendered(
        master=take("render.wav", frames),
        tools={"renoise": str(outcome.get("renoise", "unknown"))},
        files=files,
        releases=plugged.rang,
        sounds=plugged.sounds,
        chance=plugged.chance,
    )
    if not stems:
        return trial
    long = round(template_score(score, templates).length_s * setup.rate)

    def parts(folder: Path, files: Mapping[str, str], length: int) -> audio.Parts:
        return audio.kept(((n, take(f, length)) for n, f in files.items()), folder, setup.rate)

    voices = {v.name: f"stem-{v.name}.wav" for v in score.voices}
    stem = parts(setup.folder / "stems", voices, frames)
    dry = parts(work / "dry", {name: f"dry-{name}.wav" for name in _ducked(score)}, frames)
    alone = {name: _template_file(name) for name in _template_voices(templates)}
    return replace(
        trial,
        again=take("again.wav", frames),
        stems=stem,
        reference=parts(work / "templates", alone, long),
        templates=templates,
        extra_checks=_ducking(setup, stem, dry, plugged.chance),
        dry=dry,
        steady=take("steady.wav", frames) if null_apart(score, plugged.chance) else None,
    )


# --- sounds and levels ----------------------------------------------------------------


def _trim(data: audio.Audio, rate: int) -> audio.Audio:
    loud = np.nonzero(np.abs(data).max(axis=1) > ONESHOT_FLOOR)[0]
    end = int(loud[-1]) + 1 if loud.size else 0
    return data[: max(end, round(0.01 * rate))]


def oneshot_hits(score: Score, names: Sequence[str]) -> list[Event]:
    """Each voice's first note alone, at full velocity (a drum's hit)."""
    melodic = {v.name: first_note(score, v) for v in score.voices if v.melodic}
    return [
        Event(
            name,
            0,
            0.0,
            1.0,
            pitch=melodic[name].pitch,
            # at least a step; a held pad note whole, so its level is measured settled
            length_s=max(score.step_s, melodic[name].length_s),
            syllable=melodic[name].syllable,  # sung as it is first sung (REQ-BEN-19)
        )
        if name in melodic
        else Event(name, 0, 0.0, 1.0)
        for name in names
    ]


def synth_oneshots(runner: Runner, tools: sc.Tools, plan: sc.Plan, folder: Path) -> dict[str, Path]:
    """Each synth voice rendered once, alone, at full velocity and unit gain. A
    voice that plays a plug-in in this take gets its level from the plug-in."""
    score = plan.score
    synths = [c.voice for c in plan.choices if not c.in_place and c.voice not in _plugged(score)]
    if not synths:
        return {}
    hits = oneshot_hits(score, synths)
    # a note longer than the room is rendered whole, since a horn swells for seconds, and
    # so is rain, which lasts as long as it says
    rains = [
        plan.settings(n)["length"] for n, c in enumerate(plan.choices) if c.synthdef == kit.WEATHER
    ]
    tail = max(ONESHOT_S, *(h.length_s for h in hits), *rains)
    solo = replace(plan, score=replace(template_score(score, hits), tail_s=tail), gains=())
    rendered, _ = audio.read(sc.render(runner, tools, solo, hits, folder / "work" / "sounds.wav"))
    stems = audio.split(rendered, [v.name for v in score.voices])
    out = {}
    for name in synths:
        path = folder / "sounds" / f"{name}.wav"
        audio.write_float(path, _trim(stems[name], plan.rate), plan.rate)
        out[name] = path
    return out


def _starts_at(choice: kit.Choice) -> int:
    """The frame of its recording that a sound starts from, which has to be one of
    its own (REQ-BEN-16)."""
    start = round(choice.params.get(START, 0.0)) if choice.is_sample else 0
    if start:
        rate, _ = audio.info(Path(choice.path))
        _inside(choice, start / rate)
    return start


def _inside(choice: kit.Choice, start_s: float) -> int:
    """The rate of a recording that a sound starts so many seconds into, if it is that
    long."""
    rate, frames = audio.info(Path(choice.path))
    if round(start_s * rate) >= frames:
        raise sc.RenderError(
            f"{choice.voice} starts {start_s:.2f} s into its recording, which is only "
            f"{frames / rate:.2f} s long"
        )
    return rate


def _sound_file(choice: kit.Choice, folder: Path) -> Path:
    """A sample where it lies, or, when it starts partway into its recording,
    what plays of it: its level is measured on that, and Renoise loads it
    (REQ-BEN-16)."""
    path, start = Path(choice.path), _starts_at(choice)
    if not start:
        return path
    data, rate = audio.read(path)
    fade = np.linspace(0.0, 1.0, min(round(kit.START_FADE_S * rate), len(data) - start))
    cut = data[start:].copy()
    cut[: len(fade)] *= fade[:, None].astype(cut.dtype)
    out = folder / "sounds" / f"{choice.voice}.wav"
    audio.write_float(out, cut, rate)
    return out


def level_gains(score: Score, sounds: dict[str, Path]) -> dict[str, float]:
    """Each voice's gain to its role's level (REQ-BEN-09). A clip voice keeps its
    recording's level, plus its own gain (REQ-TRK-02); a plug-in voice's comes
    later, from the plug-in (REQ-REN-15)."""
    gains = {}
    for voice in score.voices:
        if voice.clips:
            gains[voice.name] = voice.gain_db
            continue
        if voice.renoise is not None:  # set by the plug-in's own sound (REQ-REN-15)
            continue
        data, rate = audio.read(sounds[voice.name])
        gains[voice.name] = levels.gain_db(voice, levels.hit_loudness(data, rate))
    return gains


def _too_quiet(voice: Voice, loudness_db: float) -> dict[str, object]:
    """What its kit entry says of a voice that stays under its level (REQ-BEN-09)."""
    under = levels.under_db(levels.target_for(voice), loudness_db)
    return {"under_db": under} if under else {}


def _kit_of(
    score: Score, setup: Setup, gains: Mapping[str, float], rendered: Rendered
) -> list[dict[str, object]]:
    """The sound that plays each voice, as the report lists it."""
    found = []
    most = levels.GAIN_RANGE_DB[1]
    for c in setup.choices:
        voice = setup.score.voice(c.voice)
        entry: dict[str, object] = {
            "voice": c.voice,
            "sound": c.label,
            "hash": c.digest,
            "licence": c.licence,
            "why": c.reason,
            "request": kit.request_of(score.voice(c.voice)),
            "gain_db": gains.get(c.voice, 0.0),
            **({"stands_in": True} if c.stands_in else {}),
            **({"file": scd.sample_file(c.voice, c.path)} if c.is_sample else {}),
        }
        if not voice.clips and gains.get(c.voice, 0.0) >= most:
            entry |= _too_quiet(voice, levels.hit_loudness(*audio.read(setup.sounds[c.voice])))
        entry |= rendered.sounds.get(c.voice, {})  # a plug-in's patch (REQ-REN-15)
        if under := entry.get("under_db"):
            entry["why"] = (
                f"{entry['why']}; it is so quiet that it stays {under:g} dB under its level, "
                f"since mph turns a sound up by {most:g} dB at most"
            )
        found.append(entry)
    return found


def clip_rates(score: Score, choices: Sequence[kit.Choice]) -> dict[str, int]:
    """Each clip voice's recording rate, once its tempo is the score's and every
    clip is inside it (REQ-TRK-02)."""
    found = {}
    for voice, choice in zip(score.voices, choices, strict=True):
        if not voice.clips:
            continue
        if abs(choice.bpm - score.bpm) > CLIP_TEMPO_SLACK_BPM:
            raise sc.RenderError(
                f"{voice.name}'s recording is {choice.bpm:g} BPM, and clips are never "
                f"stretched, so the score must be {choice.bpm:g} BPM, not {score.bpm:g}"
            )
        rate, frames = audio.info(Path(choice.path))
        for clip in voice.clips:
            end_s = clip_start_s(score, voice, clip) + clip.bars * score.bar_s
            if round(end_s * rate) > frames:
                raise sc.RenderError(
                    f"{voice.name}'s clip {clip.name} runs to {end_s:.2f} s, past the end "
                    f"of its recording ({frames / rate:.2f} s)"
                )
        found[voice.name] = rate
    return found


def start_rates(score: Score, choices: Sequence[kit.Choice]) -> dict[str, int]:
    """The rate of each recording that hits start in different places of (REQ-BEN-24),
    all of them inside it."""
    return {
        voice.name: _inside(choice, furthest(voice)[START])
        for voice, choice in zip(score.voices, choices, strict=True)
        if START in furthest(voice) and choice.is_sample
    }


def clip_checks(setup: Setup, stems: Mapping[str, audio.Audio]) -> list[checks.Check]:
    """Each cue against the recording itself, near its start and its end: where
    it lines up, and how far the stem cancels against it (REQ-TRK-02)."""
    found: list[checks.Check] = []
    for voice in (v for v in setup.score.voices if v.clips):
        native, stem = setup.plan.rates[voice.name], stems[voice.name]
        heard = []
        for play in (p for p in plays(setup.score) if p.voice == voice.name):
            heard += _cue_heard(setup, voice, play, stem, native)
        found += checks.clips(voice.name, heard)
    return found


def _loudest(
    path: Path, native: int, first: int, *, span: tuple[float, float], window: float, step: float
) -> float:
    """Where in ``span`` (seconds into a cue) the recording's loudest ``window``
    starts, on the grid of ``step`` seconds, so a line that starts on beat 2
    is checked where it sings (REQ-TRK-02)."""
    low, high = span
    data = audio.mono(
        audio.read_frames(path, first + round(low * native), round((high - low) * native))
    )
    power = np.concatenate(([0.0], np.cumsum(data.astype(np.float64) ** 2)))
    hop = max(round(step * native), 1)
    width = round(window * native)
    starts = np.arange(0, max(len(data) - width, 0) + 1, hop)
    loudest = int(starts[np.argmax(power[starts + width] - power[starts])]) if len(starts) else 0
    return low + loudest / native


def _cue_heard(
    setup: Setup, voice: Voice, play: Play, stem: audio.Audio, native: int
) -> list[tuple[int, float, float, float]]:
    """One cue, at its loudest near its start and near its end: (bar, offset in
    ms, dB left, level). What's left is measured against the cue's loudest
    stretch, so faint leftovers between a stem's lines, which an engine's
    resampling follows less closely than the singing, are judged against the
    line they belong to. The windows start a whole number of samples into the
    cue at both rates, so the recording's samples, resampled, fall exactly
    where the render's do."""
    score, rate = setup.score, setup.rate
    step = audio.common_step_s(native, rate)

    def on_grid(seconds: float) -> float:
        return math.floor(round(seconds / step, 6)) * step

    first = round(clip_start_s(score, voice, voice.clips[play.clip]) * native)
    cue = round((play.bar - 1) * score.bar_s * rate)
    length_s = play.bars * score.bar_s
    window = on_grid(min(CLIP_WINDOW_S, length_s / 2 - CLIP_EDGE_S))
    part = max(length_s * CLIP_PART, window + CLIP_EDGE_S)
    path = setup.sounds[voice.name]
    gain = levels.linear(voice.gain_db)

    def recorded(span: tuple[float, float]) -> tuple[float, audio.Audio]:
        into = on_grid(_loudest(path, native, first, span=span, window=window, step=step))
        start, frames = first + round(into * native), round(window * native)
        return into, audio.excerpt_at(path, native, start, frames, rate) * gain

    loudest = recorded((CLIP_EDGE_S, length_s - CLIP_EDGE_S))[1]
    found = []
    for span in ((CLIP_EDGE_S, part), (length_s - part, length_s - CLIP_EDGE_S)):
        into, wanted = recorded(span)
        at, reach = cue + round(into * rate), round(CLIP_SEARCH_S * rate)
        lag, left, level = audio.aligned(stem, wanted, at, reach, against=loudest)
        found.append((play.bar, 1000 * lag / rate, left, level))
    return found


# --- the whole render -----------------------------------------------------------------


def _arrangement(score: Score) -> dict[str, object]:
    """A track's sections and an excerpt's place in its track, for the report
    (REQ-TRK-01, REQ-TRK-03); nothing for a benchmark."""
    found: dict[str, object] = {}
    if score.sections:
        found["sections"] = [{"name": s.name, "bars": [s.first, s.last]} for s in score.sections]
    if score.excerpt is not None:
        found["excerpt"] = {
            "of": score.excerpt.of,
            "bars": [score.excerpt.first, score.excerpt.last],
        }
    return found


@dataclass(frozen=True, slots=True)
class Worked:
    """What mph's own mastering did to a take's master: nothing, unless it says so."""

    limited: limiter.Mastered | None = None
    glued: mastering.Glue | None = None
    held_db: float | None = None  # what the limiter and its clipper, or the Maximizer, took off
    # the loudest 3 seconds, where that is known


def out_of_renoise(master: audio.Audio, own: Mastering, rate: int) -> audio.Audio:
    """What mph does to a master once Renoise has finished it: its low end is summed to
    mono (REQ-MST-09), and the middle of its wave is put back on zero, which the
    Maximizer moves as mph's own limiter does when it holds a kick (REQ-MST-01)."""
    if own.mono_below:
        master = mastering.mono_below(master, rate, own.mono_below)
    return limiter.centred(master, rate)


def _mastered(
    rendered: Rendered, own: Mastering, engine: str, rate: int, settings: AudioPolicy
) -> tuple[Rendered, Worked]:
    """The take's master through mph's own mastering. In either engine its low end
    is summed to mono (REQ-MST-09). A SuperCollider take of a whole track then goes
    through the score's other stages (REQ-MST-10) and mph's limiter, at the boost
    that brings it to the score's loudness as delivered, or where the limiter
    saturates if the score lets it settle there (REQ-MST-08); a Renoise take has
    its Maximizer. The null test keeps the master from before all of it, as a
    Renoise take's keeps the master from before the Maximizer (REQ-AUD-05)."""
    steady = rendered.master if rendered.steady is None else rendered.steady
    if engine == "renoise":
        worked = Worked(held_db=_held_in_renoise(rendered, own, rate))
        done = out_of_renoise(rendered.master, own, rate)
        return replace(rendered, master=done, steady=steady), worked
    if own.loudness is None:  # an excerpt, whose boost its whole track would have to find
        if own.mono_below:
            summed = mastering.mono_below(rendered.master, rate, own.mono_below)
            rendered = replace(rendered, master=summed, steady=steady)
        return rendered, Worked()
    asked = mastering.Asked(own.mono_below, own.warmth, own.glue)
    ready, glued = mastering.master(rendered.master, rate, asked)
    chain = limiter.Chain.of(
        ready,
        rate,
        to_rate=settings.delivery_sample_rate,
        true_peak=DELIVERY_CEILING_DBTP if own.true_peak is None else own.true_peak,
        clip_db=own.clipper,
    )
    made = limiter.to_loudness(chain, own.loudness, settle=own.settle)
    held = made.boost_db - audio.louder_by(ready, made.audio, rate)
    return replace(rendered, master=made.audio, steady=steady), Worked(made, glued, held)


def maximizer_held(own: Mastering, before: audio.Audio, after: audio.Audio, rate: int) -> float:
    """What Renoise's Maximizer took off the three seconds that were loudest going in
    (REQ-MST-01): its boost and its ceiling, which turns the whole master down once the
    limiting is done, less how much louder they came out."""
    return own.boost + own.ceiling - audio.louder_by(before, after, rate)


def _held_in_renoise(rendered: Rendered, own: Mastering, rate: int) -> float | None:
    """What a take's Maximizer took off, where that is known. What went into it is the
    null test's render, which only a render in full has, and which leaves out a voice
    that plays by chance: then there is nothing to hold the master against."""
    if rendered.steady is None or rendered.chance:
        return None
    return maximizer_held(own, rendered.steady, rendered.master, rate)


def _mastering_report(score: Score, engine: str, worked: Worked) -> dict[str, object]:
    """What each stage of a take's mastering did, for the report (REQ-MST-01, REQ-MST-10)."""
    own = score.mastering
    if own is None:
        return {}
    summed = {"mono_below_hz": own.mono_below} if own.mono_below else {}
    did = _by_renoise(own, worked) if engine == "renoise" else _by_mph(own, worked)
    return {"mastering": {**summed, **did}} if summed or did else {}


def _by_renoise(own: Mastering, worked: Worked) -> dict[str, object]:
    found: dict[str, object] = {}
    if own.compressor is not None:
        found["compressor"] = asdict(own.compressor)
    found["maximizer_db"] = own.boost
    if worked.held_db is not None:
        found["held_db"] = round(worked.held_db, 2)
    return found


def _by_mph(own: Mastering, worked: Worked) -> dict[str, object]:
    found: dict[str, object] = {}
    if worked.limited is None:
        return found
    if own.warmth:
        found["warmth_db"] = own.warmth
    if worked.glued is not None:
        found["glue_db"] = round(worked.glued.loudest_db, 2)
        found["glue_threshold_db"] = round(worked.glued.threshold_db, 2)
    if own.clipper:
        found["clipper_db"] = own.clipper
    found["boost_db"] = round(worked.limited.boost_db, 2)
    found["held_db"] = round(worked.held_db or 0.0, 2)
    return found


def _limiter_of(score: Score, engine: str, limited: limiter.Mastered | None) -> str:
    """What the null test's renders came before, if anything (REQ-AUD-05)."""
    if engine == "renoise" and score.mastering is not None:
        return "the Maximizer"
    return "mph's limiter" if limited is not None else ""


def _ceiling_gain(master: audio.Audio, rate: int, to_rate: int, ceiling: float) -> float:
    """The trim that keeps the delivered file's true peaks at or under
    ``ceiling``, measured at the rate it is delivered at, since changing the
    rate can move them (REQ-MST-05)."""
    delivered = audio.resample(master, rate, to_rate)
    return min(0.0, ceiling - audio.true_peak_dbtp(delivered, to_rate))


def production_rate(cfg: Config, score: Score) -> int:
    """The rate a take renders at: the track's own, if it sets one, else the
    production rate (REQ-AUD-02, REQ-TRK-06)."""
    if not score.rate:
        return cfg.audio.production_sample_rate
    if score.rate < cfg.audio.delivery_sample_rate:
        raise sc.RenderError(
            f"{score.id} renders at {score.rate} Hz, below the delivery rate "
            f"({cfg.audio.delivery_sample_rate} Hz), which would need converting up"
        )
    return score.rate


def prepare(
    cfg: Config, runner: Runner, score: Score, choices: list[kit.Choice], engine: str
) -> tuple[Setup, sc.Tools | None, dict[str, float]]:
    """What a take renders from: its sounds, their levels and its render folder,
    with SuperCollider's tools where it is here, and each voice's gain in dB."""
    score = kit.voiced(score, choices)
    tools = sc.find_tools(runner)
    plugged = _plugged(score)  # played on a plug-in, in a Renoise take (REQ-REN-15)
    needs_sc = engine == "supercollider" or any(
        not c.in_place and c.voice not in plugged for c in choices
    )
    if needs_sc and tools is None:
        raise sc.RenderError("SuperCollider isn't installed: run `mph install supercollider`")
    sc.check_knobs(score, choices)
    for choice in choices:
        _starts_at(choice)  # or say that it is past the end, before anything renders
    if engine == "renoise" and any(
        v.chopped and not c.is_sample for v, c in zip(score.voices, choices, strict=True)
    ):
        raise kit.KitError(
            f"{score.id} needs a break loop in the catalogue, with a known tempo, for Renoise "
            "to chop: scan and analyse a folder of breaks first, or render it in SuperCollider, "
            "where mph's own drums stand in"
        )
    rate = production_rate(cfg, score)
    slices, slice_rate, break_rate = _slicing(score, choices)
    synthdefs = sc.compile_synthdefs(runner, tools, cfg.data_dir) if tools else Path()
    plan = sc.Plan(
        score,
        choices,
        rate,
        synthdefs,
        slices,
        slice_rate,
        break_rate,
        rates={**clip_rates(score, choices), **start_rates(score, choices)},
    )
    staging = renders_dir(cfg) / score.id / "staging"
    oneshots = synth_oneshots(runner, tools, plan, staging) if tools else {}
    sounds = {
        c.voice: _sound_file(c, staging) if c.in_place else oneshots[c.voice]
        for c in choices
        if c.voice not in plugged
    }
    gains = level_gains(score, sounds)
    digest = score.digest(
        {
            "kit": [c.fingerprint() for c in choices],
            "rate": rate,
            "synthdefs": synthdefs.name if needs_sc else "",
            "slices": [(s.start, s.frames) for s in slices],
            "levels": gains,
            "engine": engine,
        }
    )
    folder = renders_dir(cfg) / score.id / digest
    for name, path in list(sounds.items()):
        if path.is_relative_to(staging):
            target = folder / path.relative_to(staging)
            target.parent.mkdir(parents=True, exist_ok=True)
            path.replace(target)
            sounds[name] = target
    shutil.rmtree(staging, ignore_errors=True)
    plan = replace(plan, gains=tuple(levels.linear(gains.get(v.name, 0.0)) for v in score.voices))
    return Setup(score, choices, rate, folder, events(score), plan, sounds), tools, gains


def _part_checks(setup: Setup, rendered: Rendered, variant: Variant) -> list[checks.Check]:
    """What only a render in full can answer (REQ-BEN-26): whether each voice plays
    its notes on time, dips and loops as it should, from its own stem."""
    score = setup.score
    found = measure(
        score,
        setup.found,
        stems=rendered.dry.over(rendered.stems),  # note timing, before any ducking
        reference=rendered.reference,
        templates=rendered.templates,
        rate=setup.rate,
        as_scored=variant.as_scored,
        releases={**releases(score, setup.plan), **rendered.releases},
        fresh=fresh(setup.plan),
        by_chance=rendered.chance,
        plugged=tuple(rendered.sounds),
    )
    chopped = chop_checks(setup, rendered.reference, rendered.templates)
    return found + rendered.extra_checks + clip_checks(setup, rendered.stems) + chopped


def chop_checks(
    setup: Setup, reference: Mapping[str, audio.Audio], templates: Sequence[Event]
) -> list[checks.Check]:
    """Each chopped break's pitched and reversed slices, alone, against the
    recording's own slice, pitched and turned round by mph, and against that
    slice played plain or the other way (REQ-BEN-27). A stand-in plays no
    recording, so it has nothing to compare."""
    found: list[checks.Check] = []
    for voice, choice in zip(setup.score.voices, setup.choices, strict=True):
        own = [t for t in templates if t.voice == voice.name and (t.shift or t.backwards)]
        if voice.chop and choice.is_sample and own:
            alone = reference[voice.name]
            heard = _chops_heard(setup, Path(choice.path), alone, templates, own)
            found.append(checks.chops(voice.name, heard))
    return found


def _chops_heard(
    setup: Setup,
    sample: Path,
    alone: audio.Audio,
    templates: Sequence[Event],
    own: Sequence[Event],
) -> list[checks.Chopped]:
    """A voice's pitched and reversed templates, each against the recording's
    slice made the same way and the two likeliest mistakes, below CHOP_BAND_HZ."""
    plan, rate = setup.plan, setup.rate
    signal, native = audio.read(sample)

    def low(sound: audio.Audio) -> audio.Audio:
        return audio.lowpassed(sound, rate, checks.CHOP_BAND_HZ)

    def made(piece: sc.Slice, shift: int, backwards: bool) -> audio.Audio:
        speed = plan.slice_rate * 2 ** (shift / 12)
        return low(audio.played_slice(
            signal, native, piece.start, piece.frames, speed=speed, backwards=backwards,
            to_rate=rate,
        ))  # fmt: skip

    heard = []
    for template in own:
        piece = plan.slices[template.slice - 1]
        sound = low(_template(alone, templates, template.voice, template.kind, rate))
        likeness = audio.likeness(sound, made(piece, template.shift, template.backwards), rate)
        rivals = [(template.shift, not template.backwards)]
        rivals += [(0, template.backwards)] if template.shift else []
        rival = max(audio.likeness(sound, made(piece, *r), rate) for r in rivals)
        heard.append(
            checks.Chopped(template.slice, template.shift, template.backwards, likeness, rival)
        )
    return heard


def _null_test(rendered: Rendered, engine: str, before: str) -> checks.Check:
    """Whether the take rendered twice comes out the same (REQ-AUD-05)."""
    assert rendered.again is not None  # noqa: S101 - a render in full has one
    return checks.determinism(
        rendered.master if rendered.steady is None else rendered.steady,
        rendered.again,
        null_limit_db=RENOISE_NULL_DB if engine == "renoise" else None,
        left_out=rendered.chance,
        before=before,
    )


def run(
    benchmark_id: str,
    cfg: Config,
    runner: Runner,
    conn: sqlite3.Connection | None,
    *,
    engine: str = "auto",
    home: Path | None = None,
    clock: bridge.Clock | None = None,
    variant: str = "",
    session: bridge.Session | None = None,
    stems: bool = True,
) -> Outcome:
    """Render one take; with no variant named, the benchmark's first (REQ-BEN-07).
    A take that passed keeps its sounds (REQ-BEN-15). Without ``stems`` it is a
    trial: its master alone, and the checks a master can answer (REQ-BEN-26)."""
    home = Path.home() if home is None else home
    score, chosen_variant, chosen = take(benchmark_id, variant, engine, home)
    made, rating = feedback.standing(renders_dir(cfg), conn, score.id, chosen_variant.name)
    choices = kit.choose(score, conn, cfg.data_dir, keep=rerender.kept_sounds(made, rating))
    setup, tools, gains = prepare(cfg, runner, score, choices, chosen)
    folder, rate = setup.folder, setup.rate
    if chosen == "renoise":
        rendered = _render_renoise(
            cfg, runner, home, setup, tools, clock=clock, session=session, stems=stems
        )
    else:
        assert tools is not None  # noqa: S101 - prepare refuses otherwise
        rendered = _render_supercollider(runner, tools, setup, stems=stems)
    worked = Worked()
    if score.mastering is not None:
        rendered, worked = _mastered(rendered, score.mastering, chosen, rate, cfg.audio)
    limited = worked.limited
    if not stems:  # a render in full may have been here
        shutil.rmtree(folder / "stems", ignore_errors=True)
    audio.write_float(folder / "master.wav", rendered.master, rate)
    found_checks = []
    if stems:
        found_checks = _part_checks(setup, rendered, chosen_variant)
        found_checks.append(_null_test(rendered, chosen, _limiter_of(score, chosen, limited)))
    a = cfg.audio
    # The levels are the delivered file's, but for its trim: changing the rate takes
    # out what only the production rate holds, like a hat's noise over 24 kHz.
    at_delivery = audio.resample(rendered.master, rate, a.delivery_sample_rate)
    measured = audio.levels(at_delivery, a.delivery_sample_rate)
    found_checks.append(checks.lead_in(measured))
    mastered = chosen == "renoise" or limited is not None  # REQ-MST-01, REQ-MST-08
    own = score.mastering if mastered else None
    ceiling = DELIVERY_CEILING_DBTP
    if own is not None and own.true_peak is not None:
        ceiling = own.true_peak  # a club master's, say (REQ-MST-06)
    gain_db = _ceiling_gain(at_delivery, a.delivery_sample_rate, a.delivery_sample_rate, ceiling)
    if own is not None and own.loudness is not None:
        found_checks.append(
            checks.loudness(
                measured,
                gain_db,
                own.loudness,
                ceiling,
                boost_db=None if limited is None else limited.boost_db,
                settled=limited is not None and limited.settled,
            )
        )
    delivered = deliver(
        rendered.master * (10 ** (gain_db / 20)),
        rate,
        folder / f"{score.id}.{a.delivery_format}",
        to_rate=a.delivery_sample_rate,
        bits=a.delivery_bit_depth,
        fmt=a.delivery_format,
    )
    shaped: dict[str, object] = {}
    if own is not None and own.loudness is not None:  # the file itself, as it goes out
        final, final_rate = audio.read(delivered)
        found_checks += checks.delivered(final, final_rate, a.delivery_bit_depth, ceiling)
        shaped["shape"] = shape.of(final, final_rate).to_dict()  # REQ-MST-11
    report: dict[str, object] = {
        "id": score.id,
        "title": score.title,
        "variant": score.variant,
        "variant_title": chosen_variant.title,
        **({} if stems else {"trial": True}),  # its master alone (REQ-BEN-26)
        "score_hash": folder.name,
        "inputs": take_inputs(cfg, score, chosen),
        "rendered_at": utc_now(),
        "engine": chosen,
        "tools": {"mph": __version__, **rendered.tools},
        "checkout": checkout.state(runner),  # the code it was rendered from (REQ-BEN-03)
        "production_rate": rate,
        "bpm": score.bpm,
        "bars": score.bars,
        **_arrangement(score),
        "swing": score.swing,
        "rolled": rolled(score, setup.found),  # what chance did (REQ-BEN-20)
        "syncopation": syncopation.of(score, setup.found),  # REQ-BEN-21
        "variety": variety.of(score, setup.found),  # REQ-BEN-29
        "kit": _kit_of(score, setup, gains, rendered),
        "measurements": [c.to_dict() for c in found_checks],
        "passed": all(c.passed for c in found_checks),
        "levels": measured,
        **_mastering_report(score, chosen, worked),
        **shaped,
        "delivery_gain_db": round(gain_db, 2),
        "licence_marker": kit.licence_marker(choices),
        "files": {
            "master": "master.wav",
            "stems": [f"stems/{name}.wav" for name in rendered.stems],
            "delivery": delivered.name,
            **rendered.files,
        },
    }
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    retention.after_render(cfg.data_dir, folder, cfg.retention)  # REQ-RET-01, REQ-RET-03
    return Outcome(folder, report)
