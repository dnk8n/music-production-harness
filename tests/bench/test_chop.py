"""A break chopped the jungle way (REQ-BEN-27, REQ-REN-16), and the variants
that chop one at their own tempo, with their own mix (REQ-BEN-07)."""

from __future__ import annotations

import math
import sqlite3
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
import soundfile

from mph.bench import audio, checks, kit, render, sc, score
from mph.bench.score import ScoreError
from mph.brief import fit, knobs
from mph.parts import backfill
from mph.renoise import bridge, luadata
from mph.renoise import plan as song_plan
from tests.bench.breaks import EIGHTHS
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.test_render import add_sample, cfg_for, conn, renoise_ready, runner
from tests.renoise import lua

__all__ = ["conn"]  # the fixture, shared with the render tests

THINK = "c568b434015668e66b3cfd95cf758e0c9278b2ff59fdc9037916f774140a11b0"  # the jungle takes'

# One bar, played twice: a hat stutter, a reversed snare, a ghost snare a
# fourth down, and a roll rising into the next bar, in twos and then threes.
CHOPPED = """
id = "CH"
bpm = 165
bars = 2

[voices.break]
chop    = "1 . 2 . 3 . 4 6 . . 6 3 7 7 7 7"
pitch   = ". . . . . . . . . . . -5 . +2 +4 +7"
reverse = ". . . . R . . . . . . . . . . ."
roll    = ". . . . . . . . . . . . . 2 3 ."
sound = { role = "break" }
"""

# The made-up break below cut to pads a millisecond before their hits: its first snare is
# slice 1, its kick slice 2 and the snare of its second bar slice 9. Two of them are struck
# softer, and all of it is tuned down.
PADS = [(4, 6), (0, 2), (2, 4), (6, 8), (8, 10), (10, 12), (12, 15), (15, 16), (20, 22)]
CUTS = [[round(max(at * 60 / 170 / 4 - 0.001, 0.0), 4) for at in pad] for pad in PADS]
CUT = f"""
id = "BM-PADS"
title = "A break cut to pads"
bpm = 165
bars = 1

[voices.break]
chop    = "2 . 3 . 1 . 2 1 . 1 2 . 9 . 4 9"
pitch   = ". . . . . . . . . . . . . . . +3"
reverse = ". . . . . . . . . . . . . . R ."
soft    = ". . . . . . . 9 . 12 . . . . . ."
params = {{ tune = -2 }}
sound = {{ role = "break", hash = "{THINK}", bpm = 170, cuts = {CUTS}, why = "a test" }}
"""

# Two of its snares, each with a gap after it in the recording, where its next hit is, and a
# rest after it here: as they are, higher, and backwards.
APART = f"""
id = "BM-APART"
title = "Pieces apart"
bpm = 165
bars = 1

[voices.break]
chop    = "1 . . . 2 . . . 1 . . . 2 . . ."
pitch   = ". . . . . . . . +3 . . . . . . ."
reverse = ". . . . . . . . . . . . R . . ."
sound = {{ role = "break", hash = "{THINK}", bpm = 170, cuts = {CUTS[6::2]}, why = "a test" }}
"""

# A break in order, with a jungle take at its own tempo and mix, in Renoise and
# (like it) in SuperCollider.
JUNGLE = """
id = "JG"
bpm = 130
bars = 1

[voices.break]
slices = [1, 2, 3, 4, 5, 6, 7, 8]
sound = { role = "break" }

[variants.jungle]
engine = "renoise"
bpm = 165

[variants.jungle.voices.break]
chop = "1 . 2 . 3 . 4 6 . . 6 . 7 7 7 7"
pitch = ". . . . . . . . . . . . . +2 +4 +7"
roll = ". . . . . . . . . . . . . 2 2 2"
mix = { send = { echo = -2 } }
throws = { echo = ". . . . . . . . . . . . X . . ." }

[variants.jungle.sends.echo]
kind = "delay"
beats = 0.75
feedback = 0.5

[variants.jungle-supercollider]
like = "jungle"
engine = "supercollider"
"""


def _break(loaded: score.Score) -> list[score.Event]:
    return [e for e in score.events(loaded) if e.voice == "break"]


# --- the score ------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-27")
def test_a_chopped_break_plays_slices_pitched_reversed_and_rolled() -> None:
    loaded = score.load_text(CHOPPED)
    voice = loaded.voice("break")
    assert voice.chopped and not voice.slices and voice.chop is not None
    found = _break(loaded)
    sixteenth = loaded.step_s
    bar = [(e.step, e.slice, e.shift, e.backwards, e.strike) for e in found if e.step < 16]
    assert bar == [
        (0, 1, 0, False, 0),
        (2, 2, 0, False, 0),
        (4, 3, 0, True, 0),  # the snare backwards
        (6, 4, 0, False, 0),
        (7, 6, 0, False, 0),
        (10, 6, 0, False, 0),
        (11, 3, -5, False, 0),  # the ghost snare, a fourth down
        (12, 7, 0, False, 0),
        (13, 7, 2, False, 0),
        (13, 7, 2, False, 1),  # rolled in two: thirty-second notes
        (14, 7, 4, False, 0),
        (14, 7, 4, False, 1),
        (14, 7, 4, False, 2),  # and in three
        (15, 7, 7, False, 0),
    ]
    strikes = [e for e in found if e.step == 14]
    assert [e.time_s - strikes[0].time_s for e in strikes] == pytest.approx(
        [0, sixteenth / 3, 2 * sixteenth / 3]
    )
    assert [e.offset_s for e in strikes] == pytest.approx([0, sixteenth / 3, 2 * sixteenth / 3])
    assert len(found) == 2 * len(bar)  # the bar repeats
    # Each pitch and direction is a sound of its own, with its own template.
    assert len({e.kind for e in found}) == 10


@pytest.mark.req("REQ-BEN-27")
def test_chop_mistakes_are_reported() -> None:
    def chop(rows: str, more: str = "") -> score.Score:
        return score.load_text(
            f'id = "C"\nbpm = 120\nbars = 1\n[voices.break]\n{rows}\n'
            f'sound = {{ role = "break" }}\n{more}'
        )

    steps = '"1 . . . . . . . . . . . . . . ."'
    with pytest.raises(ScoreError, match="pitch, reverse, roll and soft rows say how a chop"):
        chop(f"slices = [1, 2]\npitch = {steps}")
    with pytest.raises(ScoreError, match="pitch marks step 2 of bar 1, where no slice starts"):
        chop(f'chop = {steps}\npitch = ". +3 . . . . . . . . . . . . . ."')
    with pytest.raises(ScoreError, match="semitones up to 12 either way"):
        chop(f'chop = {steps}\npitch = "+13 . . . . . . . . . . . . . . ."')
    with pytest.raises(ScoreError, match="R to play it backwards"):
        chop(f'chop = {steps}\nreverse = "X . . . . . . . . . . . . . . ."')
    with pytest.raises(ScoreError, match="strikes from 2 to 4"):
        chop(f'chop = {steps}\nroll = "5 . . . . . . . . . . . . . . ."')
    with pytest.raises(ScoreError, match="dB quieter from 1 to 24"):
        chop(f'chop = {steps}\nsoft = "25 . . . . . . . . . . . . . . ."')
    with pytest.raises(ScoreError, match="a slice from 1 to 16"):
        chop('chop = "17 . . . . . . . . . . . . . . ."')
    with pytest.raises(ScoreError, match="16 steps"):
        chop('chop = "1 . . ."')
    with pytest.raises(ScoreError, match="exactly one of grid, pulse, slices, chop"):
        chop(f"chop = {steps}\nslices = [1, 2]")
    with pytest.raises(ScoreError, match="with no chances"):
        chop(f"chop = {steps}\ndrop = 0.1")
    # Four strikes into a sixteenth at 165 BPM come 23 ms apart: too close.
    with pytest.raises(ScoreError, match="rolls 4 strikes into a sixteenth at 165 BPM, 23 ms"):
        score.load_text(
            CHOPPED.replace(
                'roll    = ". . . . . . . . . . . . . 2 3 ."',
                'roll = ". . . . . . . . . . . . . 4 . ."',
            )
        )
    assert chop(f'chop = {steps}\nroll = "4 . . . . . . . . . . . . . . ."').voice("break").chop


@pytest.mark.req("REQ-BEN-27")
def test_a_break_cut_to_pads_plays_any_hit_of_its_recording_softer_or_as_it_is() -> None:
    loaded = score.load_text(CUT)
    assert loaded.voice("break").sound.cuts == tuple((a, b) for a, b in CUTS)
    found = _break(loaded)
    full = found[0].velocity
    assert [(e.step, e.slice) for e in found if e.velocity < full] == [(7, 1), (9, 1)]
    softer = [20 * math.log10(e.velocity / full) for e in found if e.velocity < full]
    assert softer == pytest.approx([-9, -12], abs=0.01)
    # The same hit at two strengths is one sound: only its pitch and direction change it.
    assert len({e.kind for e in found}) == 6
    # What a score says of its recording is in its hash only once it says it.
    assert "cuts" not in score.recorded(score.load_text(CHOPPED).voice("break").sound)


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.parametrize(
    ("cuts", "said"),
    [
        ("[]", "cuts are 1 to 16 pieces"),
        ("[[0.2, 0.1]]", "each .start, end. in seconds"),
        ("[[0.1, 0.3], [0.2, 0.4]]", "none over another"),
        ("[[-0.1, 0.3]]", "cuts are 1 to 16 pieces"),
        ("[[0.1]]", "each .start, end. in seconds"),
        ("[[0.0, 0.1]]", "voice break plays slice 9 of 1"),
        (str([[n, n + 1] for n in range(17)]), "cuts are 1 to 16 pieces"),
    ],
)
def test_mistakes_in_cuts_are_reported(cuts: str, said: str) -> None:
    with pytest.raises(ScoreError, match=said):
        score.load_text(CUT.replace(str(CUTS), cuts))


def _kick_on_two_pads() -> score.Score:
    """CUT with its kick, pad 2, on pad 9 as well, in place of the second snare there."""
    return score.load_text(CUT.replace(str(CUTS), str([*CUTS[:8], CUTS[1]])))


@pytest.mark.req("REQ-BEN-27")
def test_one_piece_of_a_recording_can_be_on_several_pads() -> None:
    cuts = _kick_on_two_pads().voice("break").sound.cuts
    assert cuts[8] == cuts[1] and len(cuts) == 9
    # The same piece, and not one that only overlaps it.
    nudged = [*CUTS[:8], [CUTS[1][0], CUTS[1][1] - 0.01]]
    with pytest.raises(ScoreError, match="none over another, though one can be listed again"):
        score.load_text(CUT.replace(str(CUTS), str(nudged)))


@pytest.mark.req("REQ-BEN-27")
def test_cuts_belong_to_a_pinned_recording_and_a_chop() -> None:
    with pytest.raises(ScoreError, match="bpm and cuts are about a sound pinned by hash"):
        score.load_text(CUT.replace(f'hash = "{THINK}", bpm = 170, ', ""))
    rows = CUT[CUT.index("chop ") : CUT.index("params")]
    with pytest.raises(ScoreError, match="voice break has cuts, so give it a chop"):
        drum = CUT.replace(rows, f'grid = "{" ".join("x" * 16)}"\n')
        score.load_text(drum.replace("bpm = 170, ", ""))
    in_order = score.load_text(CUT.replace(rows, "slices = [1, 2, 9, 4]\n")).voice("break")
    assert (in_order.last_slice, len(in_order.sound.cuts)) == (9, len(CUTS))
    with pytest.raises(ScoreError, match="voice break plays slice 11 of 9"):
        score.load_text(CUT.replace(rows, "slices = [1, 2, 11, 4]\n"))
    # A variant that plays another break has none of the cuts, and one that changes
    # something else about the sound keeps them. One with fewer is found on load.
    others = "\n[variants.other.voices.break]\nsound = {{ {} }}\n"
    for change, left in (('hash = "", why = ""', 0), ('why = "still"', len(CUTS))):
        taken, _ = score.variant_of(score.load_text(CUT + others.format(change)), "other")
        assert len(taken.voice("break").sound.cuts) == left
    with pytest.raises(ScoreError, match="voice break plays slice 9 of 1"):
        score.load_text(CUT + others.format("cuts = [[0.0, 0.1]]"))


@pytest.mark.req("REQ-BEN-27")
def test_a_score_that_chops_nothing_keeps_its_hash() -> None:
    """Rated takes keep their renders: chops add nothing to a score without them."""
    eighths = score.load_text(EIGHTHS)
    takes = {
        name: score.variant_of(eighths, name)[0].digest() for name in ("renoise", "fresh-take")
    }
    assert takes == {"renoise": "4ad737e8ef24d5d8", "fresh-take": "65fb88fdf9c03251"}
    played = score.load("BM-DRUM-12")
    assert score.variant_of(played, "wild")[0].digest() == "d26cdd01e1992faf"


# --- variants -------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-07")
@pytest.mark.req("REQ-BEN-27")
def test_a_variant_chops_a_break_at_its_own_tempo_with_its_own_mix() -> None:
    loaded = score.load_text(JUNGLE)
    assert [v.name for v in score.all_variants(loaded)] == [
        "renoise",
        "supercollider",
        "jungle",
        "jungle-supercollider",
    ]
    plain, _ = score.variant_of(loaded, "renoise")
    assert (plain.bpm, plain.mixed, plain.voice("break").chop) == (130, False, None)
    jungle, variant = score.variant_of(loaded, "jungle")
    voice = jungle.voice("break")
    assert (jungle.bpm, voice.slices, variant.engine) == (165, (), "renoise")
    assert voice.chop is not None and voice.chop.roll
    assert jungle.mixed and [s.name for s in jungle.sends] == ["echo"]
    assert voice.strip is not None and jungle.supercollider_only == ""  # Renoise builds it
    copy, other = score.variant_of(loaded, "jungle-supercollider")
    assert other.engine == "supercollider" and copy.digest() != jungle.digest()
    assert score.events(copy) == score.events(jungle)
    assert len({plain.digest(), jungle.digest(), copy.digest()}) == 3
    # The throw opens the echo on the snare that ends the bar, at the take's tempo.
    lane = voice.strip.lane("echo")
    assert lane is not None
    opened = [bar for bar, level in lane.points if level == -2]
    assert opened[0] == pytest.approx(1 + 12 / 16, abs=0.01)


@pytest.mark.req("REQ-BEN-07")
def test_variant_tempo_like_and_mix_mistakes_are_reported() -> None:
    with pytest.raises(ScoreError, match="variant jungle: bpm is a tempo from 20 to 400"):
        score.load_text(JUNGLE.replace("bpm = 165", "bpm = 500"))
    with pytest.raises(ScoreError, match="is like 'nope', which isn't a variant declared here"):
        score.load_text(JUNGLE.replace('like = "jungle"', 'like = "nope"'))
    twice = JUNGLE + '[variants.again]\nlike = "jungle-supercollider"\n'
    with pytest.raises(ScoreError, match="isn't a variant declared here that is like no other"):
        score.load_text(twice)
    mixed = JUNGLE.replace("[voices.break]\n", "[master]\nlevel = -1\n\n[voices.break]\n", 1)
    with pytest.raises(ScoreError, match="gives the score a mix, and it has one of its own"):
        score.load_text(mixed)
    hats = JUNGLE.replace(
        "[variants.jungle]",
        '[voices.chh]\ngrid = "x . x . x . x . x . x . x . x ."\nsound = { role = "hat" }\n\n'
        '[variants.hats.voices.chh]\nchop = "1 . . . . . . . . . . . . . . ."\n\n'
        "[variants.jungle]",
    )
    with pytest.raises(ScoreError, match="variant hats, voice chh: only a break is chopped"):
        score.load_text(hats)
    # Three strikes into a sixteenth are far enough apart at 130, but not at 220.
    fast = JUNGLE.replace("bpm = 165", "bpm = 220").replace(". 2 2 2", ". 3 . .")
    with pytest.raises(ScoreError, match="rolls 3 strikes into a sixteenth at 220 BPM"):
        score.load_text(fast)


@pytest.mark.req("REQ-BEN-27")
def test_the_breakbeat_chops_jungle_takes() -> None:
    """BM-DRUM-09's jungle takes: the Think break at 165, chopped on sixteenths."""
    loaded = score.load("BM-DRUM-09")
    jungle, variant = score.variant_of(loaded, "jungle")
    found = _break(jungle)
    assert (jungle.bpm, len(found), variant.engine) == (165, 72, "renoise")
    assert jungle.voice("break").sound.hash == THINK
    assert {e.shift for e in found} == {0, -5, 2, 4, 7}
    assert sorted(e.step for e in found if e.backwards) == [94, 126]  # into bar 7, and the end
    assert [e.strike for e in found if 61 <= e.step <= 63] == [0, 1, 0, 1, 0, 1]
    assert jungle.supercollider_only == "" and jungle.mixed
    copy, other = score.variant_of(loaded, "jungle-supercollider")
    assert other.engine == "supercollider" and score.events(copy) == score.events(jungle)


# --- SuperCollider --------------------------------------------------------------------


def _plan(loaded: score.Score, frames: int = 4410, rate: int = 44100) -> sc.Plan:
    """A plan for a chopped break that plays a recording of 8 slices, each
    ``frames`` long, at ``rate``, 1.1 times as fast as it was recorded."""
    choices = [
        kit.Choice(v.name, "mph_play1", "catalogue", path="/lib/break.wav") for v in loaded.voices
    ]
    slices = [sc.Slice(n * frames, frames) for n in range(8)]
    return sc.Plan(
        loaded, choices, 48000, Path("/defs"), slices=slices, slice_rate=1.1, break_rate=rate
    )


@pytest.mark.req("REQ-BEN-27")
def test_supercollider_plays_a_slice_faster_for_its_pitch_or_backwards_from_its_end() -> None:
    loaded = score.load_text(CHOPPED)
    plan = _plan(loaded)
    found = _break(loaded)
    bundles = sc.build(plan, found)
    started = [
        {str(k): float(v) for k, v in zip(m.args[4::2], m.args[5::2], strict=True)}
        for b in bundles
        for m in b.messages
        if m.address == "/s_new" and m.args[0] == "mph_play1"
    ]
    assert len(started) == len(found)
    own = 4410 / 44100  # a slice's length at its own speed
    plain, backwards, low = started[0], started[2], started[6]
    assert plain["start"] == 0 and plain["rate"] == pytest.approx(1.1)
    # A slice followed by a rest plays to its own end, which its fade stops on.
    assert plain["dur"] == pytest.approx(own / 1.1 - sc.SLICE_FADE_S)
    # Backwards from its last frame, at the same speed, its fade ending on its first.
    assert backwards["start"] == 3 * 4410 - 1 and backwards["rate"] == pytest.approx(-1.1)
    assert backwards["dur"] == pytest.approx(own / 1.1 - sc.SLICE_FADE_S)
    # Five semitones down plays slower, so for longer.
    assert low["rate"] == pytest.approx(1.1 * 2 ** (-5 / 12))
    # A rolled strike plays only until the next one.
    rolled = [s for s, e in zip(started, found, strict=True) if e.step == 14]
    assert rolled[0]["dur"] == pytest.approx(loaded.step_s / 3)
    assert sc.until_next(found)[:3] == pytest.approx(
        [found[1].time_s - found[0].time_s, found[2].time_s - found[1].time_s, 2 * loaded.step_s]
    )


def _choice(path: Path, *, cuts: bool) -> kit.Choice:
    """The break a voice plays: the one its score pins, or another."""
    found = kit.Choice("break", "mph_play1", "catalogue", path=str(path), bpm=170.0)
    return replace(found, cuts=tuple((a, b) for a, b in CUTS)) if cuts else found


@pytest.mark.req("REQ-BEN-27")
def test_a_score_cuts_and_tunes_its_own_recording_and_slices_any_other_in_eighths(
    tmp_path: Path,
) -> None:
    drum_break(tmp_path / "break.wav")
    loaded = score.load_text(CUT)
    slices, speed, rate = render._slicing(loaded, [_choice(tmp_path / "break.wav", cuts=True)])
    assert [(s.start, s.frames) for s in slices] == [
        (round(a * rate), round((b - a) * rate)) for a, b in CUTS
    ]
    assert speed == pytest.approx(165 / 170 * 2 ** (-2 / 12))  # to the tempo, then two semitones
    # Another break: its first bar's eighths, and the same eight again from slice 9.
    other, fit, _ = render._slicing(loaded, [_choice(tmp_path / "break.wav", cuts=False)])
    assert fit == pytest.approx(165 / 170)  # the tuning is the pinned recording's, as its cuts are
    assert len(other) == 16 and other[:8] == other[8:]
    eighth = 60 / 170 / 2 * rate
    assert [s.start / eighth for s in other[:8]] == pytest.approx(list(range(8)), abs=0.1)


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.req("REQ-BEN-16")
def test_only_the_recording_a_score_pins_is_cut_where_it_says(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    catalogue_think(conn, tmp_path / "lib")
    loaded = score.load_text(CUT)
    (own,) = kit.choose(loaded, conn, tmp_path / "data")
    assert own.digest == THINK and [list(pair) for pair in own.cuts] == CUTS
    away = score.load_text(CUT.replace(THINK, "0" * 64))
    (found,) = kit.choose(away, conn, tmp_path / "data")
    assert found.digest == THINK and found.cuts == ()  # a search found it


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.req("REQ-BEN-05")
def test_mphs_own_drums_play_a_spare_hit_as_the_one_it_is_spare_for() -> None:
    loaded = score.load_text(CUT)
    plan = sc.Plan(loaded, [kit.Choice("break", "mph_break", "no catalogue")], 48000, Path("/d"))
    started = [
        dict(zip(m.args[4::2], m.args[5::2], strict=True))
        for b in sc.build(plan, _break(loaded))
        for m in b.messages
        if m.address == "/s_new" and m.args[0] == "mph_break"
    ]
    played = [e.slice for e in _break(loaded)]
    assert 9 in played and [a["slice"] for a in started] == [1 if n == 9 else n for n in played]


def _plays_as_one_pad(pad: int) -> score.Score:
    """CUT with its kick on one pad, which also plays what the other did."""
    row = CUT.replace(str(CUTS), str(CUTS[:8]))
    return score.load_text(row.replace("2 . 9 . 4 9", f"2 . {pad} . 4 {pad}"))


@pytest.mark.req("REQ-BEN-27")
def test_supercollider_plays_a_piece_alike_from_each_of_its_pads(tmp_path: Path) -> None:
    drum_break(tmp_path / "break.wav")

    def played(loaded: score.Score) -> list[list[object]]:
        cuts = loaded.voice("break").sound.cuts
        choice = replace(_choice(tmp_path / "break.wav", cuts=True), cuts=cuts)
        slices, speed, rate = render._slicing(loaded, [choice])
        plan = sc.Plan(
            loaded, [choice], 48000, Path("/d"), slices=slices, slice_rate=speed, break_rate=rate
        )
        return [
            list(m.args[4:])
            for b in sc.build(plan, _break(loaded))
            for m in b.messages
            if m.address == "/s_new" and m.args[0] == "mph_play1"
        ]

    assert played(_kick_on_two_pads()) == played(_plays_as_one_pad(2))


# --- Renoise --------------------------------------------------------------------------


def _tracks(loaded: score.Score) -> list[song_plan.Track]:
    """The break's track as render.renoise_tracks makes it, with a copy for
    each pitch and direction (REQ-REN-16)."""
    starts = tuple(n * 4410 for n in range(8))
    ends = tuple(sorted(8 * 4410 - (s + 4410) for s in starts))
    found = _break(loaded)
    wanted = sorted(
        {(e.shift, e.backwards) for e in found} - {(0, False)}, key=lambda p: (p[1], p[0])
    )
    copies = tuple(
        song_plan.Copy(
            f"break {'reversed' if back else f'{shift:+d}'}",
            "/w/reversed.wav" if back else "/lib/break.wav",
            1.5 + shift,
            ends if back else starts,
            tuple(range(8, 0, -1) if back else range(1, 9)),
            shift,
            back,
        )
        for shift, back in wanted
    )
    lengths = tuple(4410 / 44100 / 1.1 for _ in range(8))
    return [
        song_plan.Track(
            "break", "/lib/break.wav", 1.0, semitones=1.5, slices=starts, copies=copies,
            lengths=lengths,
        )
    ]  # fmt: skip


@pytest.mark.req("REQ-REN-16")
@pytest.mark.req("REQ-REN-06")
def test_renoise_plays_each_pitch_and_direction_on_a_copy_of_the_sliced_break() -> None:
    loaded = score.load_text(CHOPPED)
    song = song_plan.song(
        loaded, score.events(loaded), _tracks(loaded), rate=48000, save="x", renders=[]
    )
    track = cast("list[dict[str, Any]]", song["tracks"])[0]
    more = track["more"]
    assert [m["name"] for m in more] == [
        "break -5",
        "break +2",
        "break +4",
        "break +7",
        "break reversed",
    ]
    assert [m["instrument"] for m in more] == [2, 3, 4, 5, 6] and song["instruments"] == 6
    assert [(m["transpose"], m["fine_tune"]) for m in more[:2]] == [(-4, 64), (4, -64)]
    assert more[4]["sample"] == "/w/reversed.wav"
    # Rolled strikes are notes of their own: the lines per beat go up to hold them.
    assert cast("int", song["lpb"]) > 4
    notes = [n for n in track["notes"] if not n.get("off")]
    assert len(notes) == len(_break(loaded))
    reversed_snare = next(n for n in notes if n.get("sound") == 5)
    assert reversed_snare["slice"] == 6  # slice 3 backwards is the reversed copy's sixth
    assert [n.get("sound") for n in notes[:7]] == [None, None, 5, None, None, None, 1]
    # A slice followed by a rest is let go at its own end, as SuperCollider stops it.
    offs = [n for n in track["notes"] if n.get("off")]
    assert offs and all(n["line"] >= 0 for n in offs)


@pytest.mark.lua
@pytest.mark.req("REQ-REN-16")
@pytest.mark.req("REQ-BEN-27")
def test_cuts_out_of_order_play_from_the_keys_renoise_gives_them(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    catalogue_think(conn, tmp_path / "lib")
    loaded = score.load_text(CUT)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    outcome = render.run(loaded.id, cfg, runner(), conn, home=home, clock=fake.clock())
    track = fake.performed[0]["songs"][0]["tracks"][0]
    frames = [(round(a * 44100), round(a * 44100) + round((b - a) * 44100)) for a, b in CUTS]
    marks = sorted([*(a for a, _ in frames), frames[7][1], frames[8][1]])  # as they lie in it
    assert track["slices"] == marks  # where each starts, and the two that end in a gap end
    notes = [n for n in track["notes"] if not n.get("off")]
    place = {n: 1 + marks.index(a) for n, (a, _) in enumerate(frames, start=1)}
    played = [(e.slice, e.shift, e.backwards) for e in _break(loaded)]
    assert [n["slice"] for n in notes] == [
        len(marks) - place[n] if backwards else place[n] for n, _, backwards in played
    ]
    assert [m["name"] for m in track["more"]] == ["break +3", "break reversed"]
    assert _measured(outcome, "chops: break")["passed"]
    assert outcome.passed and outcome.report["engine"] == "renoise"


@pytest.mark.lua
@pytest.mark.req("REQ-REN-16")
@pytest.mark.req("REQ-BEN-27")
def test_renoise_plays_a_piece_on_two_pads_from_one_slice(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sample is marked where a piece starts, so one piece is one slice."""
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    catalogue_think(conn, tmp_path / "lib")
    loaded = _kick_on_two_pads()
    monkeypatch.setattr(render, "load", lambda _: loaded)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    outcome = render.run(loaded.id, cfg, runner(), conn, home=home, clock=fake.clock())
    track = fake.performed[0]["songs"][0]["tracks"][0]
    starts = sorted(round(a * 44100) for a, _ in CUTS[:8])
    assert track["slices"][:-1] == starts  # and where the last one ends, in a gap
    kick = 1 + starts.index(round(CUTS[1][0] * 44100))
    notes = [n for n in track["notes"] if not n.get("off")]
    for note, event in zip(notes, _break(loaded), strict=True):
        if event.slice in (2, 9):
            assert note["slice"] == kick and not event.backwards
    assert _measured(outcome, "timing")["passed"] and _measured(outcome, "chops: break")["passed"]


@pytest.mark.req("REQ-REN-16")
def test_a_piece_is_marked_where_it_ends_if_nothing_starts_there() -> None:
    """Renoise plays a slice up to the next mark."""
    near = 44  # a millisecond
    # The second starts where the first ends, give or take a frame's rounding, and the third
    # a little after the second; then comes a gap, and a piece to the recording's end.
    pieces = [(0, 1000), (999, 2000), (2000 + near, 3000), (5000, 9000 - near)]
    marks, numbers = song_plan.slice_marks(pieces, 44100, 9000)
    assert marks == (0, 999, 2000 + near, 3000, 5000) and numbers == (1, 2, 3, 5)
    # In another order, and one of them twice; and the same recording going on for longer.
    marks, numbers = song_plan.slice_marks([pieces[3], *pieces[:2], pieces[3]], 44100, 9500)
    assert marks == (0, 999, 2000, 5000, 9000 - near) and numbers == (4, 1, 2, 4)


@pytest.mark.lua
@pytest.mark.req("REQ-REN-16")
@pytest.mark.req("REQ-BEN-27")
def test_a_piece_stops_at_its_end_where_the_recording_goes_on(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ended by a note-off alone, a piece plays on into the next hit for as long as Renoise
    fades it: in real Renoise a funk break's pieces did, for 4 to 7 ms (2027-01-02)."""
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    catalogue_think(conn, tmp_path / "lib")
    loaded = score.load_text(APART)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    outcome = render.run(loaded.id, cfg, runner(), conn, home=home, clock=fake.clock())
    data, rate = audio.read(outcome.folder / "stems" / "break.wav")
    stem = np.abs(audio.mono(data))
    for hit in _break(loaded):
        start, end = loaded.voice("break").sound.cuts[hit.slice - 1]
        over = hit.time_s + (end - start) * 170 / 165 / 2 ** (hit.shift / 12)
        assert stem[round((over - 0.02) * rate) : round(over * rate)].max() > 1e-3
        assert stem[round((over + 0.001) * rate) : round((over + 0.02) * rate)].max() < 1e-5
    assert _measured(outcome, "chops: break")["passed"] and outcome.passed


@pytest.mark.lua
@pytest.mark.req("REQ-REN-16")
def test_the_tool_builds_a_chopped_breaks_copies(tmp_path: Path) -> None:
    loaded = score.load_text(CHOPPED)
    tracks = _tracks(loaded)
    sample, backwards = tmp_path / "break.wav", tmp_path / "reversed.wav"
    sample.write_bytes(b"x")
    backwards.write_bytes(b"x")
    copies = tuple(
        replace(c, sample=str(backwards if c.backwards else sample)) for c in tracks[0].copies
    )
    tracks = [replace(tracks[0], sample=str(sample), copies=copies)]
    song = song_plan.song(loaded, score.events(loaded), tracks, rate=48000, save="x", renders=[])
    path = tmp_path / "plan.lua"
    path.write_text(luadata.document(song), "utf-8")

    built = lua.run("build", str(path))

    assert built["instruments"] == 6
    names = [state["name"] for state in built["instrument_states"]]
    assert names == ["break", "break -5", "break +2", "break +4", "break +7", "break reversed"]
    # Each copy is sliced as the break is: its sample and a slice alias for each slice.
    assert all(len(state["samples"]) == 9 for state in built["instrument_states"])
    played = [n for n in built["notes"] if n["note"] != 120]
    assert {n["instrument"] for n in played} == {0, 1, 2, 3, 4, 5}  # Renoise counts from 0


# --- rendered -------------------------------------------------------------------------


def drum_break(
    path: Path, bpm: float = 170.0, rate: int = 44100, bars: int = 2, channels: int = 1
) -> None:
    """A made-up break to chop: a kick and a snare where the Think break has
    them, and a hat on every sixteenth, at 16 bits. In stereo the snare leans
    left and the hats right."""
    step = 60 / bpm / 4
    out = np.zeros((round(bars * 16 * step * rate), channels))
    noise = np.random.default_rng(7)
    t = np.arange(round(0.25 * rate)) / rate
    kick = np.sin(2 * np.pi * (50 * t + 4 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14)
    snare = 0.6 * noise.uniform(-1, 1, len(t)) * np.exp(-t * 22)
    snare += 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30)
    hat = np.diff(noise.uniform(-1, 1, round(0.05 * rate) + 1)) * 0.5
    hat *= np.exp(-np.arange(len(hat)) / rate * 90)
    for at in range(bars * 16):
        sounds = [(0.5 if at % 2 == 0 else 0.3, hat, (0.4, 1.0))]
        sounds += [(0.9, kick, (1.0, 1.0))] if at % 16 in (0, 10) or at == 22 else []
        sounds += [(0.7, snare, (1.0, 0.5))] if at % 16 in (4, 12) or at == 15 else []
        first = round(at * step * rate)
        for level, sound, sides in sounds:
            piece = sound[: len(out) - first, None]
            lean = np.array(sides if channels == 2 else (1.0,))
            out[first : first + len(piece)] += level * piece * lean
    soundfile.write(str(path), out / (1.05 * np.abs(out).max()), rate, subtype="PCM_16")


def catalogue_think(conn: sqlite3.Connection, lib: Path, channels: int = 1) -> Path:
    """A made-up Think break, catalogued at 170 BPM under the jungle takes' hash."""
    name = "Think Break 170bpm.wav"
    add_sample(
        conn, lib, name, [("role", "break"), ("bpm", "170")], form="loop",
        seconds=2 * 4 * 60 / 170, digest=THINK,
    )  # fmt: skip
    with conn:
        conn.execute("UPDATE asset SET channels = ? WHERE hash = ?", (channels, THINK))
    drum_break(lib / name, channels=channels)
    return lib / name


def _measured(outcome: render.Outcome, start: str) -> dict[str, Any]:
    report = cast("dict[str, Any]", outcome.report)
    found: dict[str, Any] = next(m for m in report["measurements"] if m["name"].startswith(start))
    return found


@pytest.mark.req("REQ-BEN-27")
def test_a_chopped_break_renders_in_supercollider_and_its_slices_are_checked(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cfg = cfg_for(tmp_path)
    catalogue_think(conn, tmp_path / "lib")
    outcome = render.run(
        "BM-DRUM-09", cfg, runner(), conn, home=tmp_path, variant="jungle-supercollider"
    )
    chops = _measured(outcome, "chops: break")
    assert chops["passed"] and chops["value"] >= checks.CHOP_LIKENESS
    assert "6 checked" in chops["note"]  # two reversed slices, four pitched
    assert _measured(outcome, "timing")["passed"] and _measured(outcome, "clicks: break")["passed"]
    assert outcome.passed and outcome.report["engine"] == "supercollider"


@pytest.mark.lua
@pytest.mark.req("REQ-REN-16")
@pytest.mark.req("REQ-BEN-27")
def test_a_chopped_break_renders_in_renoise_on_copies_of_its_sliced_break(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    think = catalogue_think(conn, tmp_path / "lib")
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    outcome = render.run(
        "BM-DRUM-09", cfg, runner(), conn, home=home, clock=fake.clock(), variant="jungle"
    )
    track = fake.performed[0]["songs"][0]["tracks"][0]
    names = [m["name"] for m in track["more"]]
    assert names == ["break -5", "break +2", "break +4", "break +7", "break reversed"]
    backwards = Path(track["more"][-1]["sample"])
    assert backwards.parent == outcome.folder / "work" and backwards.suffix == think.suffix
    assert track["more"][-1]["slices"][0] == 0  # the last slice, backwards, comes first
    assert _measured(outcome, "chops: break")["passed"]
    assert outcome.passed and outcome.report["engine"] == "renoise"


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.req("REQ-BEN-05")
def test_without_a_break_mph_plays_the_chop_on_its_own_drums(tmp_path: Path) -> None:
    outcome = render.run(
        "BM-DRUM-09", cfg_for(tmp_path), runner(), None, home=tmp_path,
        variant="jungle-supercollider",
    )  # fmt: skip
    report = cast("dict[str, Any]", outcome.report)
    assert report["kit"][0]["sound"] == "mph_break"
    assert not [m for m in report["measurements"] if m["name"].startswith("chops")]
    assert _measured(outcome, "timing")["passed"]


# --- where a chop is cut --------------------------------------------------------------


def live_kit(bpm: float, rate: int) -> tuple[np.ndarray, list[float | None]]:
    """A bar and a beat of a drummer, and where each eighth's hit starts, in
    seconds: early or late, a snare that goes on growing for 25 ms after the
    stick lands, a soft hat over a kick's ring, and an eighth with no hit."""
    noise = np.random.default_rng(3)
    t = np.arange(round(0.6 * rate)) / rate
    kick = np.sin(2 * np.pi * 52 * t) * np.exp(-t * 5)
    kick[: rate // 200] += 0.2 * noise.uniform(-1, 1, rate // 200)
    bursts = np.repeat(noise.uniform(0.5, 1.0, 1 + len(t) * 1000 // rate), rate // 1000)[: len(t)]
    snare = noise.uniform(-1, 1, len(t)) * np.where(t < 0.025, 0.3 + 28 * t, np.exp(-18 * t + 0.45))
    snare *= np.pad(bursts, (0, len(t) - len(bursts)), mode="edge")
    hat = np.diff(noise.uniform(-1, 1, len(t) + 1)) * np.exp(-60 * t)
    drums = {"kick": 0.8 * kick, "snare": 0.5 * snare, "hat": 0.06 * hat}
    eighth = 60 / bpm / 2
    played = [
        ("kick", 0.0), ("hat", 0.012), ("snare", -0.008), ("hat", 0.015), ("", 0.0),
        ("kick", 0.006), ("snare", -0.018), ("hat", 0.01), ("kick", -0.012),
    ]  # fmt: skip
    out = 0.0005 * noise.uniform(-1, 1, round(10 * eighth * rate))
    starts: list[float | None] = []
    for n, (drum, late) in enumerate(played):
        starts.append(n * eighth + late if drum else None)
        if drum:
            first = round((n * eighth + late) * rate)
            piece = drums[drum][: len(out) - first]
            out[first : first + len(piece)] += piece
    return out, starts


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.parametrize(("bpm", "rate"), [(90.0, 44100), (120.0, 48000), (170.0, 96000)])
def test_a_chops_slices_are_cut_where_their_hits_start(bpm: float, rate: int) -> None:
    signal, starts = live_kit(bpm, rate)
    slices = audio.hit_slices(signal, rate, bpm)
    assert len(slices) == 8 and slices[0][0] == 0
    cuts = [first for first, _ in slices] + [slices[-1][0] + slices[-1][1]]
    # Each has the whole of its hit, from at most 3 ms before it, and ends where the
    # next one's starts: the last at the next bar's kick, though that came early.
    for n, (cut, start) in enumerate(zip(cuts, starts, strict=True)):
        if start is None:  # no hit: the eighth itself
            assert cut == round(n * 60 / bpm / 2 * rate)
        else:
            assert 0 <= start - cut / rate <= 0.003, f"slice {n + 1}"
    assert all(a + frames == b for (a, frames), b in zip(slices, cuts[1:], strict=True))


@pytest.mark.req("REQ-BEN-27")
def test_silence_and_a_recording_shorter_than_a_bar_are_cut_on_the_beat() -> None:
    eighth = 24000  # at 60 BPM and 48 kHz
    silence = audio.hit_slices(np.zeros(8 * eighth), 48000, 60.0)
    assert silence == [(n * eighth, eighth) for n in range(8)]
    short = audio.hit_slices(np.zeros(eighth), 48000, 60.0)
    assert short[0] == (0, eighth) and all(start == eighth for start, _ in short[1:])


@pytest.mark.req("REQ-BEN-27")
def test_a_row_of_slices_keeps_the_cuts_dean_rated(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    sound, rate = audio.read(catalogue_think(conn, tmp_path / "lib"))
    signal = audio.mono(sound)
    for text, cut in ((CHOPPED, audio.hit_slices), (JUNGLE, audio.slice_points)):
        loaded = score.load_text(text)
        slices, _, native = render._slicing(loaded, kit.choose(loaded, conn, tmp_path / "data"))
        assert native == rate
        assert [(s.start, s.frames) for s in slices] == cut(signal, rate, 170.0)


# --- the measures ---------------------------------------------------------------------


@pytest.mark.req("REQ-REN-16")
@pytest.mark.parametrize(
    ("subtype", "kind"), [("PCM_16", "WAV"), ("PCM_24", "AIFF"), ("FLOAT", "WAV")]
)
def test_a_reversed_copy_is_the_first_bar_backwards_sample_for_sample(
    tmp_path: Path, subtype: str, kind: str
) -> None:
    source = tmp_path / f"break.{kind.lower()}"
    wave = np.random.default_rng(3).uniform(-0.9, 0.9, (1000, 2))
    soundfile.write(str(source), wave, 44100, subtype=subtype, format=kind)
    target = audio.reversed_copy(source, 600, tmp_path / "work" / f"reversed.{kind.lower()}")
    made, own = soundfile.info(str(target)), soundfile.info(str(source))
    assert (made.samplerate, made.subtype, made.format, made.frames) == (44100, subtype, kind, 600)
    exact = "float64" if subtype == "FLOAT" else "int32"
    assert np.array_equal(
        soundfile.read(str(target), dtype=exact)[0],
        soundfile.read(str(source), dtype=exact)[0][:600][::-1],
    )
    assert own.frames == 1000  # the source is left as it was


@pytest.mark.req("REQ-BEN-27")
def test_likeness_finds_the_same_shape_nearby_and_not_a_turned_one() -> None:
    rate = 48000
    sound = np.random.default_rng(5).normal(size=4800) * np.exp(-np.arange(4800) / 800)
    later = np.concatenate([np.zeros(96), 0.5 * sound])  # 2 ms late, and quieter
    assert audio.likeness(later, sound, rate) == pytest.approx(1.0)
    assert audio.likeness(sound[::-1], sound, rate) < 0.2
    assert audio.likeness(np.zeros(4800), sound, rate) == 0.0
    # Below 4 kHz, a hum stays where it was and a whistle goes.
    seconds = np.arange(4800) / rate
    hum = np.sin(2 * np.pi * 1000 * seconds)
    low = audio.lowpassed((hum + np.sin(2 * np.pi * 12000 * seconds))[:, None], rate, 4000.0)
    assert low.shape == (4800,) and np.allclose(low[480:-480], hum[480:-480], atol=0.01)
    # A slice a sampler plays a fifth up is the same frames, read 1.5 times as fast.
    recording = np.sin(2 * np.pi * 220 * np.arange(44100) / 44100)[:, None]
    up = audio.played_slice(recording, 44100, 0, 4410, speed=1.5, backwards=False, to_rate=44100)
    assert (
        len(up) == 2940
        and audio.likeness(np.sin(2 * np.pi * 330 * np.arange(2940) / 44100), up, 44100) > 0.99
    )


@pytest.mark.req("REQ-BEN-27")
def test_the_chop_check_wants_each_slice_closer_to_mphs_than_to_the_mistakes() -> None:
    fine = [checks.Chopped(3, -5, False, 0.97, 0.2), checks.Chopped(7, 0, True, 0.95, 0.05)]
    passed = checks.chops("break", fine)
    assert passed.passed and passed.value == 0.95 and "worst slice 7 reversed" in passed.note
    low = checks.chops("break", [*fine, checks.Chopped(2, 3, False, 0.85, 0.3)])
    assert not low.passed and "slice 2 +3" in low.note
    beaten = checks.chops("break", [checks.Chopped(3, 0, True, 0.95, 0.96)])
    assert not beaten.passed and "more like it played plain or the other way" in beaten.note


# --- parts and briefs -----------------------------------------------------------------


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.req("REQ-PRT-02")
def test_a_jungle_takes_parts_are_its_chop_at_its_tempo_with_its_echo() -> None:
    raw = tomllib.loads(JUNGLE)
    report = {"engine": "supercollider", "kit": [{"voice": "break", "hash": "d" * 64}]}
    played = backfill.applied_variant(raw, "jungle-supercollider", report)
    voice = played["voices"]["break"]
    assert "slices" not in voice and voice["chop"].startswith("1 . 2")
    assert (played["bpm"], list(played["sends"])) == (165, ["echo"])
    assert voice["throws"] == {"echo": ". . . . . . . . . . . . X . . ."}


@pytest.mark.req("REQ-BEN-27")
def test_a_brief_turns_a_chop_with_its_bars_and_counts_its_swung_slices() -> None:
    rest = ". . . . . . . . . . . . . . . ."
    two = {
        "chop": "1 . . . . . . . 2 . . . . . . . | 3 . . . . . . . 4 5 . . . . . .",
        "pitch": f"{rest} | . . . . . . . . +3 . . . . . . .",
    }
    assert fit.repeats_every(two) == 2
    turned = fit.rotated(two, 1)
    assert turned["chop"].startswith("3") and turned["pitch"].endswith(f"| {rest}")
    assert fit.offbeats(two) == 0.5  # slice 5 on an off step, every other bar
    assert knobs.controls({**two, "sound": {"role": "break"}}, "break") == {}
