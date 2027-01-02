"""A background that grows through its track (spec/components/briefs.md, REQ-ASM-22)."""

from __future__ import annotations

import itertools
from collections.abc import Mapping
from typing import Any

import pytest

from mph.brief import backgrounds
from mph.brief.assembly import Assembly, Voice
from mph.parts.registry import PRODUCTION, Part
from tests.brief import samples
from tests.brief.samples import registry_of

Lanes = list[list[float]]
REST = " ".join(["."] * 16)
STROKE = f"X{REST[1:]}"
FORM = [
    "hands 32: clap place",
    "groove 32: kick clap place",
    "night 16: place",
    "end 16: clap place",
]
ALONE = ["rain 8: place", "groove 32: kick place", "end 8: kick place"]
SCENES = ["hands 32: clap place", "groove 32: kick clap", "end 32: clap place"]
GROWS = [[1, -34], [49, -24], [97, 4], [98, 4], [99, -90]]  # dB, over those 96 bars
OPENS = [[1, 1000], [97, 16000]]  # Hz
HASH = "ab" * 32


def air(bars: int = 8, role: str = "place") -> Part:
    return samples.grid(role, "air", " | ".join([STROKE, *[REST] * (bars - 1)]))


def rain(**params: float) -> Part:
    return samples.sound("place", "rain", "mph_weather", body={"params": params})


def recording(lasts: float = 105.0, role: str = "place", **params: float) -> Part:
    """Rain on a street, from four seconds into its recording."""
    pinned = {"role": role, "hash": HASH, "from": "freesound 1", "start": 4, "why": "rain"}
    body = {"sound": pinned, "seconds": 15, "params": {"attack": 2, "release": 3, **params}}
    credit = "Rain by someone, https://freesound.org/s/1/"
    return samples.part("sound", role, "street", body, lasts=lasts, licence="cc0", credit=credit)


def track(
    *parts: Part, strip: dict[str, Any] | None = None, automate: Any = None, **fields: Any
) -> Assembly:
    """A track at 120 bpm, so eight bars are 16 seconds, with this strip for its place."""
    own = {"mix": strip or {}, **({"automate": automate} if automate else {})}
    body = {"voices": {"place": own}}
    mix = samples.part("mix", "house", "its-own", body, take="long", tags=(PRODUCTION,), bars=96)
    others = [p for p in samples.groove() if p.kind != "mix"]
    asked = {"form": FORM, "bpm": 120, "sounds": "free", **fields}
    return samples.assembled(registry_of(*others, mix, *parts), **asked)


def places(found: Assembly) -> list[Voice]:
    return [v for v in found.voices if v.role == "place"]


def place(*parts: Part, **fields: Any) -> dict[str, Any]:
    (found,) = places(track(*parts, **fields))
    return dict(found.table)


# --- it grows ------------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-22")
def test_it_grows_from_nothing_to_heavy_over_the_whole_track() -> None:
    found = track(air(), rain(heavy=0.9), strip={"level": -7, "highpass": 300, "width": 1.3})
    (voice,) = places(found)
    assert voice.table["automate"] == {"level": GROWS, "lowpass": OPENS}
    assert voice.table["mix"] == {"highpass": 300, "width": 1.3}  # the rest as the mix has it
    assert voice.table["params"] == {"heavy": 0.9, "length": 19.0}  # and never a hole in it
    assert "just heard at bar 49, heavy at the end, and gone 2 bars after it" in voice.fitted[-1]
    assert found.track["tail_s"] == 4.0
    says = "Its background grows: just heard halfway (bar 49), heavy at the end."
    assert found.track["hear"].endswith(says)


@pytest.mark.req("REQ-ASM-22")
def test_it_opens_as_far_as_its_mix_lets_it() -> None:
    shut = place(air(), rain(), strip={"lowpass": 6000})
    assert shut["automate"]["lowpass"] == [[1, 1000], [97, 6000]] and "mix" not in shut
    low = place(air(), rain(), strip={"lowpass": 900})
    assert low["automate"] == {"level": GROWS} and low["mix"] == {"lowpass": 900}


@pytest.mark.req("REQ-ASM-22")
@pytest.mark.parametrize("form", [SCENES, ALONE])
def test_one_that_marks_a_scene_plays_as_its_mix_has_it(form: list[str]) -> None:
    """It comes and goes, or the track opens on it alone."""
    found = track(air(), rain(), strip={"level": -7}, form=form)
    assert [v.table["mix"] for v in places(found)] == [{"level": -7}]
    assert not any("automate" in v.table for v in places(found))
    assert "tail_s" not in found.track and "background" not in found.track["hear"]


@pytest.mark.req("REQ-ASM-22")
def test_a_mix_that_moves_it_over_its_own_form_keeps_to_that() -> None:
    sections = [
        {"name": "Hands", "bars": [1, 48], "play": ["clap", "place"]},
        {"name": "Groove", "bars": [49, 96], "play": ["kick", "clap", "place"]},
    ]
    form = samples.part("form", "house", "long", {"sections": sections}, take="long")
    own = {"level": [[1, -20], [97, -6]]}
    kept = place(air(), rain(), form, automate=own, strip={"level": -7}, form=form.id)
    assert kept["automate"] == {"level": [[1, -20], [97, -6], [98, -6], [99, -90]]}
    other = place(air(), rain(), form, automate=own, strip={"level": -7})
    assert other["automate"] == {"level": GROWS, "lowpass": OPENS}


@pytest.mark.req("REQ-ASM-22")
@pytest.mark.req("REQ-ASM-13")
def test_the_briefs_knobs_go_in_last() -> None:
    def turned(**knobs: Any) -> dict[str, Any]:
        return place(air(), rain(), strip={"level": -7}, knobs={"place": knobs})

    louder = turned(gain_db=3)
    assert louder["gain_db"] == 3 and louder["automate"]["level"] == GROWS
    still = turned(level=-12)
    assert still["automate"] == {"level": [[98, -12], [99, -90]], "lowpass": OPENS}
    assert turned(length=40)["params"]["length"] == 40


@pytest.mark.req("REQ-ASM-22")
def test_a_section_with_its_own_rain_plays_its_bars_of_the_same_growth() -> None:
    other = samples.sound("place", "other", "mph_weather", body={"params": {"heavy": 0.1}})
    pins = {"place": "sound/place/rain", "night.place": "sound/place/other"}
    first, night = places(track(air(), rain(), other, parts=pins))
    assert night.table["automate"]["level"] == [[65, -14.6667], [81, -5.3333]]
    there = dict(map(tuple, first.table["automate"]["level"]))
    assert (there[1], there[65], there[97]) == (-34, -14.6667, 4)  # and the rest of it
    assert first.table["automate"]["level"][-2:] == GROWS[-2:]


@pytest.mark.req("REQ-ASM-22")
def test_it_isnt_struck_afresh_in_a_section_that_starts_between_its_strokes() -> None:
    found = track(air(), rain(), form=["a 12: clap place", "b 12: kick clap place"])
    assert [v.table["grid"] for v in places(found)] == [air().body["grid"]]
    afresh = track(air(), rain(), form=["a 12: clap place", "b 12: kick clap place", "c 8: kick"])
    assert len(places(afresh)) == 2


# --- a recording ---------------------------------------------------------------------------


def starts(table: Mapping[str, Any], every: int, bars: int) -> list[float]:
    """Where in its recording each stroke of a voice starts."""
    lane = [(float(bar), float(at)) for bar, at in table["knobs"]["start"]]
    found = []
    for bar in range(1, bars + 1, every):
        (b, v), (c, w) = next(p for p in itertools.pairwise([*lane, (1e9, 0.0)]) if bar < p[1][0])
        found.append(v if bar == b else v + (w - v) * (bar - b) / (c - b))
    return found


@pytest.mark.req("REQ-ASM-22")
@pytest.mark.req("REQ-BEN-24")
def test_each_stroke_of_a_recording_goes_on_where_the_last_left_off() -> None:
    (voice,) = places(track(air(), recording()))
    table = voice.table
    assert (table["seconds"], table["params"]) == (16, {"attack": 1.0, "release": 1.0})
    assert table["knobs"] == {"start": [[1, 4.0], [41, 84.0], [49, 16.0], [81, 80.0], [89, 12.0]]}
    assert starts(table, 8, 96) == [4, 20, 36, 52, 68, 84, 16, 32, 48, 64, 80, 12]
    assert table["automate"]["level"] == GROWS
    assert "each stroke goes on in its recording where the last one left off" in voice.fitted


@pytest.mark.req("REQ-ASM-22")
@pytest.mark.parametrize(
    ("bpm", "lasts", "rate"), [(120, 105, 1), (124, 26.7, 1), (90, 61.7, 1.25), (170, 83, 0.5)]
)
def test_a_stroke_ends_before_its_recording_does(bpm: int, lasts: float, rate: float) -> None:
    found = place(air(), recording(lasts, rate=rate), bpm=bpm)
    plays = (found["seconds"] + 1) * rate
    where = starts(found, 8, 96)
    assert found["seconds"] == pytest.approx(8 * 240 / bpm, abs=1e-4)
    assert min(where) >= 4 and max(where) + plays <= lasts
    assert len({round(at, 2) for at in where}) > len(where) / 2  # and next to none comes back


@pytest.mark.req("REQ-ASM-22")
def test_a_pattern_that_waits_too_long_for_its_recording_is_struck_twice_as_often() -> None:
    """16 bars are 32 seconds, and there are 22.7 of this one."""
    (voice,) = places(track(air(16), recording(26.7)))
    assert voice.table["grid"] == air(8).body["grid"] and voice.table["seconds"] == 16
    assert "struck every 8 bars to have enough of it" in " ".join(voice.fitted)
    for kept in (recording(5.0), recording(0.0)):  # there is too little, or it doesn't say
        table = place(air(16), kept)
        assert table["seconds"] == 15 and "knobs" not in table
        assert table["automate"]["level"] == GROWS


@pytest.mark.req("REQ-ASM-22")
def test_a_scenes_recording_and_the_briefs_own_start_are_as_they_say() -> None:
    (scene,) = places(track(air(), recording(), form=SCENES))
    assert scene.table["seconds"] == 15 and "knobs" not in scene.table
    asked = place(air(), recording(), knobs={"place": {"start": 10, "rate": 0.5}})
    assert asked["knobs"] == {"start": [[1, 10]], "rate": [[1, 0.5]]}


@pytest.mark.req("REQ-ASM-22")
def test_a_background_is_rain_a_crowd_or_a_records_crackle() -> None:
    forms = track(air(), rain(), air(8, "crackle"), samples.sound("crackle", "c", "mph_weather"),
                  form=["a 32: clap place crackle", "b 64: kick place"])  # fmt: skip
    assert backgrounds.throughout(forms.sections) == {"place"}
