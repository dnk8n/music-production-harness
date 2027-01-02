"""The automated half of a benchmark verdict (REQ-BEN-01, REQ-BEN-03).

Each check is a named number with a limit and a pass flag, written to
``report.json`` so the feedback page and reviewers read results, not code.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, replace

from mph.bench import audio, shape
from mph.bench.audio import Audio, Match
from mph.bench.score import Event, Score, Sidechain, events, feel_shares

TIMING_LIMIT_MS = 1.0  # REQ-BEN-01
VELOCITY_LIMIT = 0.1
SWING_LIMIT = 0.005
FEEL_LIMIT = 0.005  # of a beat (REQ-BEN-13)
CHOKE_LIMIT_DB = -60.0
CHOKE_SETTLE_S = 0.011  # a choke fades: 5 ms in SuperCollider, 6 dB a millisecond in Renoise
CHOKE_LIFT_BEATS = 1 / 64  # Renoise lifts a Choke a tick early: 16 ticks a line, 4+ lines a beat
EDGE_LIMIT = 3.0  # a hard cut is many times bigger than the jumps around it
CHOP_LIKENESS = 0.9  # a pitched or reversed slice's shape against mph's own (REQ-BEN-27)
CHOP_BAND_HZ = 4000.0  # compared below this, where a sampler's tuning steps don't show
LEAD_IN_LIMIT_MS = 10.0  # REQ-AUD-06
HUMANISE_SLACK = 0.02
ACCENT_LOUDER_DB = 2.0
SLIDE_DIP_DB = -3.0
SLIDE_CENTS = 10.0
ALIASING_LIMIT_DB = -60.0
DUCK_WINDOW_S = 0.0005  # REQ-BEN-12: the gain is measured in windows this long
DUCK_DEPTH_SLACK_DB = 1.0
DUCK_REACH_MS = 5.0
DUCK_RECOVERED_DB = -0.5
DUCK_RECOVER_AFTER_S = 0.01  # back to full level this long after the release ends
DUCK_STEP_DB = 0.5
DUCK_DIP_SEARCH_S = 0.02  # after the attack, where the deepest point can be
MIX_UNDER_KICK_S = (0.005, 0.035)  # REQ-BEN-12: the whole mix, under the kick
MIX_AFTER_KICK_S = (0.1, 0.2)  # and after it, where the pump is heard
MIX_AUDIBLE_DB = 2.0  # quieter than bypass after the kick: twice a just-noticeable change
CLIP_OFFSET_LIMIT_MS = 1.0  # REQ-TRK-02
CLIP_LEFT_LIMIT_DB = -20.0  # what may be left of a clip after cancelling the recording from it
LOUDNESS_TOLERANCE_LU = 0.5  # how far a mastered take may land from its loudness (REQ-MST-05)
PEAK_SLACK_DB = 0.05  # what the dither may move a true peak by (REQ-MST-03)
DC_LIMIT_DBFS = -60.0
LOW_END_HZ = 120.0
LOW_END_AGREES = 0.9  # a correlation


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    value: float
    limit: str
    passed: bool
    note: str = ""

    def to_dict(self) -> dict[str, object]:
        plain = asdict(self)  # numpy scalars become plain JSON types
        return {**plain, "value": float(self.value), "passed": bool(self.passed)}


def timing(matches: Mapping[str, Sequence[Match]]) -> Check:
    found = [m for hits in matches.values() for m in hits]
    furthest = max(found, key=lambda m: abs(m.error_ms), default=None)
    worst = abs(furthest.error_ms) if furthest else 0.0
    note = f"{len(found)} hits checked"
    if furthest and worst:
        note += f"; furthest off: {furthest.event.voice} step {furthest.event.step}"
    return Check(
        "timing: worst hit error (ms)",
        round(worst, 3),
        f"<= {TIMING_LIMIT_MS}",
        worst <= TIMING_LIMIT_MS,
        note,
    )


def levelled(found: Sequence[Match]) -> list[Match]:
    """The hits whose level can be measured: all but a double tap's second
    strike (REQ-BEN-20), which starts while the first still rings. The measure
    can't take the two apart, so a second strike is timed but not levelled."""
    return [m for m in found if not m.event.strike]


def velocity(matches: Mapping[str, Sequence[Match]], plugged: Collection[str] = ()) -> Check:
    """Each hit's level against its velocity, but for a second strike
    (``levelled``). A ``plugged`` voice plays a plug-in, whose patch decides how
    loud each velocity plays (REQ-REN-13): its hit is held to the level its
    other hits at the same velocity, plain or accented, come out at."""
    errors = []
    for name, found in matches.items():
        hits = levelled(found)
        expected = _own_levels(hits) if name in plugged else {}
        for m in hits:
            wanted = expected.get(_heard_as(m.event), m.event.velocity)
            errors.append((abs(m.level - wanted), m))
    worst, where = max(errors, key=lambda pair: pair[0], default=(0.0, None))
    notes = [f"{where.event.voice} step {where.event.step}" if where else ""]
    own = sorted(name for name in matches if name in plugged and matches[name])
    if own:
        notes.append(f"{', '.join(own)} against {'its' if len(own) == 1 else 'their'} own hits")
    return Check(
        "velocity: worst level error",
        round(worst, 3),
        f"<= {VELOCITY_LIMIT}",
        worst <= VELOCITY_LIMIT,
        "; ".join(filter(None, notes)),
    )


def _heard_as(event: Event) -> tuple[float, bool]:
    """The velocity a plug-in hears a hit at: its own, plain or accented."""
    return round(event.velocity, 3), event.accent


def _own_levels(found: Sequence[Match]) -> dict[tuple[float, bool], float]:
    """A voice's level at each velocity it plays: the median of its hits there."""
    by: dict[tuple[float, bool], list[float]] = {}
    for m in found:
        by.setdefault(_heard_as(m.event), []).append(m.level)
    return {key: statistics.median(levels) for key, levels in by.items()}


def swing(score: Score, matches: Mapping[str, Sequence[Match]]) -> list[Check]:
    found = []
    triplets = {v.name for v in score.voices if v.triplets}  # they get a feel check instead
    for name, voice_matches in matches.items():
        if name in triplets:
            continue
        measured = audio.swing_of(voice_matches, score.step_s)
        if measured is None:
            continue
        error = abs(measured - score.swing)
        found.append(
            Check(
                f"swing: {name}",
                round(measured, 4),
                f"{score.swing} +/- {SWING_LIMIT}",
                error <= SWING_LIMIT,
            )
        )
    return found


def feel(score: Score, matches: Mapping[str, Sequence[Match]]) -> list[Check]:
    """REQ-BEN-13: each triplet voice's later pulses start where the feel puts them.
    A voice with no hits found has nothing to measure, as with swing: one whose
    plug-in plays by chance isn't timed (REQ-REN-15)."""
    scored = feel_shares(score.feel)
    found = []
    for voice in (v for v in score.voices if v.triplets and v.name in matches):
        measured = audio.feel_of(matches[voice.name], score.beat_s)
        if not measured:
            continue  # it only plays on the beat
        errors = {pulse: abs(at - scored[pulse]) for pulse, at in measured.items()}
        worst = max(errors.values())
        note = "; ".join(
            f"pulse {pulse + 1} at {at:.3f} of the beat, scored {scored[pulse]:.3f}"
            for pulse, at in measured.items()
        )
        found.append(
            Check(
                f"feel: {voice.name} worst pulse error (share of a beat)",
                round(worst, 4),
                f"<= {FEEL_LIMIT}",
                worst <= FEEL_LIMIT,
                note,
            )
        )
    return found


def chokes(
    score: Score,
    events: Sequence[Event],
    stems: Mapping[str, Audio],
    peaks: Mapping[str, float],
    rate: int,
) -> list[Check]:
    """After a choke, the choked voice must be silent until just before it
    plays again: Renoise lifts the Choke a tick before the voice's next note
    (REQ-REN-13), and a tick is at most a 64th of a beat. A pair with no
    choke to hear, as in an excerpt where they rest (REQ-TRK-03), has nothing
    to check."""
    found = []
    lift_s = score.beat_s * CHOKE_LIFT_BEATS
    for voice in score.voices:
        for target in voice.chokes:
            worst = _choke_residue(events, voice.name, target, stems[target], rate, lift_s=lift_s)
            if worst is None:
                continue
            level = audio.db(worst / peaks[target]) if peaks.get(target) else float("-inf")
            found.append(
                Check(
                    f"choke: {voice.name} cuts {target} (dB left)",
                    max(round(level, 1), -200.0),
                    f"<= {CHOKE_LIMIT_DB}",
                    level <= CHOKE_LIMIT_DB,
                )
            )
    return found


def _choke_residue(
    events: Sequence[Event], voice: str, target: str, stem: Audio, rate: int, *, lift_s: float
) -> float | None:
    """The loudest the target is just after the voice cuts it, until ``lift_s``
    before it plays again; None if it never does."""
    worst: float | None = None
    target_times = [e.time_s for e in events if e.voice == target]
    for event in (e for e in events if e.voice == voice):
        if not any(t < event.time_s for t in target_times):
            continue
        later = [t - lift_s for t in target_times if t >= event.time_s]
        end = min([*later, event.time_s + 0.05])
        residue = audio.residue_after(stem, event.time_s + CHOKE_SETTLE_S, end, rate)
        worst = max(worst or 0.0, residue)
    return worst


def humanise(score: Score, matches: Mapping[str, Sequence[Match]]) -> list[Check]:
    """Humanised velocities vary, by no more than the score allows, and render as
    scored. Each hit is compared with its velocity before humanising, so a part
    with accents (BM-AFRO-02's shaker) is judged on the humanising alone."""
    plain_score = replace(score, voices=tuple(replace(v, humanise=0.0) for v in score.voices))
    plain = {(e.voice, e.step, e.strike): e.velocity for e in events(plain_score)}
    found = []
    for voice in score.voices:
        own = levelled(matches.get(voice.name, []))
        if not voice.humanise or not own:  # an excerpt may rest a voice (REQ-TRK-03)
            continue
        ratios = [m.level / m.event.velocity for m in own if m.event.velocity]
        factors = [
            m.event.velocity / plain[voice.name, m.event.step, m.event.strike]
            for m in own
            if plain.get((voice.name, m.event.step, m.event.strike))
        ]
        spread = (max(factors) - min(factors)) / max(factors) if factors else 0.0
        measured = (max(ratios) - min(ratios)) if ratios else 0.0
        found.append(
            Check(
                f"humanise: {voice.name} velocity spread",
                round(spread, 3),
                f"0 < spread <= {2 * voice.humanise}, rendered as scored",
                0 < spread <= 2 * voice.humanise + HUMANISE_SLACK and measured <= VELOCITY_LIMIT,
            )
        )
    return found


def edges(name: str, stem: Audio, edges_s: Sequence[float], rate: int) -> Check:
    jump = audio.edge_jumps(stem, edges_s, rate)
    return Check(
        f"clicks: {name} worst slice-edge jump against its surroundings",
        round(jump, 4),
        f"<= {EDGE_LIMIT}",
        jump <= EDGE_LIMIT,
    )


@dataclass(frozen=True, slots=True)
class Chopped:
    """One pitched or reversed slice a take plays, against the recording's
    (REQ-BEN-27): how alike it is to the recording's slice, changed the same
    way by mph, and to the likeliest mistake, that slice played plain or the
    other way round."""

    slice: int
    shift: int
    backwards: bool
    likeness: float
    rival: float

    @property
    def label(self) -> str:
        pitch = f" {self.shift:+d}" if self.shift else ""
        return f"slice {self.slice}{pitch}{' reversed' if self.backwards else ''}"


def chops(name: str, found: Sequence[Chopped]) -> Check:
    """A chopped break's pitched and reversed slices against the recording's (REQ-BEN-27)."""
    worst = min(found, key=lambda c: c.likeness)
    beaten = [c for c in found if c.rival >= c.likeness]
    wrong = "; ".join(f"{c.label} is more like it played plain or the other way" for c in beaten)
    return Check(
        f"chops: {name}'s worst pitched or reversed slice against the recording's (correlation)",
        round(worst.likeness, 3),
        f">= {CHOP_LIKENESS}, and closer than played plain or the other way",
        worst.likeness >= CHOP_LIKENESS and not beaten,
        note=wrong or f"{len(found)} checked; worst {worst.label}",
    )


def lead_in(levels: Mapping[str, float]) -> Check:
    value = levels["lead_in_ms"]
    return Check(
        "lead-in before the first sound (ms)",
        value,
        f"<= {LEAD_IN_LIMIT_MS}",
        value <= LEAD_IN_LIMIT_MS,
    )


def delivered(data: Audio, rate: int, bits: int, ceiling: float) -> list[Check]:
    """What a mastered take's own file is held to beside its loudness (REQ-MST-03)."""
    peak = audio.true_peak_dbtp(data, rate)
    full, offset = audio.at_full_scale(data, bits), audio.offset_db(data)
    alike = shape.agreement(data, rate, LOW_END_HZ)
    return [
        Check(
            "true peak as delivered (dBTP)",
            round(peak, 2),
            f"<= {ceiling:g}",
            peak <= ceiling + PEAK_SLACK_DB,
        ),
        Check("samples at full scale", full, "0", full == 0),
        Check(
            "DC offset as delivered (dBFS)",
            round(offset, 1),
            f"< {DC_LIMIT_DBFS:g}",
            offset < DC_LIMIT_DBFS,
        ),
        Check(
            f"channels alike below {LOW_END_HZ:g} Hz (correlation)",
            round(alike, 3),
            f">= {LOW_END_AGREES:g}",
            alike >= LOW_END_AGREES,
            "" if alike >= LOW_END_AGREES else "sum the low end: `mono_below` in [master]",
        ),
    ]


def loudness(
    levels: Mapping[str, float],
    gain_db: float,
    target: float,
    ceiling: float,
    *,
    boost_db: float | None = None,
    settled: bool = False,
) -> Check:
    """A mastered take's integrated loudness as delivered: after the trim, if
    any, that keeps its true peaks under ``ceiling`` (REQ-MST-05). The note
    says which way to move the Maximizer. ``boost_db`` is mph's own limiter's,
    where it mastered a SuperCollider take (REQ-MST-08): it found its boost
    for ``target``, or ``settled`` under it where it saturates, so the note
    says what that took instead."""
    value = round(levels["integrated_lufs"] + gain_db, 2)
    off = value - target
    passed = abs(off) <= LOUDNESS_TOLERANCE_LU
    if boost_db is not None:
        return Check(
            "integrated loudness as delivered (LUFS)",
            value,
            f"{'up to ' if settled else ''}{target:g} +/- {LOUDNESS_TOLERANCE_LU:g}",
            passed or (settled and off < 0),
            _limited_note(boost_db, gain_db, ceiling, off, settled=settled),
        )
    notes = []
    if gain_db < 0:
        notes.append(
            f"the delivery turned it down {-gain_db:.2f} dB to keep true peaks under "
            f"{ceiling:g} dBTP: lower the Maximizer's ceiling"
        )
    if not passed:
        way = "raise" if off < 0 else "lower"
        notes.append(f"{way} the Maximizer's boost by about {abs(off):.1f} dB")
    return Check(
        "integrated loudness as delivered (LUFS)",
        value,
        f"{target:g} +/- {LOUDNESS_TOLERANCE_LU:g}",
        passed,
        "; ".join(notes),
    )


def _limited_note(
    boost_db: float, gain_db: float, ceiling: float, off: float, *, settled: bool
) -> str:
    """What mph's limiter did, and, when the take missed its loudness ``off``
    LU, which way the score's loudness has to go: the limiter's boost reached
    the end of its range first (limiter.BOOST_DB)."""
    notes = [f"mastered by mph's limiter, {boost_db:.2f} dB of boost (REQ-MST-08)"]
    if gain_db < 0:
        notes.append(f"then down {-gain_db:.2f} dB to keep true peaks under {ceiling:g} dBTP")
    if settled:
        notes.append("settled where the limiter saturates: more boost would only squash it")
    elif abs(off) > LOUDNESS_TOLERANCE_LU:
        notes.append(
            "as loud as it goes: ask the score for less loudness"
            if off < 0
            else "as quiet as it goes: ask the score for more loudness"
        )
    return "; ".join(notes)


def null_db(first: Audio, second: Audio) -> float:
    """How far two renders of the same length are apart: the peak of their
    difference in dBFS, -200 when they are the same."""
    peak = float(abs(first - second).max()) if first.size else 0.0
    return max(round(audio.db(peak), 1), -200.0) if peak else -200.0


def determinism(
    first: Audio,
    second: Audio,
    *,
    null_limit_db: float | None = None,
    left_out: Sequence[str] = (),
    before: str = "",
) -> Check:
    """REQ-AUD-05: the same score rendered twice gives the same samples.

    SuperCollider must be bit-identical. Renoise passes a null test instead:
    the two renders may differ only below ``null_limit_db`` (-120 dBFS).
    ``left_out`` names the voices muted in both, because their plug-in plays
    by chance (REQ-REN-15); ``before`` names the limiter both were rendered
    before, if any: the Maximizer, or mph's own (REQ-MST-08)."""
    limited = f"before {before} (REQ-AUD-05)" if before else ""
    if null_limit_db is None:
        same_shape = first.shape == second.shape
        differing = int((first != second).sum()) if same_shape else -1
        return Check(
            "determinism: samples differing in a second render",
            float(differing),
            "0 (bit-identical)",
            differing == 0,
            limited if same_shape else "the renders differ in length",
        )
    if first.shape != second.shape:
        return Check("determinism: null test of a second render (dBFS)", 0.0, "same length", False)
    differing = int((first != second).sum())
    level = null_db(first, second)
    note = f"{differing} samples differ" if differing else "bit-identical"
    if limited:
        note += f"; {limited}"
    if left_out:
        plays = "plays" if len(left_out) == 1 else "play"
        note += f"; without {', '.join(left_out)}, which {plays} by chance (REQ-REN-15)"
    return Check(
        "determinism: null test of a second render (dBFS)",
        level,
        f"<= {null_limit_db:g}",
        level <= null_limit_db,
        note,
    )


def accents(
    name: str, pairs: Sequence[tuple[Audio, Audio]], rate: int, frames: int, *, brighter: bool
) -> list[Check]:
    """Accented notes against the same notes unaccented: louder, and (when
    ``brighter``) brighter."""
    if not pairs:
        return []
    louder = min(audio.db(audio.rms(a[:frames]) / audio.rms(p[:frames])) for a, p in pairs)
    found = [
        Check(f"accent: {name} louder (dB)", round(louder, 2), f">= {ACCENT_LOUDER_DB}",
              louder >= ACCENT_LOUDER_DB),
    ]  # fmt: skip
    if brighter:
        ratio = min(
            audio.centroid(a[:frames], rate) / audio.centroid(p[:frames], rate) for a, p in pairs
        )
        found.append(
            Check(f"accent: {name} brighter (centroid ratio)", round(ratio, 3), "> 1", ratio > 1)
        )
    return found


def slides(name: str, stem: Audio, slid: Sequence[Event], rate: int) -> list[Check]:
    """A slid-into note keeps sounding: no retrigger dip where it starts."""
    if not slid:
        return []
    dips = []
    for event in slid:
        at = event.sample(rate)
        # Two cycles of the note either side of the slide, so the waveform's own
        # shape doesn't count as a dip.
        span = round(2 * rate / (440.0 * 2 ** ((event.pitch - 69) / 12)))
        before, after = audio.rms(stem[at - span : at]), audio.rms(stem[at : at + span])
        dips.append(audio.db(after / before) if before else float("-inf"))
    worst = min(dips)
    return [
        Check(f"slide: {name} level change into a slid note (dB)", round(worst, 2),
              f">= {SLIDE_DIP_DB}", worst >= SLIDE_DIP_DB),
    ]  # fmt: skip


def glide(name: str, cents: float) -> Check:
    """A note slid into, then held, settles on its own pitch."""
    return Check(f"slide: {name} pitch error once a glide settles (cents)", round(cents, 1),
                 f"<= {SLIDE_CENTS}", cents <= SLIDE_CENTS)  # fmt: skip


def aliasing(name: str, level_db: float) -> Check:
    """REQ-AUD-04: energy between the harmonics of a high, open, resonant note."""
    return Check(f"aliasing: {name} inharmonic energy (dB)", max(round(level_db, 1), -200.0),
                 f"<= {ALIASING_LIMIT_DB}", level_db <= ALIASING_LIMIT_DB)  # fmt: skip


def sidechain(
    sidechain: Sidechain,
    target: str,
    wet: Audio,
    dry: Audio,
    triggers_s: Sequence[float],
    *,
    rate: int,
) -> list[Check]:
    """REQ-BEN-12 and BM-SC-01: at each trigger hit, the target dips by the
    depth (within the slack) quickly, holds, and is back to full level just
    after the release ends, along a smooth curve. Measured as the ducked
    target against the same target rendered dry. The smoothness check says
    where its biggest step is, and how loud the dry target is there, so a
    step in the duck can be told from a note starting."""
    after_ms = DUCK_RECOVER_AFTER_S * 1000
    dip_ms = sidechain.attack_ms + sidechain.hold_ms + sidechain.release_ms
    dips = audio.dips(
        wet,
        dry,
        triggers_s,
        rate=rate,
        window_s=DUCK_WINDOW_S,
        attack_s=sidechain.attack_ms / 1000,
        search_s=sidechain.attack_ms / 1000 + DUCK_DIP_SEARCH_S,
        recover_s=(dip_ms + after_ms) / 1000,
        reached_db=sidechain.depth_db - DUCK_DEPTH_SLACK_DB,
    )
    name = f"sidechain: {target}"
    if not dips:
        return [Check(f"{name} dip (dB)", 0.0, "measurable", False, "silent at every hit")]
    worst_depth = max((d.depth_db for d in dips), key=lambda v: abs(v - sidechain.depth_db))
    reach = max(d.reach_ms for d in dips)
    recovered = [d.recovered_db for d in dips if not math.isnan(d.recovered_db)]
    level = min(recovered, default=0.0)
    worst = max(dips, key=lambda d: d.step_db)
    step = worst.step_db
    note = f"{len(dips)} of {len(triggers_s)} hits measured"
    where = (
        f"{worst.step_ms:.1f} ms after the {sidechain.trigger} at {worst.at_s:.3f} s: "
        f"{worst.step_gains[0]:.2f} then {worst.step_gains[1]:.2f} dB, with the dry {target} "
        f"at {worst.step_dry[0]:.1f} then {worst.step_dry[1]:.1f} dBFS"
    )
    return [
        Check(f"{name} dip (dB)", round(worst_depth, 2),
              f"{sidechain.depth_db:g} ± {DUCK_DEPTH_SLACK_DB:g}",
              abs(worst_depth - sidechain.depth_db) <= DUCK_DEPTH_SLACK_DB, note),
        Check(f"{name} dip reached (ms)", round(reach, 2), f"<= {DUCK_REACH_MS:g}",
              reach <= DUCK_REACH_MS),
        Check(f"{name} level {after_ms:g} ms after the release (dB)", round(level, 2),
              f">= {DUCK_RECOVERED_DB:g}", level >= DUCK_RECOVERED_DB,
              f"{len(recovered)} of {len(dips)} dips ran their course before the next hit"),
        Check(f"{name} biggest step on the way back (dB per 0.5 ms)", round(step, 3),
              f"<= {DUCK_STEP_DB:g}", step <= DUCK_STEP_DB, where),
    ]  # fmt: skip


def sidechain_mix(under: Sequence[float], after: Sequence[float], hits: int) -> list[Check]:
    """REQ-BEN-12: how much the ducking changes the whole mix, against the
    same mix with the sidechain bypassed, K-weighted. ``under`` and ``after``
    hold one change (dB) per trigger hit, in the windows under the kick and
    after it. Only the one after the kick must be big enough to hear: under
    the kick, the kick itself covers the dip."""
    name = "sidechain: whole mix 100-200 ms after the kick (dB)"
    if not after:
        return [Check(name, 0.0, "measurable", False, "silent after every hit")]
    change = statistics.median(after)
    below = f"{statistics.median(under):+.1f} dB" if under else "silent"
    note = (
        f"against bypass, median of {len(after)} of {hits} hits, weighted as loudness; "
        f"under the kick (5-35 ms): {below}"
    )
    return [
        Check(name, round(change, 2), f"<= -{MIX_AUDIBLE_DB:g}", change <= -MIX_AUDIBLE_DB, note)
    ]


def clips(voice: str, heard: Sequence[tuple[int, float, float, float]]) -> list[Check]:
    """REQ-TRK-02: each cue of a clip voice, near its start and its end, lines up
    with its recording's bars and cancels against them. ``heard`` holds (bar of
    the cue, offset in ms, dB left after cancelling, level in dB)."""
    if not heard:
        return []
    off = max(heard, key=lambda h: abs(h[1]))
    left = max(heard, key=lambda h: h[2])
    cues = len({h[0] for h in heard})
    return [
        Check(
            f"clips: {voice} worst offset from the recording (ms)",
            round(abs(off[1]), 3),
            f"<= {CLIP_OFFSET_LIMIT_MS}",
            abs(off[1]) <= CLIP_OFFSET_LIMIT_MS,
            f"{cues} cues, each checked near its start and its end; furthest off: bar {off[0]}",
        ),
        Check(
            f"clips: {voice} worst match to the recording (dB left after cancelling)",
            round(left[2], 1),
            f"<= {CLIP_LEFT_LIMIT_DB}",
            left[2] <= CLIP_LEFT_LIMIT_DB,
            f"weakest: the cue at bar {left[0]}, playing at {left[3]:+.1f} dB",
        ),
    ]
