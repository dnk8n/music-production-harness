"""What of a take may be passed on (spec/components/release.md, REQ-REL-11)."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import pytest

from mph.bench import bundle, played, sharing

HIT, OLD, MARKED = "a" * 64, "b" * 64, "c" * 64
KIT: list[dict[str, Any]] = [
    {"voice": "kick", "sound": "mph_kick909", "hash": ""},
    {"voice": "bass", "sound": "Surge XT:Bass/Sub.fxp", "hash": "0f" * 8, "turned": {}},
    {"voice": "rain", "sound": "Rain.wav", "hash": HIT, "file": "samples/rain/Rain.wav"},
    {"voice": "ride", "sound": "Ride.wav", "hash": OLD},  # a report from before it named files
    {"voice": "slap", "sound": "x", "hash": MARKED, "file": "samples/slap/x.wav"},
    {"voice": "odd", "sound": "who knows", "hash": ""},
]
SONG = "BM-X.xrns"
FILES = {"master": "master.wav", "delivery": "BM-X.aiff", "project": SONG}


@pytest.mark.req("REQ-REL-11")
def test_a_synth_a_patch_and_a_sound_marked_as_ones_own_may_go_and_nothing_else() -> None:
    found = sharing.kinds({"kit": KIT, "files": FILES}, {MARKED})
    assert [voice for voice in found.voices if found.fine(voice)] == ["kick", "bass", "slap"]
    assert not found.fine("a voice it hasn't got")
    assert not sharing.kinds({"kit": KIT, "files": FILES}).fine("slap")
    goes = {
        "stems/kick.wav": True,
        "stems/rain.wav": False,
        "stems/left behind.wav": False,  # nobody knows what is in it
        "sounds/bass.wav": True,
        "sounds/bass/C-3.wav": True,  # as Renoise plays a plug-in's notes, one file each
        "sounds/rain.wav": False,  # a recording cut to where it starts
        "sounds/odd.wav": False,
        "samples/rain/Rain.wav": False,
        "samples/slap/x.wav": True,
        "samples/slap/from/Whole loop.wav": False,  # what it was made from
        "master.wav": True,
        "BM-X.aiff": True,
        SONG: False,  # a recording is inside
        "report.json": True,
        "supercollider/score.scd": True,
        "project/BM-X.toml": True,
        "project/art/Cover.PNG": True,
        "project/ideas/hum.m4a": False,
        "project/old/try.xrns": False,
    }
    assert {name: found.goes(name) for name in goes} == goes


@pytest.mark.req("REQ-REL-11")
def test_a_renoise_song_goes_when_none_of_its_sounds_is_private() -> None:
    clean = [entry for entry in KIT if entry["voice"] in ("kick", "bass", "slap")]
    report = {"kit": clean, "files": FILES}
    assert sharing.kinds(report, {MARKED}).goes(SONG)
    assert not sharing.kinds(report).goes(SONG)
    assert not sharing.kinds({"files": FILES}).goes(SONG)  # a report that names no sound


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


def file(voice: str, digest: str, *, origin: bool = False) -> played.File:
    name = f"samples/{voice}/{'from/' if origin else ''}{voice}.wav"
    return played.File(voice, name, digest, f"{voice.title()}.wav", None, "cc0", origin)


@pytest.mark.req("REQ-REL-11")
def test_the_readme_names_what_isnt_there_so_that_anyone_can_get_it_for_themselves() -> None:
    report = {"kit": KIT, "files": {**FILES, "supercollider": "supercollider/BM-X.scd"}}
    files = [file("rain", HIT), file("rain", OLD, origin=True), file("slap", MARKED)]
    everything = sharing.share(sharing.kinds(report, {MARKED}), files, None)
    assert everything.sounds == (
        "## The recordings that aren't here\n\n"
        "These play in the track and aren't to be passed on by themselves. The code reads each by"
        " the name it has here: to run it, get your own copy and put it there.\n\n"
        '- `samples/rain/rain.wav`: rain, "Rain", public domain (CC0)\n\n'
        "What has them inside isn't here either: the stems of those voices and the take's Renoise"
        " song.\n\n"
        "## Sound files\n\n"
        "The maker of this track changed these, and judges that they may be passed on:\n\n"
        '- `samples/slap/slap.wav`: slap, "Slap", public domain (CC0)'
    )
    assert everything.stems == "each voice alone, but for those that play a recording (below)"

    in_renoise = sharing.kinds({"kit": KIT, "files": FILES}, {MARKED})
    without = sharing.share(in_renoise, files[:1], None, (bundle.STEMS,))
    assert "The code reads" not in without.sounds and "stems" not in without.sounds
    assert without.sounds.endswith("isn't here either: the take's Renoise song.")

    synths = sharing.kinds({"kit": KIT[:2], "files": FILES})
    assert (sharing.share(synths, [], None).sounds, sharing.share(synths, [], None).stems) == (
        "", bundle.EACH_VOICE,
    )  # fmt: skip
