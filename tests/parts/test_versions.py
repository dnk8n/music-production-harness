"""What two takes share is one part, though they write it differently
(spec/components/briefs.md: REQ-PRT-03)."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from mph.bench import audio, levels
from mph.parts import backfill, registry, versions, write
from mph.parts.registry import Part, Source
from tests.brief import samples
from tests.brief.samples import part, sound
from tests.parts.takes import ids, render

Rated = tuple[Path, sqlite3.Connection]
Run = Callable[[], tuple[list[backfill.Done], dict[str, Part]]]
REMIX, FREE = "love-train-remix-1-detroit-x-jersey", "love-train-remix-1-free-synthesised"
FORM, MIX = "form/detroit-techno/bm-ltdj-05", "mix/detroit-techno/bm-ltdj-05"


@pytest.fixture
def run(tmp_path: Path, rated: Rated) -> Run:
    """Backfills the takes of remix 1 and of the free one that are rated so far."""
    folder = tmp_path / "parts"

    def backfilled() -> tuple[list[backfill.Done], dict[str, Part]]:
        done = backfill.backfill(backfill.passed_takes(*rated, [REMIX, FREE]), folder)
        return done, dict(registry.discover(root=folder).parts)

    return backfilled


def takes(found: Part) -> list[tuple[str, str]]:
    return [(s.benchmark, s.variant) for s in found.sources]


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.parametrize("first", ["renoise", "supercollider"])
def test_a_sound_that_one_take_plays_on_a_plug_in_is_one_part(
    rated: Rated, run: Run, first: str
) -> None:
    """Whichever take Dean rates first: the free remix's kit was there twice, once with
    each voice's Surge XT patch."""
    render(*rated, "BM-LTFS-05", first, 3)
    _, before = run()
    kick = before["sound/kick/bm-ltfs-05"]
    assert ("renoise" in kick.body) is (first == "renoise")
    other = "supercollider" if first == "renoise" else "renoise"
    render(*rated, "BM-LTFS-05", other, 3)
    done, after = run()
    assert set(after) == set(before) and not ids(done, "wrote")
    kick = after["sound/kick/bm-ltfs-05"]
    assert kick.body["renoise"]["plugin"] == "Surge XT"
    assert takes(kick) == [("BM-LTFS-05", first), ("BM-LTFS-05", other)]
    again, same = run()
    assert {d.action for d in again} == {"already had"} and same == after


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-BEN-09")
@pytest.mark.parametrize("said", [True, False])
def test_a_voice_that_stayed_under_its_level_gives_no_sound(
    rated: Rated, run: Run, said: bool
) -> None:
    """The free remix's rim shot in Renoise, where its patch was 26 dB too quiet. A report
    from before reports said so has each gain, and its render kept each plug-in's note."""
    notes = {"rim": (12.0, -58.5), "shaker": (12.0, -37.4), "ride": (-9.1, -60.0), "horn": (8, -9)}
    kit: list[dict[str, Any]] = [{"voice": v, "gain_db": gain} for v, (gain, _) in notes.items()]
    if said:
        kit[0] |= {"under_db": 26.5}
        kit[2] |= {"under_db": 27.0}
    folder = rated[0] / "BM-LTFS-05" / render(*rated, "BM-LTFS-05", "renoise", 3, *kit)
    for voice, (_, loudness) in {} if said else notes.items():
        tone = np.sin(2 * np.pi * 1000 * np.arange(9600) / 48000)[:, None].astype(np.float32)
        needed = loudness - levels.hit_loudness(tone, 48000)
        (folder / "sounds").mkdir(exist_ok=True)
        audio.write_float(folder / "sounds" / f"{voice}.wav", tone * levels.linear(needed), 48000)
    _, found = run()
    sounds = {part.role for part in found.values() if part.kind == "sound"}
    patterns = {part.role for part in found.values() if part.kind == "pattern"}
    assert patterns - sounds == {"rim", "ride"}  # the ride's fader, -21.1 dB, isn't its level
    shaker = found["sound/shaker/bm-ltfs-05"]  # 1.4 dB short, which is hardly to be heard
    assert shaker.body["renoise"]["plugin"] == "Surge XT"
    render(*rated, "BM-LTFS-05", "supercollider", 3)  # where they are at their level
    _, after = run()
    rim = after["sound/rim/bm-ltfs-05"]
    assert "renoise" not in rim.body and takes(rim) == [("BM-LTFS-05", "supercollider")]


@pytest.mark.req("REQ-PRT-03")
def test_only_a_take_that_plays_the_sound_itself_joins_it() -> None:
    """A Renoise take that samples the synth hasn't played the plug-in, and the synth that
    another score's takes played isn't this score's."""
    plain = sound("kick", "a", "mph_kick")
    plugged = replace(plain, body={**plain.body, "renoise": {"plugin": "Surge XT"}})
    its_own = replace(plain, sources=(Source("BM-HIT-00", "supercollider", "f" * 16, "kick"),))
    asks = replace(plugged, sources=(Source("BM-HIT-00", "renoise", "e" * 16, "kick"),))
    assert versions.known(plain, [plugged], plays_plug_ins=False) is plugged
    assert versions.known(plain, [plugged], plays_plug_ins=True) is None
    assert versions.known(asks, [its_own], plays_plug_ins=True) is its_own
    assert versions.both(its_own, asks) == plugged.body
    assert versions.known(asks, [plain], plays_plug_ins=True) is None
    louder = replace(plugged, body={**plugged.body, "gain_db": 2})
    assert versions.known(plain, [louder], plays_plug_ins=False) is None
    assert versions.known(plain, [replace(plugged, role="tom")], plays_plug_ins=False) is None


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-PRT-01")
def test_another_version_of_a_track_shares_its_form_and_its_mix(
    tmp_path: Path, rated: Rated, run: Run
) -> None:
    """The free remix is remix 1 with a synthesised horn where that has its recordings, and
    a louder master: one form, and one mix with a strip for everyone."""
    render(*rated, "BM-LTDJ-05", "renoise", 5)
    _, before = run()
    render(*rated, "BM-LTFS-05", "renoise", 3)
    render(*rated, "BM-LTFS-05", "streaming", 3)  # the same mix again, mastered lower
    done, after = run()
    assert [p for p in ids(done, "wrote") if p.startswith(("form/", "mix/"))] == []
    form, mix = after[FORM], after[MIX]
    assert form.body == before[FORM].body  # which has no horn: nobody else's track does
    free = [("BM-LTFS-05", "renoise"), ("BM-LTFS-05", "streaming")]
    assert takes(form) == takes(mix) == [("BM-LTDJ-05", "renoise"), *free]
    had = before[MIX].body["voices"]
    assert mix.body == {
        **before[MIX].body,
        "voices": {**had, "horn": mix.body["voices"]["horn"]},
    }
    assert "horn" not in had and {"vox", "siren"} <= set(had)
    assert [s.track for s in mix.sources] == ["BM-LTDJ-05"] * 3
    assert [s.version_of for s in mix.sources] == ["", *["BM-LTDJ-05"] * 2]
    path = tmp_path / "parts" / f"{MIX}.toml"
    assert path.read_text().count('version_of = "BM-LTDJ-05"') == 2
    assert write.text(registry.read(path, tmp_path / "parts")) == path.read_text()
    bass = after["sound/bass/bm-ltfs-05"]  # its own, on a plug-in that remix 1 hasn't got
    assert takes(bass) == [("BM-LTFS-05", "renoise")]


STRIPS = {"kick": {"mix": {"highpass": 30}}, "bass": {"mix": {"level": -2}}}
MASTER = {"highpass": 25, "maximizer": {"boost": 12.0}, "loudness": -11}


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.parametrize(
    ("changed", "one"),
    [
        ({}, True),
        ({"voices": {**STRIPS, "horn": {"mix": {"level": -6}}}}, True),
        ({"master": {"highpass": 25, "maximizer": {"boost": 5.2}, "loudness": -14}}, True),
        ({"master": {"highpass": 25}}, True),
        ({"master": {**MASTER, "highpass": 40}}, False),
        ({"voices": {**STRIPS, "bass": {"mix": {"level": -5}}}}, False),
        ({"voices": {"horn": {"mix": {"level": -6}}}}, False),
        ({"sends": {"hall": {"reverb": {}}}}, False),
        ({"sidechain": {"trigger": "kick", "depth_db": 12}}, False),
    ],
)
def test_a_versions_mix_is_its_tracks_when_it_treats_every_voice_the_same(
    changed: dict[str, Any], one: bool
) -> None:
    body = {"voices": STRIPS, "master": MASTER}
    had = part("mix", "", "a", body, take="hit")
    source = Source("BM-HIT-00", "renoise", "e" * 16)
    for version_of, found in (("", "BM-HIT-00"), ("BM-HIT-00", "BM-OTHER-00")):
        said = replace(source, benchmark=found, version_of=version_of)
        made = replace(had, body={**body, **changed}, sources=(said,))
        assert (versions.known(made, [had], plays_plug_ins=True) is had) is one
    stranger = replace(made, sources=(replace(source, benchmark="BM-OTHER-00"),))
    assert versions.known(stranger, [had], plays_plug_ins=True) is None


@pytest.mark.req("REQ-PRT-03")
def test_a_version_with_bars_of_its_own_has_a_form_of_its_own() -> None:
    sections = [{"name": "A", "bars": [1, 8], "play": ["kick"]}]
    had = part("form", "", "a", {"sections": sections}, take="hit")
    source = Source("BM-SHORT-00", "renoise", "e" * 16, version_of="BM-HIT-00")

    def joins(**changed: Any) -> bool:
        made = replace(had, body={"sections": [{**sections[0], **changed}]}, sources=(source,))
        return versions.known(made, [had], plays_plug_ins=True) is had

    assert joins() and joins(play=["kick", "horn"])
    assert not joins(bars=[1, 16]) and not joins(name="B")
    beat = samples.grid("kick", "a", take="hit")
    pushed = replace(samples.grid("kick", "b", samples.EIGHTHS), sources=(source,))
    assert versions.known(pushed, [beat], plays_plug_ins=True) is None  # what it plays is its own
