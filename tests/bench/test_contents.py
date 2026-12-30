"""The one list of what a release can hold, and what of it goes in (spec/components/release.md,
REQ-REL-11 and REQ-REL-13)."""

from __future__ import annotations

import zipfile
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mph.bench import bundle, contents, played
from mph.bench.bundle import Gathered
from mph.bench.contents import ALL_STEMS, MADE, OWN, RECORDINGS, STEMS, Choice, Listed, Row
from mph.bench.storedzip import Member

pytestmark = pytest.mark.req("REQ-REL-11")

RAIN, LOOP, SLAP = "a" * 64, "b" * 64, "c" * 64
KIT: list[dict[str, Any]] = [
    {"voice": "kick", "sound": "mph_kick909", "hash": ""},
    {"voice": "bass", "sound": "Surge XT:Bass/Sub.fxp", "hash": "0f" * 8, "turned": {}},
    {"voice": "rain", "sound": "Rain.wav", "hash": RAIN, "file": "samples/rain/Rain.wav"}
    | {"request": {"role": "place"}},
    {"voice": "rain_far", "sound": "Rain.wav", "hash": RAIN, "file": "samples/rain/Rain.wav"},
    {"voice": "slap", "sound": "x", "hash": SLAP, "file": "samples/slap/x.wav"},
    {"voice": "odd", "sound": "who knows", "hash": ""},
]
SONG = "BM-X.xrns"
CODE = "supercollider/BM-X.scd"
FILES = {"master": "master.wav", "delivery": "BM-X.aiff", "project": SONG, "supercollider": CODE}
REPORT = {"id": "BM-X", "kit": KIT, "files": FILES, "production_rate": 96000}
PRIVATE = [
    SONG, "project/ideas/hum.m4a", "project/old/try.xrns",
    "stems/rain.wav", "stems/rain_far.wav", "stems/slap.wav", "stems/odd.wav",
    "stems/left behind.wav",
    "samples/rain/Rain.wav", "samples/slap/x.wav", "samples/slap/from/Whole loop.wav",
]  # fmt: skip


@pytest.fixture
def take(tmp_path: Path) -> Gathered:
    """All that a take's bundle can hold: its render, the sounds it played and its project."""
    voices = [entry["voice"] for entry in KIT]
    rendered = [
        *("BM-X.aiff", "master.wav", "report.json", SONG, CODE, "supercollider/score.scd"),
        *(f"sounds/{voice}.wav" for voice in voices if voice != "bass"),
        "sounds/bass/C-3.wav",  # as Renoise plays a plug-in's notes, one file each
        *(f"stems/{voice}.wav" for voice in voices),
        "stems/left behind.wav",  # of a voice that the take hasn't got
        "notes from a tool.txt",
    ]
    project = ["BM-X.toml", "art/Cover.PNG", "ideas/hum.m4a", "old/try.xrns", "synths.xrns"]
    render, own = tmp_path / "render", tmp_path / "my project"
    for folder, names in ((render, rendered), (own, project)):
        for path in (folder / name for name in names):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(path.name.encode())
    with zipfile.ZipFile(own / "synths.xrns", "w") as song:  # one that plays only synths
        song.writestr("Song.xml", "<RenoiseSong/>")
    rain, slap, loop = (tmp_path / f"{name}.wav" for name in ("Rain", "x", "Whole loop"))
    for sound in (rain, slap, loop):
        sound.write_bytes(b"RIFF")
    files = (
        played.File("rain", "samples/rain/Rain.wav", RAIN, "Rain.wav", rain, "cc0"),
        played.File("rain_far", "samples/rain_far/Rain.wav", RAIN, "Rain.wav", rain, "cc0"),
        played.File("slap", "samples/slap/x.wav", SLAP, "x.wav", slap, "cc0"),
        played.File(
            *("slap", "samples/slap/from/Whole loop.wav", LOOP, "Whole loop.wav", loop, "cc0"),
            origin=True,
        ),
    )
    entries = [
        *(Member(name, render / name) for name in rendered),
        *(Member(file.name, file.path) for file in files if file.path),
        *(Member(f"project/{name}", own / name) for name in project),
    ]
    return Gathered(render, files, tuple(entries), own, "a project of your own")


def by_name(rows: Iterable[Row]) -> dict[str, Row]:
    return {row.name: row for row in rows}


def test_every_file_of_a_take_belongs_to_one_row(take: Gathered) -> None:
    rows = contents.of_a_take(REPORT, take)
    held = Counter(name for row in rows for name in row.files)
    assert set(held.values()) == {1}
    assert set(held) == {entry.name for entry in take.entries} - {"BM-X.aiff"}  # in its own place
    assert len(by_name(rows)) == len(rows)
    order = [MADE, STEMS, RECORDINGS]
    assert [row.group for row in rows] == sorted((row.group for row in rows), key=order.index)
    assert by_name(rows)["sounds/"].files == ("sounds/kick.wav", "sounds/bass/C-3.wav")


def test_what_has_a_recording_inside_is_private_and_says_which(take: Gathered) -> None:
    rows = by_name(contents.of_a_take(REPORT, take))
    assert [name for name, row in rows.items() if row.private] == PRIVATE
    assert rows["master.wav"].says == "the master before delivery: 32-bit float, 96000 Hz"
    rain = '"Rain", public domain (CC0)'
    assert rows["stems/rain.wav"].says == f"has inside: {rain}"
    assert rows["stems/bass.wav"].says == "plays Surge XT"
    assert rows["stems/kick.wav"].says == "plays one of mph's own synths"
    assert rows["stems/odd.wav"].says == "has inside: a sound that mph can't place"
    assert rows[SONG].says == "the Renoise song, which has 3 recordings inside"
    # A recording that two voices play is one thing, and takes each voice's own cut along.
    row = rows["samples/rain/Rain.wav"]
    assert (row.title, row.licence) == ("Rain", "public domain (CC0)")
    assert row.says == "plays Atmosphere (rain), rain_far"  # whose part nobody named
    assert set(row.files) == {
        *("samples/rain/Rain.wav", "samples/rain_far/Rain.wav"),
        *("sounds/rain.wav", "sounds/rain_far.wav"),
    }
    made_from = rows["samples/slap/from/Whole loop.wav"]
    assert made_from.says == "what mph made the sound of slap from"
    assert [rows[f"stems/{name}.wav"].title for name in ("kick", "rain", "odd")] == [
        "Kick",
        "Atmosphere (rain)",
        "odd",
    ]


@pytest.mark.req("REQ-CAT-13")
def test_a_sound_marked_as_ones_own_isnt_private_but_what_it_was_made_from_is(
    take: Gathered,
) -> None:
    rows = by_name(contents.of_a_take(REPORT, take, {SLAP}))
    assert not rows["samples/slap/x.wav"].private and not rows["stems/slap.wav"].private
    assert rows["stems/slap.wav"].says == "plays a sound that is yours to share"
    assert rows["samples/slap/from/Whole loop.wav"].private and rows[SONG].private


def test_a_song_whose_sounds_nobody_named_is_private(take: Gathered) -> None:
    clean = {**REPORT, "kit": KIT[:2]}
    assert not by_name(contents.of_a_take(clean, replace(take, files=())))[SONG].private
    assert by_name(contents.of_a_take({**REPORT, "kit": []}, take))[SONG].private


# --- what goes in ----------------------------------------------------------------------------


def test_mph_leaves_out_what_is_private_and_every_stem_until_they_are_asked_for(
    take: Gathered,
) -> None:
    rows = [*contents.of_the_track("Track.aiff"), *contents.of_a_take(REPORT, take)]
    out = [row.name for row in rows if not Choice().takes(row)]
    assert [name for name in out if name not in PRIVATE] == ["stems/kick.wav", "stems/bass.wav"]
    assert [row.name for row in rows if not Choice(stems=True).takes(row)] == PRIVATE
    asked = Choice(put_in=("stems/rain.wav",), left_out=("report.json", "README.md", "Track.aiff"))
    going = {row.name for row in asked.going(rows)}
    assert "stems/rain.wav" in going and "report.json" not in going
    assert {"README.md", "Track.aiff"} <= going  # those are in every release
    gone = replace(by_name(rows)["samples/slap/x.wav"], path=None)
    assert not Choice(put_in=(gone.name,)).takes(gone)  # nothing can put it in


def test_a_choice_is_kept_by_name_and_all_the_stems_as_one(take: Gathered) -> None:
    rows = contents.of_a_take(REPORT, take)
    fine = {row.name: True for row in rows if row.group == STEMS and not row.private}
    before = Choice(put_in=("stems/of another take.wav",))
    # Every stem that isn't private: one that the take gets later is meant too.
    assert before.with_(rows, fine) == Choice(True, ("stems/of another take.wav",))
    assert before.with_(rows, {**fine, "stems/kick.wav": False}) == Choice(
        False, ("stems/bass.wav", "stems/of another take.wav")
    )
    asked = Choice(True).with_(rows, {"stems/rain.wav": True, "report.json": False})
    assert asked == Choice(True, ("stems/rain.wav",), ("report.json",))
    assert asked.with_(rows, {"stems/rain.wav": False, "report.json": True}) == Choice(True)
    # Before its first render a take has one row for them all.
    (all_stems,) = contents.before_a_render()
    assert (all_stems.name, all_stems.private) == (ALL_STEMS, False)
    assert Choice().with_([all_stems], {ALL_STEMS: True}) == Choice(True)
    assert Choice(True).with_([all_stems], {ALL_STEMS: False}) == Choice()


def test_a_choice_can_be_cut_to_what_is_there(take: Gathered) -> None:
    asked = Choice(True, ("stems/rain.wav", "gone.wav"), ("report.json", "gone.md"))
    rows = contents.of_a_take(REPORT, take)
    assert asked.among(rows) == Choice(True, ("stems/rain.wav",), ("report.json",))
    assert asked.among([row for row in rows if row.group != STEMS]) == Choice(
        False, (), ("report.json",)
    )


@pytest.mark.req("REQ-REL-13")
def test_a_word_stands_for_the_things_it_is_said_of_and_what_is_inside_them(
    take: Gathered,
) -> None:
    rows = contents.of_a_take(REPORT, take)
    every = contents.word(rows)
    assert len(every) == 10 and every == contents.word(reversed(rows))
    assert contents.word([row for row in rows if not row.private]) == ""
    rain, slap = by_name(rows)["stems/rain.wav"], by_name(rows)["stems/slap.wav"]
    same_name = replace(rain, inside=slap.inside)  # another recording under the same name
    assert len({contents.word(some) for some in ([rain], [slap], [same_name], [rain, slap])}) == 4


# --- a version finished by hand ----------------------------------------------------------------


@pytest.mark.req("REQ-REL-10")
def test_a_version_of_ones_own_has_what_it_came_from_in_place_of_what_mph_made_to_hear(
    take: Gathered, tmp_path: Path
) -> None:
    rows, song = contents.of_a_take(REPORT, take), tmp_path / "my mix.xrns"
    with zipfile.ZipFile(song, "w") as made:
        made.writestr("SampleData/Instrument00 (rain)/Sample00.flac", "fLaC")
    own = contents.by_hand(song, rows, take.folder)
    assert [row.name for row in own if row.group == OWN] == ["my mix.xrns", "started-from/"]
    assert own[0].private and own[0].says.endswith(", with sounds inside")
    started = own[1]
    assert not started.private and "report.json" in started.files and CODE in started.files
    assert "master.wav" not in started.files and SONG not in started.files
    assert not [name for name in started.files if name.startswith(("sounds/", "stems/"))]
    assert own[2:] == [row for row in rows if row.group == RECORDINGS]
    code = tmp_path / "my mix.scd"
    code.write_text("{ SinOsc.ar }.play")
    assert not contents.by_hand(code, rows, take.folder)[0].private
    assert contents.by_hand(None, rows, take.folder)[0] == started


# --- what the README says of it ------------------------------------------------------------------


def test_the_readme_names_what_isnt_there_so_that_anyone_can_get_it_for_themselves(
    take: Gathered,
) -> None:
    rows = contents.of_a_take(REPORT, take, {SLAP})
    share = Listed(rows, Choice(stems=True)).share(take.files, None)
    assert share.sounds == (
        "## The recordings that aren't here\n\n"
        "These play in the track and aren't to be passed on by themselves. The code reads each by"
        " the name it has here: to run it, get your own copy and put it there.\n\n"
        '- `samples/rain/Rain.wav`: rain, "Rain", public domain (CC0)\n'
        '- `samples/rain_far/Rain.wav`: rain_far, "Rain", public domain (CC0)\n\n'
        "What has them inside isn't here either: the stems of those voices and the take's Renoise"
        " song.\n\n"
        "## Sound files\n\n"
        "The maker of this track judges that these may be passed on:\n\n"
        '- `samples/slap/x.wav`: slap, "x", public domain (CC0)'
    )
    assert share.stems == "3 of its 7 voices, each alone"

    no_code = Choice(left_out=("supercollider/",))
    bare = Listed(rows, no_code).share(take.files[:1], None)
    assert "The code reads" not in bare.sounds and "stems" not in bare.sounds
    assert bare.sounds.endswith("isn't here either: the take's Renoise song.")

    whole = Listed(rows, Choice(put_in=[row.name for row in rows])).share(take.files, None)
    assert "aren't here" not in whole.sounds and whole.stems == bundle.EACH_VOICE
    assert whole.names == {name for row in rows for name in row.files}
