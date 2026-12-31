"""A mix that moves with any track's sections (spec/components/briefs.md, REQ-ASM-15)."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Any

import pytest

from mph.bench.mix import Lane, lane
from mph.brief import follow
from mph.brief.follow import Moves, moved, sounding
from mph.brief.forms import Section, of_part, written
from mph.parts import registry
from mph.parts.registry import PRODUCTION, Part, Registry
from tests.brief import samples
from tests.brief.samples import registry_of

Lanes = list[list[float]]
OWN: dict[str, Any] = {  # the mix's own track: 48 bars
    "sections": [
        {"name": "Intro", "bars": [1, 8], "play": ["kick"]},
        {"name": "Groove", "bars": [9, 24], "play": ["kick", "clap", "bass"]},
        {"name": "Break", "bars": [25, 32], "play": ["bass", "pad"]},
        {"name": "Peak", "bars": [33, 40], "play": ["kick", "clap", "bass", "pad"]},
        {"name": "Outro", "bars": [41, 48], "play": ["kick", "bass"]},
    ]
}
FORM = samples.part("form", "house", "long", OWN, take="track")
OTHER = [  # another track's
    "start 16: kick",
    "beat 32: kick clap bass",
    "rest 16: pad bass",
    "drop 16: kick clap chh bass pad",
    "end 8: kick",
]


def mix(body: dict[str, Any], /, **fields: Any) -> Part:
    own = {"take": "track", "tags": (PRODUCTION,), "bars": 48, **fields}
    return samples.part("mix", "house", "track", body, **own)


def moves(form: list[str], *known: Part, of: Part | None = None) -> Moves:
    made = mix({}) if of is None else of
    return Moves.of(made, None, written(form), registry_of(made, *(known or (FORM,))))


def over(*points: Sequence[float], old: int, new: int) -> list[list[float]]:
    """A lane over a section of ``old`` bars from bar 1, played over ``new`` from bar 101."""
    laid = tuple((float(bar), float(value)) for bar, value in points)
    found = moved(laid, Section("", 1, old, ()), Section("", 101, 100 + new, ()))
    assert not isinstance(found, float)
    return [[bar - 100, value] for bar, value in found]


# --- which section a section moves as ----------------------------------------------------


@pytest.mark.req("REQ-ASM-15")
def test_a_section_moves_as_the_one_most_like_it() -> None:
    found = moves(OTHER)
    named = [found.own[found.model(n)].name for n in range(len(found.here))]
    assert named == ["Intro", "Groove", "Break", "Peak", "Outro"]
    assert found.said(["bass's level"]) == (
        "each section moves as the one most like it in form/house/long: start as Intro (1-8), "
        "beat as Groove (9-24), rest as Break (25-32), drop as Peak (33-40), end as Outro (41-48)"
    )
    # a break on the drums carries a beat as a kick does
    broken = moves(["a 16: break bass", "b 16: pad bass"])
    assert [broken.own[broken.model(n)].name for n in range(2)] == ["Groove", "Break"]


@pytest.mark.req("REQ-ASM-15")
def test_a_voice_moves_as_a_section_its_role_was_heard_in() -> None:
    found = moves(["breath 8: clap", "groove 16: kick clap bass"])
    assert found.own[found.model(0)].name == "Break"  # no beat, and little plays
    assert found.heard_in("clap", {}) == (1, 3)
    assert found.own[found.model(0, found.heard_in("clap", {}))].name == "Groove"
    # its level was silent all through the peak, so it wasn't heard there
    hushed = {"level": [[1, 0], [33, 0], [33, -90], [41, -90], [41, 0]]}
    assert found.heard_in("clap", hushed) == (1,)
    assert found.heard_in("clap", {"level": [[1, -90]]}) == (1, 3)  # nor anywhere: as it plays
    assert found.heard_in("vox", {}) == (0, 1, 2, 3, 4)  # it wasn't in that track


@pytest.mark.req("REQ-ASM-15")
def test_a_mix_is_read_by_the_form_it_shares_a_take_with_or_names() -> None:
    other = samples.part("form", "house", "other", {"sections": OWN["sections"][:2]})
    made = mix({})
    assert follow.form_of(made, registry_of(other, FORM)) == FORM
    assert follow.form_of(made, registry_of(other)) is None
    named = mix({}, take="", form="form/house/other")
    assert follow.form_of(named, registry_of(other, FORM)) == other
    assert follow.form_of(mix({}, form="form/house/gone"), registry_of(FORM)) is None


@pytest.mark.req("REQ-ASM-15")
def test_its_own_form_made_longer_moves_section_by_section() -> None:
    made = mix({})
    longer = Moves.of(
        made, FORM, written(["a 8: kick", "b 40: clap", *["c 8: kick"] * 3]), registry_of(FORM)
    )
    assert [longer.model(n) for n in range(5)] == [0, 1, 2, 3, 4]  # whatever is in them
    assert not longer.as_written
    assert Moves.of(made, FORM, of_part(FORM), registry_of(FORM)).as_written


# --- what it does there ------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-15")
def test_a_section_of_the_same_length_moves_bar_for_bar() -> None:
    points: Lanes = [[1, 200], [3.25, 900], [5, 900], [5, 300], [9, 1200]]
    assert over(*points, old=8, new=8) == points
    assert moved(5.0, Section("", 1, 8, ()), Section("", 1, 99, ())) == 5.0


@pytest.mark.req("REQ-ASM-15")
def test_a_throw_and_a_breath_keep_their_length_and_their_place() -> None:
    throw: Lanes = [[1, -90], [5.5, -90], [5.5, 0], [6, 0], [6, -90], [9, -90]]
    assert over(*throw, old=8, new=16) == [
        *([1, -90], [9.5, -90], [9.5, 0], [10, 0], [10, -90], [17, -90])
    ]
    breath: Lanes = [[1, 0], [16.5, 0], [16.5, -90], [17, -90]]  # half a bar before what follows
    for new in (4, 8, 24, 32):
        end = new + 0.5
        assert over(*breath, old=16, new=new) == [[1, 0], [end, 0], [end, -90], [new + 1, -90]]
    late: Lanes = [
        [1, -4],
        [1.25, -4],
        [1.25, -90],
        [9, -90],
    ]  # an echo that rings into its section
    assert over(*late, old=8, new=32) == [*late[:3], [33, -90]]


@pytest.mark.req("REQ-ASM-15")
def test_a_long_turn_stretches_with_its_section_onto_lines_of_four_bars() -> None:
    rise: Lanes = [[1, 300], [9, 700], [17, 2000]]
    assert over(*rise, old=16, new=32) == [[1, 300], [17, 700], [33, 2000]]
    assert over(*rise, old=16, new=8) == [[1, 300], [5, 700], [9, 2000]]
    # 4 of 12 bars is a third of the way, which is no line in 16: the nearest is
    third: Lanes = [[1, 300], [5, 700], [13, 2000]]
    assert over(*third, old=12, new=16) == [[1, 300], [5, 700], [17, 2000]]
    # where four bars would put two points on one line, two or one keep them apart
    steps: Lanes = [[1, 1], [5, 2], [9, 3], [13, 4], [17, 5]]
    assert over(*steps, old=16, new=12) == [[1, 1], [5, 2], [7, 3], [11, 4], [13, 5]]
    assert over(*steps, old=16, new=4) == [[1, 1], [2, 2], [3, 3], [4, 4], [5, 5]]
    off: Lanes = [[1, 1], [3.5, 2], [9, 3]]  # its points keep their places in the bar
    assert over(*off, old=8, new=16) == [[1, 1], [5.5, 2], [17, 3]]


@pytest.mark.req("REQ-ASM-15")
def test_whatever_the_lengths_a_lane_is_one_a_score_can_play() -> None:
    busy: Lanes = [
        [1, 1],
        [1.5, 2],
        [2.5, 3],
        [4, 4],
        [4, 1],
        [4.25, 1],
        [7, 5],
        [15.5, 5],
        [15.5, 0],
    ]
    for old, new in itertools.product((16, 20, 48), range(1, 40)):
        points = over(*busy, [old + 1, 0], old=old, new=new)
        assert points[0] == [1, 1] and 1 <= points[-1][0] <= new + 1, (old, new)
        assert sorted(p[0] for p in points) == [p[0] for p in points], (old, new)
    spans = moves(OTHER).over(Lane("level", tuple((b + 0.0, v) for b, v in busy)), range(5))
    assert not isinstance(spans, float)
    assert lane("level", [list(p) for p in spans], "it").points == spans


@pytest.mark.req("REQ-ASM-15")
def test_a_level_keeps_its_fades_and_short_rests_but_not_its_long_silences() -> None:
    """When a part comes in is the form's to say."""
    enters = ((1.0, -90.0), (9.0, -90.0), (9.0, 2.0), (17.0, 2.0))
    assert sounding(enters) == ((1, 2), (9, 2), (9, 2), (17, 2))
    leaves = ((1.0, -1.0), (7.0, -6.0), (9.0, -90.0), (17.0, -90.0))
    assert sounding(leaves) == ((1, -1), (7, -6), (9, -6), (17, -6))
    fade = ((1.0, 0.0), (9.0, -90.0))
    breath = ((1.0, 0.0), (8.5, 0.0), (8.5, -90.0), (9.0, -90.0))
    assert sounding(fade) == fade and sounding(breath) == breath
    assert sounding(-3.0) == -3.0
    assert sounding(-90.0) is None and sounding(((1.0, -90.0), (9.0, -120.0))) is None
    # a voice that comes in halfway through a section there plays all of one here
    level = Lane("level", ((9.0, -90.0), (17.0, -90.0), (17.0, 3.0)))
    found = moves(OTHER)
    assert found.over(level, [1], found.heard_in("bass", {})) == 3.0
    assert found.over(level, [1]) != 3.0  # a send's return may be silent, and the master


# --- a whole track -----------------------------------------------------------------------

HALL = {"kind": "reverb", "decay_s": 3.2}
MOVES: dict[str, Any] = {
    "voices": {
        "bass": {
            "mix": {"lowpass": 400, "send": {"hall": -30}},
            "automate": {
                "lowpass": [[1, 400], [9, 400], [25, 1000], [33, 1000], [33, 3000]],
                "hall": [[1, -30], [32.5, -30], [32.5, -6], [33, -6], [33, -30]],
            },
            "synth": "mph_bass",
            "knobs": {"cutoff": [[1, 200], [9, 200], [25, 800], [33, 300], [33, 1600]]},
        },
        "kick": {"automate": {"level": [[1, 0], [40.5, 0], [40.5, -90], [41, -90], [41, 0]]}},
    },
    "sends": {"hall": {**HALL, "automate": {"level": [[1, -20], [9, -20], [9, 0]]}}},
    "master": {"highpass": 25, "automate": {"level": [[1, -1], [33, -1], [33, 0.5], [41, 0.5]]}},
}
GROOVE = [p for p in samples.groove() if p.kind != "mix"]
TRACK = [
    "start 16: kick",
    "beat 32: kick clap bass",
    "rest 16: clap bass",
    "drop 16",
    "end 8: kick",
]


def track(*parts: Part, **fields: Any) -> Any:
    known = registry_of(*GROOVE, *(parts or (mix(MOVES), FORM)))
    return samples.assembled(known, **{"form": TRACK, **fields})


@pytest.mark.req("REQ-ASM-15")
@pytest.mark.req("REQ-ASM-11")
def test_a_track_of_any_form_moves_with_its_sections() -> None:
    found = track()
    voices = found.track["voices"]
    assert voices["bass"]["automate"] == {
        "lowpass": [[17, 400], [49, 1000], [65, 1000], [65, 3000], [81, 3000]],
        "hall": [[17, -30], [64.5, -30], [64.5, -6], [65, -6], [65, -30], [81, -30]],
    }
    # the breath before the outro falls before this track's own
    assert voices["kick"]["automate"] == {
        "level": [[1, 0], [80.5, 0], [80.5, -90], [81, -90], [81, 0], [89, 0]]
    }
    assert found.track["sends"]["hall"] == {
        **HALL,
        "automate": {"level": [[1, -20], [17, -20], [17, 0], [89, 0]]},
    }
    assert found.track["master"]["automate"] == {"level": [[1, -1], [65, -1], [65, 0.5], [89, 0.5]]}
    assert found.mix_fitted == (
        "each section moves as the one most like it in form/house/long: start as Intro (1-8), "
        "beat as Groove (9-24), rest as Break (25-32), drop as Peak (33-40), end as Outro (41-48)",
    )


@pytest.mark.req("REQ-ASM-15")
def test_what_holds_one_value_through_a_track_is_a_setting() -> None:
    held = track(form=["start 16: kick", "beat 16: kick clap bass", "rest 64: clap"]).track
    kick, bass = held["voices"]["kick"], held["voices"]["bass"]
    assert kick["mix"] == {"level": 0} and "automate" not in kick
    assert bass["mix"]["send"] == {"hall": -30} and list(bass["automate"]) == ["lowpass"]
    assert held["master"]["level"] == -1 and "automate" not in held["master"]


@pytest.mark.req("REQ-ASM-15")
def test_a_mixs_knobs_turn_the_synth_they_were_turned_on() -> None:
    found = track()
    bass = found.track["voices"]["bass"]
    turning = [[17, 200], [49, 800], [65, 300], [65, 1600], [81, 1600]]
    assert bass["knobs"] == {"cutoff": turning}
    said = " ".join(next(v for v in found.voices if v.name == "bass").fitted)
    assert "its synth as the mix turns it: cutoff turning from 200 to 1600" in said
    pin = {"bass": "sound/bass/reed"}
    other = samples.sound("bass", "reed", "mph_reed", pitched=True)
    assert "knobs" not in track(mix(MOVES), FORM, other, parts=pin).track["voices"]["bass"]
    # one that holds a value there is a setting of the synth's, and the others stay
    still = track(form=["groove 16", "end 8: kick"], knobs={"bass": {"decay": 0.3}})
    low = track(form=["low 8: kick", "beat 16: kick clap bass", "x 8: clap", "end 8: kick"])
    assert still.track["voices"]["bass"]["params"]["decay"] == 0.3
    assert low.track["voices"]["bass"]["knobs"]["cutoff"][0] == [9, 200]


@pytest.mark.req("REQ-ASM-15")
@pytest.mark.req("REQ-ASM-13")
def test_a_briefs_knob_holds_in_its_section_and_the_mix_goes_on_in_the_others() -> None:
    asked = {
        "beat": {"bass": {"lowpass": 5000, "cutoff": [100, 900]}, "hall": {"level": -3}},
        "drop": {"master": {"level": [0, 2]}},
    }
    found = track(knobs=asked).track
    bass = found["voices"]["bass"]
    assert bass["automate"]["lowpass"] == [
        [17, 5000],
        [49, 5000],
        [49, 1000],
        [65, 1000],
        [65, 3000],
        [81, 3000],
    ]
    assert bass["knobs"]["cutoff"] == [
        [17, 100],
        [49, 900],
        [49, 800],
        [65, 300],
        [65, 1600],
        [81, 1600],
    ]
    assert found["sends"]["hall"]["automate"]["level"] == [
        [1, -20],
        [17, -20],
        [17, -3],
        [49, -3],
        [49, 0],
        [89, 0],
    ]
    assert found["master"]["automate"]["level"] == [
        [1, -1],
        [65, -1],
        [65, 0],
        [81, 2],
        [81, 0.5],
        [89, 0.5],
    ]
    whole = track(knobs={"bass": {"lowpass": 700}}).track["voices"]["bass"]
    assert whole["mix"]["lowpass"] == 700 and "lowpass" not in whole["automate"]


@pytest.mark.req("REQ-ASM-15")
def test_every_mix_that_moves_has_a_form_to_be_read_by() -> None:
    found = registry.discover()
    for part in found.of("mix"):
        if any("automate" in table for table in part.body.get("voices", {}).values()):
            assert follow.form_of(part, found) is not None, part.id


def test_a_mix_with_no_automation_reads_as_it_is() -> None:
    plain = moves(OTHER, of=mix({"voices": {}}))
    assert plain.over(Lane("pan", ((1.0, 0.2),)), range(5)) == 0.2
    assert Moves.of(mix({}), None, written(OTHER), Registry({})).own == ()
