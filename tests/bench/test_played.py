"""Played, not programmed (spec/components/benchmarks.md, REQ-BEN-20): ghost,
maybe, double-tapped and fumbled notes, a voice's chances, and what the
renders, checks and Renoise make of them."""

from __future__ import annotations

import itertools
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from mph.bench import audio, checks, kit, render, sc, score
from mph.bench.score import ScoreError
from mph.renoise import plan as song_plan
from tests.bench.test_render import cfg_for, runner

BASE = """
id = "BM-OWN-00"
bpm = 120
bars = 4
seed = 7
"""


def drums(grid: str, **chances: object) -> score.Score:
    extra = "\n".join(f"{key} = {value!r}".replace("'", '"') for key, value in chances.items())
    text = f'{BASE}\n[voices.hat]\ngrid = "{grid}"\nsound = {{ role = "hat" }}\n{extra}\n'
    return score.load_text(text)


def strikes(found: list[score.Event], voice: str = "hat") -> list[score.Event]:
    return [e for e in found if e.voice == voice]


def with_voice(loaded: score.Score, name: str, **changes: Any) -> score.Score:
    voices = tuple(replace(v, **changes) if v.name == name else v for v in loaded.voices)
    return replace(loaded, voices=voices)


# --- the notation ------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-20")
def test_ghost_maybe_double_and_fumble_symbols_play_as_written() -> None:
    loaded = drums("x g ? d f . . . . . . . . . . .")
    found = strikes(score.events(loaded, chance=False))[:6]
    step = loaded.step_s
    # x, ghost, maybe (it always plays with chance off), a double tap, then a fumble.
    assert [e.velocity for e in found] == [0.8, 0.45, 0.8, 0.8, 0.48, 0.56]
    assert [e.strike for e in found] == [0, 0, 0, 0, 1, 0]
    assert found[4].time_s == pytest.approx(3 * step + step / 2)  # half a step later
    assert found[5].time_s == pytest.approx(4 * step + score.SURE_FUMBLE_MS / 1000)
    assert found[5].fumbled and found[5].offset_s == pytest.approx(0.02)
    assert score.bar_one(loaded, loaded.voice("hat")) == "x g ? d f . . . . . . . . . . ."


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ("drop = 1.5", "drop is a number from 0 to 1"),
        ("nudge_ms = 12", "nudge_ms is a number from 0 to 10"),
        ("double = true", "double is a number from 0 to 1"),
        ('fumble = "often"', "fumble is a number from 0 to 1"),
        ("maybe = -0.1", "maybe is a number from 0 to 1"),
    ],
)
def test_chances_are_checked(extra: str, message: str) -> None:
    text = f'{BASE}\n[voices.hat]\ngrid = "x . . . x . . . x . . . x . . ."\n{extra}\n'
    with pytest.raises(ScoreError, match=message):
        score.load_text(text)


@pytest.mark.req("REQ-BEN-20")
def test_breaks_clips_and_melodic_ghosts_refuse_chance() -> None:
    brk = f"{BASE}\n[voices.brk]\nslices = [1, 2, 3, 4]\ndrop = 0.2\n"
    with pytest.raises(ScoreError, match="a break plays its slices as chopped"):
        score.load_text(brk)
    clip = (
        f"{BASE}\n[voices.vox]\nclips = {{ all = [1, 4] }}\nfumble = 0.1\n"
        f'sound = {{ role = "vocal", hash = "{"a" * 64}", why = "the vocal" }}\n'
    )
    with pytest.raises(ScoreError, match="no notes, velocities, ramp, humanise, chokes"):
        score.load_text(clip)
    ghost = (
        f'{BASE}\n[voices.bass]\nnotes = "C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2 C2"\n'
        'gate = "x g . . x . . . x . . . x . . ."\nsound = { synth = "mph_acid" }\n'
    )
    with pytest.raises(ScoreError, match="a melodic gate has no ghost notes"):
        score.load_text(ghost)
    with pytest.raises(ScoreError, match="chance is true or false"):
        score.load_text(
            f'{BASE}\nchance = "no"\n[voices.hat]\ngrid = "x . . . x . . . x . . . x . . ."\n'
        )


# --- chance that repeats ---------------------------------------------------------------


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-AUD-05")
def test_chance_is_seeded_so_a_take_repeats() -> None:
    loaded = drums("x x x x x x x x x x x x x x x x", drop=0.2, double=0.2, fumble=0.2, nudge_ms=5)
    first, again = score.events(loaded), score.events(loaded)
    assert first == again
    written = strikes(score.events(loaded, chance=False))
    played = strikes(first)
    assert len(written) == 64 and played != written
    assert any(e.strike for e in played) and any(e.fumbled for e in played)
    assert any(e.offset_s < 0 for e in played) and len([e for e in played if not e.strike]) < 64
    other = strikes(score.events(replace(loaded, seed=8)))
    assert other != played  # another seed, another performance


@pytest.mark.req("REQ-BEN-20")
def test_raising_a_chance_only_adds_to_what_it_gave() -> None:
    def missing(share: float) -> set[int]:
        loaded = drums("x x x x x x x x x x x x x x x x", drop=share)
        return set(range(64)) - {e.step for e in strikes(score.events(loaded))}

    def doubled(share: float) -> set[int]:
        loaded = drums("x . x . x . x . x . x . x . x .", double=share)
        return {e.step for e in strikes(score.events(loaded)) if e.strike}

    assert missing(0.1) <= missing(0.3) <= missing(0.6) and missing(0.0) == set()
    assert len(missing(0.6)) > len(missing(0.1))
    assert doubled(0.1) <= doubled(0.5) <= doubled(1.0) and len(doubled(1.0)) == 32


@pytest.mark.req("REQ-BEN-20")
def test_a_maybe_note_plays_in_its_share_of_bars() -> None:
    def plays(share: float) -> int:
        hat = '[voices.hat]\ngrid = "? . . . . . . . . . . . . . . ."'
        text = f"{BASE.replace('bars = 4', 'bars = 64')}\n{hat}\nmaybe = {share}\n"
        return len(strikes(score.events(score.load_text(text))))

    assert plays(0.0) == 0 and plays(1.0) == 64
    assert 20 < plays(0.5) < 44  # about half of 64 bars
    assert plays(0.25) <= plays(0.5)


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-TRK-03")
def test_an_excerpt_plays_what_its_track_plays() -> None:
    track = drums("x x ? x x d x ? x x ? x f x d x", drop=0.15, double=0.1, nudge_ms=4)
    track = replace(track, bars=8)
    part = score.excerpt(track, 3, 6, id="BM-OWN-00")
    shift = 2 * track.bar_s
    whole = [
        (e.step - 32, round(e.time_s - shift, 9), e.velocity, e.strike)
        for e in strikes(score.events(track))
        if 32 <= e.step < 96
    ]
    cut = [(e.step, round(e.time_s, 9), e.velocity, e.strike) for e in strikes(score.events(part))]
    # A note nudged before the excerpt's first beat starts on it: nothing plays earlier.
    assert [(s, max(t, 0.0), v, k) for s, t, v, k in whole] == cut
    assert any(t < 0 for _, t, _, _ in whole)  # this seed nudges the first note early


@pytest.mark.req("REQ-BEN-20")
def test_strikes_keep_their_order_and_their_distance() -> None:
    # Everything at once, fast: every note nudged, fumbled late and double-tapped.
    text = (
        BASE.replace("bpm = 120", "bpm = 174")
        + '\n[voices.hat]\ngrid = "x x x x x x x x x x x x x x x x"\n'
        "drop = 0.0\ndouble = 1.0\nfumble = 1.0\nnudge_ms = 10\n"
    )
    loaded = score.load_text(text)
    played = strikes(score.events(loaded))
    times = [e.time_s for e in played]
    gap = score.gap_s(loaded)
    assert gap == pytest.approx(0.025)  # a 64th note at 174 BPM is shorter
    assert times == sorted(times) and times[0] >= 0
    assert min(b - a for a, b in itertools.pairwise(times)) >= gap - 1e-9
    steps = [e.step for e in played if not e.strike]
    assert steps == list(range(64))  # every note still played, in order
    # A double tap that wouldn't fit before the next note isn't played.
    assert 0 < sum(e.strike for e in played) < 64


@pytest.mark.req("REQ-BEN-20")
def test_chance_off_plays_every_note_in_its_place() -> None:
    loaded = drums("x ? x ? x ? x ? x ? x ? x ? x ?", drop=0.5, fumble=0.5, nudge_ms=8)
    tight = replace(loaded, chance=False)
    found = strikes(score.events(tight))
    assert len(found) == 64 and all(e.offset_s == 0 for e in found)
    assert found == strikes(score.events(loaded, chance=False))
    assert score.rolled(tight, found) == {}


# --- melodic notes ------------------------------------------------------------------------

MELODIC = f"""{BASE}
[voices.bass]
notes = "C2 C2 D2 D2 E2 E2 F2 F2 G2 G2 A2 A2 B2 B2 C3 C3"
gate  = "x - - ? d - x . f - x x ? . x ."
slide = ". . . . . . . . . . S . . . . ."
sound = {{ synth = "mph_acid" }}
"""


@pytest.mark.req("REQ-BEN-20")
def test_a_melodic_voice_takes_maybe_double_and_fumble() -> None:
    loaded = score.load_text(MELODIC)
    found = strikes(score.events(loaded, chance=False), "bass")[:8]
    step = loaded.step_s
    # The held C2, the maybe D2, the D2 struck twice and held on, G2 fumbled 20 ms late.
    assert [(e.step, e.strike) for e in found[:5]] == [(0, 0), (3, 0), (4, 0), (4, 1), (6, 0)]
    first, second = found[2], found[3]
    assert first.length_s == pytest.approx(step / 2) and not first.tie
    assert second.time_s == pytest.approx(4.5 * step)
    assert second.time_s + second.length_s == pytest.approx(6 * step)  # its end is kept
    fumbled = next(e for e in found if e.step == 8)
    assert fumbled.fumbled and fumbled.time_s == pytest.approx(8 * step + 0.02)
    assert fumbled.time_s + fumbled.length_s == pytest.approx(10 * step)  # held to its end
    slid = [e for e in score.events(loaded, chance=False) if e.step in (10, 11)]
    assert slid[0].tie and slid[1].time_s == pytest.approx(11 * step)  # glides in, in place


@pytest.mark.req("REQ-BEN-20")
def test_a_missed_note_unties_the_one_sliding_into_it() -> None:
    loaded = score.load_text(
        MELODIC.replace('gate  = "x - - ? d - x . f - x x', 'gate  = "x - - ? d - x . f - x ?')
    )
    loaded = with_voice(loaded, "bass", maybe=0.0)
    found = strikes(score.events(loaded), "bass")
    assert 11 not in {e.step for e in found}
    assert not next(e for e in found if e.step == 10).tie
    nudged = with_voice(score.load_text(MELODIC), "bass", nudge_ms=10.0)
    for event in strikes(score.events(nudged), "bass"):
        if event.step in (11, 27):  # slid into: no strike of its own to move
            assert event.offset_s == 0


# --- variants -------------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-BEN-07")
def test_variants_change_chances_seed_and_chance() -> None:
    loaded = score.load("BM-DRUM-12")
    played, _ = score.variant_of(loaded, "renoise")
    tight, variant = score.variant_of(loaded, "tight")
    wild, _ = score.variant_of(loaded, "wild")
    assert not tight.chance and not variant.as_scored
    assert wild.voice("chh").drop == 0.25 and wild.voice("rim").double == 0.1
    assert len({played.digest(), tight.digest(), wild.digest()}) == 3
    text = score.source("BM-DRUM-12")
    reseeded = score.load_text(text + '\n[variants.again]\ntitle = "another roll"\nseed = 3\n')
    again, _ = score.variant_of(reseeded, "again")
    assert again.seed == 3 and score.events(again) != score.events(played)
    with pytest.raises(ScoreError, match="chance is true or false"):
        score.load_text(text + '\n[variants.bad]\nchance = "off"\n')
    with pytest.raises(ScoreError, match="drop is a number from 0 to 1"):
        score.load_text(text + "\n[variants.bad.voices.chh]\ndrop = 2\n")


@pytest.mark.req("REQ-BEN-20")
def test_scores_without_chance_keep_their_hash() -> None:
    plain = drums("x . x . x . x . x . x . x . x .")
    spelled = drums("x . x . x . x . x . x . x . x .", drop=0.0, nudge_ms=0, maybe=0.5)
    assert plain.digest() == spelled.digest()
    assert replace(plain, chance=True).digest() == plain.digest()
    assert replace(plain, chance=False).digest() != plain.digest()
    assert drums("x . x . x . x . x . x . x . x .", drop=0.1).digest() != plain.digest()


# --- the report, the checks and the engines ------------------------------------------


@pytest.mark.req("REQ-BEN-20")
def test_the_report_says_what_chance_did() -> None:
    loaded = score.load("BM-DRUM-12")
    found = score.events(loaded)
    rolled = score.rolled(loaded, found)
    assert set(rolled) == {"rim", "chh", "ohh"}  # the kick and clap are locked
    chh = rolled["chh"]
    assert chh["notes"] == 12 * 8
    assert chh["notes"] - chh["missed"] == len([e for e in strikes(found, "chh") if not e.strike])
    assert chh["doubled"] >= 8 and chh["fumbled"] >= 8  # the written d and f, every bar
    assert 0 < chh["nudged_ms"] <= 3.0
    assert rolled["ohh"]["doubled"] == 0 and rolled["ohh"]["missed"] > 0


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-BEN-13")
def test_swing_and_feel_are_measured_where_the_notes_were_written() -> None:
    loaded = drums("x x x x x x x x x x x x x x x x", nudge_ms=8, fumble=0.3, double=0.3)
    loaded = replace(loaded, swing=0.58)
    found = strikes(score.events(loaded))
    heard = [audio.Match(e, 0.0, e.velocity) for e in found]  # heard where chance put them
    assert audio.swing_of(heard, loaded.step_s) == pytest.approx(0.58)
    triplets = drums("x x x x x x x x x x x x", nudge_ms=8, fumble=0.3)
    triplets = replace(triplets, feel=(41.0, 31.0, 28.0))
    matched = [audio.Match(e, 0.0, e.velocity) for e in strikes(score.events(triplets))]
    assert audio.feel_of(matched, triplets.beat_s) == pytest.approx({1: 0.41, 2: 0.72})


@pytest.mark.req("REQ-BEN-20")
def test_humanising_is_judged_strike_by_strike() -> None:
    loaded = drums("d d d d d d d d d d d d d d d d", humanise=0.1, fumble=0.2)
    found = strikes(score.events(loaded))
    heard = {"hat": [audio.Match(e, 0.0, e.velocity) for e in found]}
    [check] = checks.humanise(loaded, heard)
    assert check.passed, check


@pytest.mark.req("REQ-BEN-20")
def test_a_second_strike_is_timed_but_not_levelled() -> None:
    # It starts in the first strike's ring, so it reads louder than scored.
    loaded = drums("d . . . d . . . d . . . d . . .", humanise=0.1)
    found = strikes(score.events(loaded))
    assert {e.strike for e in found} == {0, 1}
    rung = [audio.Match(e, 0.0, e.velocity + (0.3 if e.strike else 0.0)) for e in found]
    assert checks.velocity({"hat": rung}).passed
    [humanised] = checks.humanise(loaded, {"hat": rung})
    assert humanised.passed, humanised
    late = [audio.Match(e, 2.0 if e.strike else 0.0, e.velocity) for e in found]
    assert not checks.timing({"hat": late}).passed
    soft = [audio.Match(e, 0.0, e.velocity - (0.0 if e.strike else 0.3)) for e in found]
    assert not checks.velocity({"hat": soft}).passed


@pytest.mark.req("REQ-BEN-20")
def test_supercollider_chokes_both_strikes_of_a_double_tap(tmp_path: Path) -> None:
    open_hat = (
        '[voices.ohh]\ngrid = "d . . . d . . . d . . . d . . ."\nsound = { role = "hat_open" }'
    )
    closed = '[voices.chh]\ngrid = ". . x . . . x . . . x . . . x ."\nsound = { role = "hat" }'
    text = f'{BASE}\n{open_hat}\n{closed}\nchokes = ["ohh"]\n'
    loaded = score.load_text(text)
    plan = sc.Plan(loaded, kit.choose(loaded, None, tmp_path), 48000, tmp_path / "defs")
    found = score.events(loaded)
    bundles = sc.build(plan, found)
    started = {m.args[1]: b.time_s for b in bundles for m in b.messages if m.address == "/s_new"}
    cut = [m.args[0] for b in bundles for m in b.messages if m.address == "/n_set"]
    ohh = [e for e in found if e.voice == "ohh"]
    assert len(ohh) == 32 and len(cut) == 32  # each closed hat cuts both strikes before it
    assert all(node in started for node in cut)


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-REN-06")
def test_renoise_gives_every_strike_a_line_of_its_own() -> None:
    loaded = score.load("BM-DRUM-12")
    for name in ("renoise", "tight", "wild"):
        take, _ = score.variant_of(loaded, name)
        found = score.events(take)
        lines = song_plan.lpb(take)
        assert lines in (8, 16)
        line_s = song_plan.seconds_per_line(take)
        for voice in take.voices:
            placed = [song_plan.place(e.time_s, line_s)[0] for e in found if e.voice == voice.name]
            assert len(placed) == len(set(placed)), (name, voice.name)
            notes = song_plan.notes(take, found, voice.name)
            assert len([n for n in notes if not n.get("off")]) == len(placed)
    plain = score.load("BM-DRUM-06")
    assert song_plan.lpb(plain) == song_plan.LPB  # a score without chance is as before
    crowded = with_voice(plain, "chh", double=1.0, nudge_ms=10.0)
    assert song_plan.lpb(crowded) == song_plan.CHANCE_LPB


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-BEN-29")
@pytest.mark.req("REQ-BEN-01")
def test_a_played_pattern_renders_and_passes_its_checks(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    for variant in ("supercollider", "tight", "wild"):
        outcome = render.run(
            "BM-DRUM-12",
            cfg,
            runner(),
            None,
            home=tmp_path,
            engine="supercollider",
            variant=variant,
        )
        report = outcome.report
        failed = [m for m in report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
        assert failed == [], (variant, failed)
        names = {m["name"] for m in report["measurements"]}  # type: ignore[attr-defined]
        assert {"swing: chh", "choke: chh cuts ohh (dB left)"} <= names
        assert ("chh" in report["rolled"]) is (variant != "tight")  # type: ignore[operator]
        assert report["syncopation"]["voices"]["kick"] == 0.0  # type: ignore[index]
        variety = report["variety"]
        assert variety["different_bars"] == 1.0  # type: ignore[index]
        played = variety["different_bars_played"]  # type: ignore[index]
        assert (played > 1.0) is (variant != "tight")
    assert np.isfinite(report["syncopation"]["drums"])  # type: ignore[index]
