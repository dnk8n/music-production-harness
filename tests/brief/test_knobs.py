"""Where a brief's knobs go (spec/components/briefs.md: REQ-PRT-04, REQ-ASM-13)."""

from __future__ import annotations

from typing import Any

import pytest

from mph.brief import knobs, written
from mph.brief.assembly import Assembly
from mph.brief.turns import Knob, Turns
from tests.brief import samples
from tests.brief.samples import FOUR, SIXTEENTHS, grid, line, registry_of, sound

EIGHT = (1, 8)  # bars
FORM = ["low 8: kick bass", "rise 8: kick bass", "high 8: kick bass"]
HASH = "ab" * 32
MOVES = {"pan": [[1, -0.4], [32, 0.5]]}  # over a track of its own


def set_to(**asked: Knob) -> Turns:
    return Turns(((*EIGHT, asked),))


def on(table: dict[str, Any], role: str = "kick", **asked: Knob) -> knobs.Set:
    return knobs.on_voice(table, role, set_to(**asked))


def wet() -> dict[str, Any]:
    """A mix with an echo for the bass, into a room, and a strip for each."""
    return {
        "voices": {
            "kick": {"mix": {"highpass": 28}},
            "bass": {"mix": {"level": -2, "send": {"echo": -12}}, "automate": MOVES},
        },
        "sends": {
            "echo": {"kind": "delay", "beats": 0.75, "feedback": 0.4, "send": {"room": -12}},
            "room": {"kind": "reverb", "decay_s": 0.9},
        },
        "master": {"highpass": 25},
    }


def track(**fields: Any) -> Assembly:
    parts = [p for p in samples.groove() if p.kind != "mix"]
    mix = samples.part("mix", "house", "wet", wet(), tags=("production",))
    return samples.assembled(registry_of(*parts, mix), **{"form": FORM, **fields})


# --- a voice's own (REQ-PRT-04) ----------------------------------------------------------


@pytest.mark.req("REQ-PRT-04")
def test_a_knob_that_holds_sets_a_voices_field_or_its_synths_control() -> None:
    voice = {"grid": FOUR, "sound": {"synth": "mph_kick"}, "params": {"decay": 0.3, "tune": 50}}
    found = on(voice, gain_db=-3.0, decay=0.5)
    assert found.table == {**voice, "gain_db": -3, "params": {"decay": 0.5, "tune": 50}}
    assert found.left == [] and found.said == ["gain_db at -3", "decay at 0.5"]
    assert voice["params"] == {"decay": 0.3, "tune": 50}  # the part stays as it was
    lost = on(voice, wobble=3.0, highpass=200.0)
    assert lost.table == voice and lost.left == ["wobble", "highpass"]  # a strip's, or nothing's


@pytest.mark.req("REQ-PRT-04")
def test_a_sound_picked_later_has_its_players_knobs() -> None:
    """A role's own synth plays until a recording does, so its controls count."""
    auto = {"grid": FOUR, "sound": {"role": "kick"}}
    assert on(auto, decay=0.5, drop=0.1).table == {**auto, "drop": 0.1, "params": {"decay": 0.5}}
    note = {"notes": "C5 C5", "gate": "x x", "sound": {"hash": HASH, "root": "C5", "why": "it"}}
    assert on(note, "kalimba", release=0.3, loop=1.0).table["params"] == {"release": 0.3, "loop": 1}
    word = {"grid": FOUR, "sound": {"hash": HASH, "why": "it"}}
    held = on(word, "vocal", rate=2.0, vowel=1.0)
    assert held.left == ["vowel"]  # nor a singer's
    assert held.table == {**word, "knobs": {"rate": [[1, 2]]}} and held.said == ["rate at 2"]
    chopped = {"slices": [1, 2], "sound": {"role": "break"}}
    assert on(chopped, "break", decay=0.3).left == ["decay"]
    odd = {"grid": FOUR, "sound": {"synth": "mph_nothing"}}
    assert on(odd, decay=0.3).left == ["decay"]
    assert on(auto, amp=2.0, seed=4.0).left == ["amp", "seed"]  # mph's own, on every hit
    bell = {"grid": FOUR, "sound": {"synth": "mph_bell"}}
    assert on(bell, "bell", freq=600.0).table["params"] == {"freq": 600}  # a bell plays no notes
    line = {"notes": "C2", "gate": "x", "sound": {"synth": "mph_acid"}}
    assert on(line, "acid", freq=600.0).left == ["freq"]


@pytest.mark.req("REQ-ASM-13")
def test_a_knob_that_turns_is_a_lane_of_the_voices() -> None:
    acid = {"notes": "C2", "gate": "x", "sound": {"synth": "mph_acid"}, "params": {"cutoff": 400}}
    rise = ((1, 300.0), (9, 900.0))
    found = on(acid, "bass", cutoff=rise, resonance=0.5)
    assert found.table["knobs"] == {"cutoff": [[1, 300], [9, 900]]}
    assert found.table["params"] == {"cutoff": 400, "resonance": 0.5}
    assert found.said == ["cutoff turning from 300 to 900", "resonance at 0.5"]
    # What only a voice's own field can do has no lane, but a recording's length has.
    level = ((1, -3.0), (9, 0.0))
    assert on(acid, "bass", gain_db=level).left == ["gain_db"]
    word = {"grid": FOUR, "seconds": 0.3, "sound": {"hash": HASH, "why": "it"}}
    shorter = on(word, "chop", seconds=((1, 0.3), (9, 0.05)))
    assert shorter.table["knobs"] == {"dur": [[1, 0.3], [9, 0.05]]}
    assert "seconds" not in shorter.table and shorter.left == []


# --- a role over the track (REQ-ASM-13) --------------------------------------------------


@pytest.mark.req("REQ-PRT-04")
@pytest.mark.req("REQ-ASM-13")
def test_a_knob_that_only_holds_gives_its_section_a_voice_of_its_own() -> None:
    found = track(knobs={"bass": {"cutoff": 300, "gain_db": -2}, "high": {"bass": {"cutoff": 900}}})
    voices = found.track["voices"]
    assert set(voices) == {"kick", "bass", "bass_high"}
    assert voices["bass"]["params"]["cutoff"] == 300
    assert voices["bass_high"]["params"]["cutoff"] == 900
    assert voices["bass"]["gain_db"] == voices["bass_high"]["gain_db"] == -2
    high = next(v for v in found.voices if v.name == "bass_high")
    assert "the brief's knobs: cutoff at 900, gain_db at -2" in " ".join(high.fitted)


@pytest.mark.req("REQ-ASM-13")
def test_a_role_whose_knob_turns_anywhere_plays_one_voice_through_its_sections() -> None:
    """A second voice would start its note afresh where the first one's ends."""
    turned = {"rise": {"bass": {"cutoff": [300, 900]}}, "high": {"bass": {"cutoff": 700}}}
    found = track(knobs={"bass": {"cutoff": 250, "decay": 0.2}, **turned})
    voices = found.track["voices"]
    assert set(voices) == {"kick", "bass"}
    assert voices["bass"]["knobs"] == {
        "cutoff": [[1, 250], [9, 250], [9, 300], [17, 900], [17, 700], [25, 700]]
    }
    assert voices["bass"]["params"]["decay"] == 0.2
    said = " ".join(next(v for v in found.voices if v.name == "bass").fitted)
    assert "the brief's knobs: cutoff turning between 250 and 900, decay at 0.2" in said
    assert found.gaps == ()


@pytest.mark.req("REQ-ASM-13")
def test_a_whole_tracks_turn_is_heard_section_by_section() -> None:
    """Two values for a role are its track's first bar and its end: evenly for a time,
    and in octaves for a frequency, as a score's knobs turn (REQ-MIX-03)."""
    whole = {"decay": [0.1, 0.7], "cutoff": [100, 6400]}
    found = track(knobs={"bass": whole, "rise": {"bass": {"decay": 1, "cutoff": 50}}})
    assert found.track["voices"]["bass"]["knobs"] == {
        "decay": [[1, 0.1], [9, 0.3], [9, 1], [17, 1], [17, 0.5], [25, 0.7]],
        "cutoff": [[1, 100], [9, 400], [9, 50], [17, 50], [17, 1600], [25, 6400]],
    }


# --- its strip, the sends and the master (REQ-ASM-13) ------------------------------------


@pytest.mark.req("REQ-ASM-13")
def test_a_knob_of_no_synths_is_its_strips_or_how_much_it_sends() -> None:
    asked = {"bass": {"highpass": 60, "level": [-2, 1], "echo": [[1, -20], [9, -6]], "room": -14}}
    bass = track(knobs=asked).track["voices"]["bass"]
    sent = {"echo": -6, "room": -14}
    # What the mix moves in its own track is held in this one (REQ-ASM-11).
    assert bass["mix"] == {"level": -2, "pan": -0.4, "highpass": 60, "send": sent}
    assert bass["automate"] == {
        "level": [[1, -2], [9, -1], [17, 0], [25, 1]],  # a point where each section starts
        "echo": [[1, -20], [9, -6], [25, -6]],
    }
    found = track(knobs=asked)
    said = " ".join(next(v for v in found.voices if v.name == "bass").fitted)
    assert "its strip as the brief turns it: echo turning from -20 to -6, highpass at 60" in said


@pytest.mark.req("REQ-ASM-13")
@pytest.mark.req("REQ-MIX-06")
def test_a_send_has_its_effects_settings_and_its_returns_strip() -> None:
    asked = {
        "echo": {"feedback": 0.5, "lowpass": 2000},
        "rise": {"echo": {"feedback": [0.5, 0.9], "level": [-6, 0]}},
        "high": {"master": {"highpass": [[1, 400], [8, 25]]}},
    }
    found = track(knobs=asked)
    echo = found.track["sends"]["echo"]
    assert (echo["kind"], echo["beats"], echo["lowpass"]) == ("delay", 0.75, 2000)
    assert echo["automate"] == {
        "feedback": [[1, 0.5], [9, 0.5], [17, 0.9], [17, 0.5], [25, 0.5]],
        "level": [[1, 0], [9, 0], [9, -6], [17, 0], [25, 0]],
    }
    assert echo["send"] == {"room": -12}  # as the mix has it
    assert found.track["master"]["automate"] == {
        "highpass": [[1, 25], [17, 25], [17, 400], [24, 25], [25, 25]]
    }
    said = " ".join(written.track_text(found).replace("#", " ").split())
    assert "echo's feedback turning between 0.5 and 0.9" in said
    assert "the master's highpass turning between 25 and 400" in said
    assert found.gaps == ()


@pytest.mark.req("REQ-ASM-13")
@pytest.mark.req("REQ-MST-10")
def test_the_masters_stages_hold_what_the_brief_says_and_never_turn() -> None:
    found = track(knobs={"master": {"warmth": 3, "level": [0, 1]}, "high.master": {"glue": 4}})
    master = found.track["master"]
    assert (master["warmth"], master["glue"], master["clipper"]) == (3.0, 2.0, 2.0)
    assert set(master["automate"]) == {"level"}
    assert any("the master's warmth at 3" in said for said in found.mix_fitted)
    assert [g.what for g in found.gaps] == ["the master's glue only holds"]


@pytest.mark.req("REQ-ASM-13")
@pytest.mark.req("REQ-ASM-05")
def test_a_knob_nothing_has_or_that_cant_turn_is_a_gap() -> None:
    asked = {
        "bass": {"wobble": 1, "nowhere": -6, "gain_db": [-6, 0]},
        "echo": {"decay_s": 3},
        "room": {"damping": [2000, 6000]},
        "master": {"pan": 0.5, "send": 2},
        "drop": {"echo": {"feedback": 0.9}},
        "hats": {"level": -3},
    }
    assert {(g.what, g.fill) for g in track(knobs=asked).gaps} == {
        ("bass has no knob wobble", "unused"),
        ("bass has no knob nowhere", "unused"),
        ("bass's gain_db only holds", "unused"),
        ("the send echo has no knob decay_s", "unused"),
        ("the send room's damping only holds", "unused"),
        ("the master has no knob pan", "unused"),
        ("the master has no knob send", "unused"),
        ("the brief turns drop.echo, but no section is called drop", "unused"),
        ("the brief sets hats, but no section plays hats", "unused"),
    }


@pytest.mark.req("REQ-ASM-13")
def test_a_recordings_and_a_singers_knobs_turn_too() -> None:
    word = {"hash": HASH, "why": "it", "role": "vocal", "from": "freesound 7"}
    parts = registry_of(
        *samples.groove(),
        grid("chop", "stutter", SIXTEENTHS),
        samples.part(
            "sound", "chop", "word", {"sound": word, "seconds": 0.3}, licence="cc0", credit="x"
        ),
        line("choir", "ah", "C4 " + "- " * 14 + "-", "x " + "- " * 14 + "."),
        sound("choir", "ah", "mph_singer", pitched=True),
    )
    found = samples.assembled(
        parts,
        form=["a 8: kick chop choir"],
        sounds="free",
        knobs={"chop": {"seconds": [0.3, 0.05]}, "choir": {"vowel": [0, 2]}},
    )
    voices = found.track["voices"]
    assert voices["chop"]["knobs"] == {"dur": [[1, 0.3], [9, 0.05]]}
    assert voices["choir"]["knobs"] == {"vowel": [[1, 0], [9, 2]]} and found.gaps == ()
