"""Fitting parts to their slots and each other (spec/components/briefs.md:
REQ-ASM-09, REQ-ASM-10)."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pytest

from mph.brief import fit
from tests.brief import samples
from tests.brief.samples import (
    EIGHTHS,
    FOUR,
    OFFBEATS,
    SIXTEENTHS,
    grid,
    groove,
    line,
    part,
    registry_of,
    sound,
)

LAST = "x . . x . . x . . x . . x . x ."  # a figure that turns round at its bar's end


# --- bars --------------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
def test_a_pattern_of_several_bars_turns_to_start_with_its_section() -> None:
    body = {"grid": f"{FOUR} | {EIGHTHS} | {OFFBEATS} | {LAST}", "drop": 0.1}
    assert fit.repeats_every(body) == 4
    turned = fit.rotated(body, 1)
    assert turned == {"grid": f"{LAST} | {FOUR} | {EIGHTHS} | {OFFBEATS}", "drop": 0.1}
    assert fit.rotated(body, 4) == body and fit.rotated(body, 0) == body
    line_ = {"notes": "A1 B1 | C2 D2", "gate": "x . | x x"}
    assert fit.rotated(line_, 1) == {"notes": "C2 D2 | A1 B1", "gate": "x x | x ."}


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.req("REQ-BEN-27")
def test_a_breaks_pattern_plays_on_the_pieces_its_recording_is_cut_to() -> None:
    """A number past the last is the same eighth of the bar, or goes round."""
    chop = {
        "chop": "1 . 9 . | 3 . 14 16",
        "pitch": "+2 . . . | . . -5 .",
        "roll": "2 . . . | . . . .",
    }
    assert fit.in_pieces(chop, 16) == chop
    assert fit.in_pieces(chop, 13) == {**chop, "chop": "1 . 9 . | 3 . 6 8"}
    assert fit.in_pieces(chop, 8) == {**chop, "chop": "1 . 1 . | 3 . 6 8"}
    assert fit.in_pieces(chop, 5) == {**chop, "chop": "1 . 1 . | 3 . 1 3"}
    assert fit.in_pieces({"slices": [1, 11, 7]}, 8) == {"slices": [1, 3, 7]}


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.req("REQ-ASM-01")
def test_an_assembled_breaks_numbers_fit_its_recording() -> None:
    """The one cut to pieces of its own plays on those, and mph's own as it was written."""
    chop = f"1 . . . 3 . . . 9 . . . 11 . . . | {'12 . . . ' * 4}".strip()
    pattern = part("pattern", "break", "cut", {"chop": chop})
    cuts = [[n * 0.2, n * 0.2 + 0.19] for n in range(10)]
    cut = {"role": "break", "hash": "ab" * 32, "why": "a break", "cuts": cuts}
    recorded = replace(sound("break", "cut"), body={"sound": cut})
    for played, said, rows in (
        (recorded, "on the 10 pieces its recording is cut to", ["1", "3", "9", "3", "4", "4"]),
        (sound("break", "own", "mph_break"), "", ["1", "3", "9", "11", "12", "12"]),
    ):
        found = samples.assembled(
            registry_of(pattern, played), form=["groove 16: break"], sounds="library"
        ).voices[0]
        assert [s for s in found.table["chop"].split() if s.isdigit()][:6] == rows
        assert (said in found.fitted) is bool(said)


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.req("REQ-MIX-07")
def test_what_a_pattern_throws_turns_with_it() -> None:
    body = {"grid": FOUR, "throws": {"echo": f"{FOUR} | {LAST}", "hall": FOUR}}
    assert fit.repeats_every(body) == 2  # one bar of notes, but its throws take two
    turned = fit.rotated(body, 1)
    assert turned == {"grid": FOUR, "throws": {"echo": f"{LAST} | {FOUR}", "hall": FOUR}}
    assert body["throws"] == {"echo": f"{FOUR} | {LAST}", "hall": FOUR}  # the part is as it was


@pytest.mark.req("REQ-ASM-09")
def test_a_pulse_and_phrases_start_where_they_are_cued() -> None:
    for body in ({"pulse": 3}, {"phrases": {"call": {"notes": "A1 | B1", "gate": "x | x"}}}):
        assert fit.repeats_every(body) == 1
        assert fit.rotated(body, 1) == body


@pytest.mark.req("REQ-ASM-09")
def test_a_section_partway_through_a_repeat_has_its_own_turned_voice() -> None:
    parts = [
        *(p for p in samples.groove() if p.role != "bass"),
        grid("kick", "fill", f"{FOUR} | {FOUR} | {FOUR} | {LAST}", stars=5),
    ]
    only = [p for p in parts if p.id != "pattern/kick/four"]
    found = samples.assembled(registry_of(*only), form=["intro 6: kick", "groove 16: kick clap"])
    kicks = {v.name: v for v in found.voices if v.role == "kick"}
    assert set(kicks) == {"kick", "kick_groove"}
    assert [found.sections[n].name for n in kicks["kick_groove"].sections] == ["groove"]
    # bar 7 is the third bar of the repeat that starts at bar 5, and it plays the first
    assert kicks["kick_groove"].table["grid"] == f"{FOUR} | {LAST} | {FOUR} | {FOUR}"
    assert "turned by 2 bars" in " ".join(kicks["kick_groove"].fitted)
    assert [s["play"] for s in found.track["sections"]] == [["kick"], ["kick_groove", "clap"]]


# --- sounds that last a set time ------------------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
def test_the_time_between_two_strokes_goes_round_the_patterns_end() -> None:
    silent = " ".join(["."] * 16)
    assert fit.between_strokes({"grid": f"X{silent[1:]} | {silent}"}) == 2  # bars
    assert fit.between_strokes({"grid": f"X{silent[1:]} | {FOUR}"}) == 0.25
    assert fit.between_strokes({"grid": f". . . x{silent[7:]} | x{silent[1:]}"}) == 13 / 16
    assert fit.between_strokes({"grid": samples.TRIPLETS}) == pytest.approx(1 / 12)
    assert fit.between_strokes({"pulse": 8}) == 0.5
    assert fit.between_strokes({"grid": silent}) == fit.between_strokes({}) == math.inf


@pytest.mark.req("REQ-ASM-09")
def test_rain_is_gone_when_its_pattern_strikes_it_again() -> None:
    """Rain of 30 seconds, made for 16 bars, under a pattern of 8 at 125 bpm."""
    silent = " ".join(["."] * 16)
    air = grid("place", "eight", " | ".join([f"X{silent[1:]}", *[silent] * 7]), bpm=125.0)
    rain = sound("place", "rain", "mph_weather", body={"params": {"length": 30}}, bpm=125.0)
    asked: dict[str, Any] = {"form": ["groove 32: kick place"], "bpm": 125}
    parts = samples.groove()
    found = samples.assembled(registry_of(*parts, air, rain), **asked)
    place = next(v for v in found.voices if v.role == "place")
    assert place.table["params"] == {"length": 15.3}  # eight bars are 15.36 seconds
    assert "15.3 seconds long, to be gone when it is struck again" in place.fitted
    assert rain.body["params"] == {"length": 30}  # the part is as it was
    short = replace(rain, body={**rain.body, "params": {"length": 12}})
    for own, lasts in ((short, {"length": 12}), (sound("place", "air", "mph_weather"), {})):
        kept = samples.assembled(registry_of(*parts, air, own), **asked)
        assert next(v for v in kept.voices if v.role == "place").table.get("params", {}) == lasts
    turned = samples.assembled(
        registry_of(*parts, air, rain), **asked, knobs={"place": {"length": 20}}
    )  # what the brief asks for goes in last
    assert next(v for v in turned.voices if v.role == "place").table["params"]["length"] == 20


# --- swing -------------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
def test_a_straight_kick_doesnt_pull_a_swung_hat_straight() -> None:
    kick, hat = ({"grid": FOUR}, 0.5), ({"grid": SIXTEENTHS}, 0.58)
    bass = ({"notes": "A1 A1 A1 A1", "gate": "x x x x"}, 0.54)  # four steps: no bar's
    assert fit.swing([kick]) == 0.5
    assert fit.swing([kick, hat]) == 0.58
    assert fit.swing([kick, hat, bass]) == 0.58
    shaker = ({"grid": ". x . . . x . . . x . . . x . ."}, None)  # its take was straight
    assert fit.swing([hat, shaker]) == pytest.approx((8 * 0.58 + 4 * 0.5) / 12, abs=0.001)


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.req("REQ-ASM-12")
def test_a_bass_line_swings_the_track_by_the_notes_it_plays_here() -> None:
    """Its rolling sixteenths swung it before; in a rim's offbeats it has none left."""
    parts = [p for p in samples.groove() if p.role != "bass" or p.kind != "pattern"]
    notes, gate = " ".join(["A1"] * 16), " ".join(["x"] * 16)
    bass, offs = line("bass", "rolling", notes, gate, swing=0.58), grid("rim", "offs", OFFBEATS)
    found = registry_of(*parts, bass, offs)
    pinned = samples.assembled(found, form=["groove 16"], parts={"bass": bass.id})
    assert (pinned.swing, samples.assembled(found, form=["groove 16"]).swing) == (0.58, 0.5)


@pytest.mark.req("REQ-ASM-09")
def test_a_pattern_nobody_played_swings_with_the_others_and_a_brief_can_say_how_much() -> None:
    played = [replace(p, swing=0.56) if p.id == "pattern/bass/rolling" else p for p in groove()]
    shaker = replace(grid("shaker", "made", SIXTEENTHS), sources=(), made="by hand")
    form = ["groove 16: kick bass shaker"]
    asked = {"form": form, "parts": {"bass": "pattern/bass/rolling"}}
    assert samples.assembled(registry_of(*played, shaker), **asked).swing == 0.56
    own = registry_of(*played, replace(shaker, swing=0.5))
    assert 0.5 < samples.assembled(own, **asked).swing < 0.56  # it says it plays straight
    assert samples.assembled(own, **asked, swing=0.6).track["swing"] == 0.6


@pytest.mark.req("REQ-ASM-09")
def test_notes_are_counted_where_swing_moves_them() -> None:
    assert fit.offbeats({"grid": FOUR}) == 0
    assert fit.offbeats({"grid": SIXTEENTHS}) == 8
    assert fit.offbeats({"grid": f"{SIXTEENTHS} | {FOUR}"}) == 4  # a bar, on average
    assert fit.offbeats({"pulse": 3}) == pytest.approx(2.67, abs=0.1)  # every other third
    assert fit.offbeats({"slices": [1, 2, 3]}) == 0
    assert fit.offbeats({"grid": samples.TRIPLETS}) == 0  # a triplet grid doesn't swing


# --- one pair of hands (REQ-ASM-10) ------------------------------------------------------


@pytest.mark.req("REQ-ASM-10")
def test_a_closed_hat_rests_where_the_open_hat_plays() -> None:
    hat = {"grid": SIXTEENTHS, "nudge_ms": 3.0}
    alone = fit.clear_of(hat, [{"grid": OFFBEATS}])
    assert alone["grid"] == "x x . x x x . x x x . x x x . x" and alone["nudge_ms"] == 3.0
    # an open hat every second bar: the closed hat's grid grows to two bars to miss it
    every_other = fit.clear_of(hat, [{"grid": f"{'. ' * 15}. | {'. ' * 14}o ."}])
    assert every_other["grid"] == f"{SIXTEENTHS} | {'x ' * 14}. x"
    assert fit.clear_of({"grid": FOUR}, [{"grid": OFFBEATS}]) == {"grid": FOUR}
    assert fit.clear_of(hat, []) == hat and fit.clear_of({"pulse": 2}, [hat]) == {"pulse": 2}
