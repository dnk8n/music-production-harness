"""Fitting parts to their slots and each other (spec/components/briefs.md:
REQ-ASM-09, REQ-ASM-10)."""

from __future__ import annotations

import pytest

from mph.brief import fit
from tests.brief import samples
from tests.brief.samples import EIGHTHS, FOUR, OFFBEATS, SIXTEENTHS, grid, line, registry_of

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


# --- knobs -------------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
def test_a_knob_sets_a_voices_field_or_its_synths_parameter() -> None:
    voice = {"grid": FOUR, "sound": {"synth": "mph_kick"}, "params": {"decay": 0.3, "tune": 50}}
    turned, lost = fit.with_knobs(voice, {"gain_db": -3, "decay": 0.5})
    assert turned == {**voice, "gain_db": -3, "params": {"decay": 0.5, "tune": 50}}
    assert lost == [] and voice["params"] == {"decay": 0.3, "tune": 50}  # the part stays as it was
    sampled = {"grid": FOUR, "sound": {"role": "kick"}}
    assert fit.with_knobs(sampled, {"decay": 0.5, "drop": 0.1}) == (
        {**sampled, "drop": 0.1},
        ["decay"],
    )


@pytest.mark.req("REQ-ASM-09")
def test_the_briefs_knobs_go_into_the_voice_everywhere_or_in_one_section() -> None:
    found = samples.assembled(
        registry_of(*samples.groove()),
        form=["groove 16", "drop 16"],
        knobs={"bass": {"cutoff": 300, "gain_db": -2}, "drop": {"bass": {"cutoff": 900}}},
    )
    voices = found.track["voices"]
    assert voices["bass"]["params"]["cutoff"] == 300
    assert voices["bass_drop"]["params"]["cutoff"] == 900
    assert voices["bass"]["gain_db"] == voices["bass_drop"]["gain_db"] == -2
    assert "cutoff at 900" in " ".join(
        next(v for v in found.voices if v.name == "bass_drop").fitted
    )
