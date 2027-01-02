"""What of a take may be passed on (spec/components/release.md, REQ-REL-11)."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import pytest

from mph.bench import sharing

HIT, OLD, MARKED = "a" * 64, "b" * 64, "c" * 64
KIT: list[dict[str, Any]] = [
    {"voice": "kick", "sound": "mph_kick909", "hash": ""},
    {"voice": "bass", "sound": "Surge XT:Bass/Sub.fxp", "hash": "0f" * 8, "turned": {}},
    {"voice": "rain", "sound": "Rain.wav", "hash": HIT, "file": "samples/rain/Rain.wav"},
    {"voice": "ride", "sound": "Ride.wav", "hash": OLD},  # a report from before it named files
    {"voice": "slap", "sound": "x", "hash": MARKED, "file": "samples/slap/x.wav"},
    {"voice": "odd", "sound": "who knows", "hash": ""},
]


@pytest.mark.req("REQ-REL-11")
def test_a_voice_is_private_unless_it_plays_a_synth_a_patch_or_a_sound_marked_as_ones_own() -> None:
    assert sharing.private({"kit": KIT}, {MARKED}) == {"rain", "ride", "odd"}
    assert sharing.private({"kit": KIT}) == {"rain", "ride", "odd", "slap"}
    assert sharing.private({}) == frozenset()


@pytest.mark.req("REQ-REL-11")
def test_code_text_and_pictures_hold_no_sound() -> None:
    names = ("BM-X.toml", "art/Cover.PNG", "score.scd", "notes.md", "report.json")
    assert all(sharing.reads(name) for name in names)
    assert not any(sharing.reads(name) for name in ("hum.m4a", "try.xrns", "live.als", "odd"))


@pytest.mark.req("REQ-REL-11")
@pytest.mark.req("REQ-REL-10")
def test_a_song_of_ones_own_goes_when_it_has_no_sound_inside(tmp_path: Path) -> None:
    def song(name: str, *inside: str) -> Path:
        with zipfile.ZipFile(tmp_path / name, "w") as made:
            for file in inside:
                made.writestr(file, "x")
        return tmp_path / name

    assert sharing.of_ones_own(song("synths.xrns", "Song.xml"))
    sampled = song("sampled.xrns", "Song.xml", "SampleData/Instrument00/Sample00.flac")
    assert not sharing.of_ones_own(sampled)
    (tmp_path / "odd.xrns").write_bytes(b"not a song")
    (tmp_path / "live.als").write_bytes(b"\x1f\x8b")
    (tmp_path / "code.scd").write_text("{ SinOsc.ar }.play")
    assert not sharing.of_ones_own(tmp_path / "odd.xrns")
    assert not sharing.of_ones_own(tmp_path / "live.als")
    assert not sharing.of_ones_own(tmp_path / "gone.xrns")
    assert sharing.of_ones_own(tmp_path / "code.scd")
