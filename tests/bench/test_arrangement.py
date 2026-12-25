"""A score described for its cover (spec/components/release.md, REQ-REL-07)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import pytest

from mph.bench import arrangement, projects, score

REST = ". . . . . . . . . . . . . . . ."
TRACK = f"""
id = "BM-COVER"
title = "A test track"
bpm = 120
bars = 8
sections = [
  {{ name = "in", bars = [1, 4], play = ["kick", "rain"] }},
  {{ name = "out", bars = [5, 8], play = ["kick", "bass", "bass_low", "sax"] }},
]

[voices.kick]
grid = "X . . . x . . . g . . . x . . ."
sound = {{ synth = "mph_kick" }}

[voices.rain]
grid = "x . . . . . . . . . . . . . . . | {REST} | {REST} | {REST}"
sound = {{ role = "place", words = ["rain"] }}

[voices.bass]
grid = "x . . . . . . . . . . . . . . ."
sound = {{ synth = "mph_bass" }}

[voices.bass_low]
grid = ". . . . . . . . x . . . . . . ."
sound = {{ synth = "mph_bass" }}

[voices.sax]
grid = "{REST} | . . . . x . . . . . . . . . . . | {REST} | {REST}"
sound = {{ role = "sax" }}
"""


def described(text: str = TRACK, **said: str) -> dict[str, Any]:
    return arrangement.described(score.load_text(text), title="Night bus", **said)


def bars_of(voice: Mapping[str, Any]) -> list[str]:
    """What a voice plays, bar by bar, as Setart reads it."""
    out = []
    for item in voice["order"].split():
        name, _, times = item.partition("*")
        out += [voice["bars"].get(name, "")] * int(times or 1)
    return out


def voices(track: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {v["name"]: v for v in track["voices"]}


@pytest.mark.req("REQ-REL-07")
def test_a_score_becomes_facts_that_setart_draws_from() -> None:
    track = described(key="C minor", about="A bus at night.", link="https://example.org/x")
    assert track["title"] == "Night bus" and track["bpm"] == 120 and track["bars"] == 8
    assert track["key"] == "C minor" and track["about"] == "A bus at night."
    assert track["sections"] == [{"name": "in", "bars": 4}, {"name": "out", "bars": 4}]
    found = voices(track)
    assert {name: v["family"] for name, v in found.items()} == {
        "kick": "kick", "rain": "places", "bass": "bass", "sax": "winds",
    }  # fmt: skip
    assert found["kick"]["bars"] == {"a": "X...x...o...x..."}  # a hard, a plain and a ghost note
    assert found["kick"]["order"] == "a*8"  # each different bar once, then how often
    assert json.loads(json.dumps(track)) == track


@pytest.mark.req("REQ-REL-07")
def test_what_nobody_said_is_left_out() -> None:
    assert not {"key", "about", "link"} & set(described())


@pytest.mark.req("REQ-REL-07")
def test_a_place_sounds_to_the_end_of_its_section_and_a_phrase_for_a_while() -> None:
    found = voices(described())
    rain = bars_of(found["rain"])
    assert rain[0][0] == "x" and set(rain[0][1:] + rain[1] + rain[3]) == {"-"}
    assert rain[4:] == [""] * 4  # silent in the section it doesn't play in
    sax = bars_of(found["sax"])
    assert sax[:5] == [""] * 5
    assert sax[5] == "....x-----------" and sax[7] == "----............"  # two bars long


@pytest.mark.req("REQ-REL-07")
def test_voices_that_share_a_part_are_one_voice() -> None:
    bass = bars_of(voices(described())["bass"])
    assert bass[0] == ""
    assert [step for step in range(16) if bass[4][step] in "xX"] == [0, 8]


@pytest.mark.req("REQ-REL-07")
@pytest.mark.parametrize("benchmark_id", score.available())
def test_every_example_score_says_what_its_voices_are(benchmark_id: str) -> None:
    found = score.load(benchmark_id)
    for voice in found.voices:
        assert arrangement.part_of(voice) is not arrangement.OTHER, voice.name
    track = arrangement.described(found, title=found.title or benchmark_id)
    assert track["voices"], "somebody plays"
    for voice in track["voices"]:
        assert len(bars_of(voice)) == found.bars, voice["name"]
        assert all(len(bar) in {4, 8, 12, 16} for bar in voice["bars"].values()), voice["name"]


def test_an_unknown_voice_still_has_a_place_on_the_cover() -> None:
    assert arrangement.part(voice="gizmo") == arrangement.OTHER
    assert arrangement.part(synth="mph_kick909") == arrangement.PARTS["kick"]
    assert arrangement.part(synth="mph_beads") == arrangement.PARTS["shaker"]


@pytest.mark.req("REQ-REL-07")
def test_the_whole_projects_folder_can_be_drawn() -> None:
    assert projects.current().available() == score.available()
