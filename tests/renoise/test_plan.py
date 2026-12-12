from __future__ import annotations

import base64
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest

from mph.bench import score
from mph.renoise import luadata, surge
from mph.renoise import plan as song_plan
from tests.renoise import lua

SHUFFLE = """
id = "T"
bpm = 120
bars = 1
swing = 0.6
tail_s = 0.5

[voices.chh]
grid = "x x . . . . . . . . . . . . . ."
sound = { role = "hat" }
chokes = ["ohh"]
seconds = 0.2

[voices.ohh]
grid = "o . . . . . . . . . . . . . . ."
sound = { role = "hat_open" }
"""


def test_place_splits_time_into_line_and_delay() -> None:
    step = 0.125
    assert song_plan.place(0.0, step) == (0, 0)
    assert song_plan.place(0.125 * 1.5, step) == (1, 128)
    assert song_plan.place(0.125 * 2.9999, step) == (3, 0)  # rounds up into the next line
    assert song_plan.placed_time(1, 128, step) == pytest.approx(0.1875)


def test_volume_and_tuning() -> None:
    assert song_plan.volume(1.0) == 0x80
    assert song_plan.volume(0.5) == 0x40
    assert song_plan.volume(1.7) == 0x80
    assert song_plan.tuning(0.0) == (0, 0)
    assert song_plan.tuning(-1.25) == (-1, -32)
    assert song_plan.tuning(2.999) == (3, 0)


@pytest.mark.req("REQ-REN-06")
def test_swing_goes_in_the_delay_column_and_chokes_become_note_offs() -> None:
    loaded = score.load_text(SHUFFLE)
    found = score.events(loaded)
    hats = song_plan.notes(loaded, found, "chh")
    # Step 1 is an offbeat: 60% through its 8th note is 0.2 of a line late.
    assert [(n["line"], n["delay"], n.get("off", False)) for n in hats] == [
        (0, 0, False),
        (1, 51, False),
        (2, 205, True),  # the 0.2 s length limit after the last hit
    ]
    opens = song_plan.notes(loaded, found, "ohh")
    # The closed hat at step 1 chokes the open hat; step 0 shares its line, so no off.
    assert [(n["line"], n["delay"], n.get("off", False)) for n in opens] == [
        (0, 0, False),
        (1, 51, True),
    ]
    assert opens[0]["volume"] == 0x66  # "o" is 80%


@pytest.mark.req("REQ-REN-01")
def test_song_plan_carries_tracks_tempo_and_renders() -> None:
    loaded = score.load_text(SHUFFLE)
    tracks = [
        song_plan.Track("chh", "/s/hat.wav", 0.5),
        song_plan.Track("ohh", "/s/open.wav", 2.0, semitones=0.5, slices=(0, 100)),
    ]
    song = song_plan.song(
        loaded,
        score.events(loaded),
        tracks,
        rate=96000,
        save="/r/T.xrns",
        renders=[{"file": "/r/a.wav"}],
    )
    assert song["bpm"] == 120
    assert song["lpb"] == 4
    assert song["lines"] == 20  # one bar plus 0.5 s of tail at 0.125 s a line
    assert song["rate"] == 96000
    tracks_plan = song["tracks"]
    assert isinstance(tracks_plan, list)
    second = tracks_plan[1]
    assert isinstance(second, dict)
    assert (second["transpose"], second["fine_tune"], second["slices"]) == (0, 64, [0, 100])
    assert song_plan.lines_for(0.0, 0.125) == 1


@pytest.mark.lua
@pytest.mark.req("REQ-REN-01")
@pytest.mark.req("REQ-REN-06")
def test_the_tool_builds_the_planned_song(tmp_path: Path) -> None:
    loaded = score.load_text(SHUFFLE.replace("bars = 1", "bars = 5"))
    hat, opened = tmp_path / "hat.wav", tmp_path / "open.wav"
    hat.write_bytes(b"x")
    opened.write_bytes(b"x")
    tracks = [
        song_plan.Track("chh", str(hat), 0.5),
        song_plan.Track("ohh", str(opened), 2.0, semitones=-1.25, slices=(0, 100)),
    ]
    found = [
        e if e.voice == "chh" else score.Event("ohh", e.step, e.time_s, 1.0, 2)
        for e in score.events(loaded)
    ]
    song = song_plan.song(loaded, found, tracks, rate=96000, save="x", renders=[])
    path = tmp_path / "plan.lua"
    path.write_text(luadata.document(song), "utf-8")

    built = lua.run("build", str(path))

    assert (built["bpm"], built["lpb"]) == (120, 4)
    assert built["patterns"] == [64, 20]  # 5 bars and a tail, 4 bars a pattern
    assert built["instruments"] == 2
    first, second = built["tracks"]
    assert first["name"] == "chh"
    assert first["sample"] == str(hat)
    assert first["volume"] == 0.5
    assert (first["volume_column"], first["delay_column"]) == (True, True)
    assert first["devices"][-1] == {"name": "Audio/Effects/Native/Digital Filter", "active": False}
    assert first["interpolation"] == 4  # sinc
    assert (second["transpose"], second["fine_tune"]) == (-1, -32)
    assert second["slices"] == [1, 101]  # Renoise counts frames from 1
    assert second["samples"] == 3  # the sample and its two slice aliases
    notes = [(n["track"], n["line"], n["note"], n["volume"], n["delay"]) for n in built["notes"]]
    assert (1, 1, 48, 0x66, 51) in notes  # swung hat
    assert (2, 0, 50, 0x80, 0) in notes  # slice 2 plays its alias's note
    assert (2, 1, 120, 255, 51) in notes  # choke: note-off in the delay column
    assert (1, 65, 48, 0x66, 51) in notes  # bar 5 lands in the second pattern


TRIPLETS = """
id = "T3"
bpm = 120
bars = 5
swing = 0.6
tail_s = 0.5
feel = [41, 31, 28]

[voices.chh]
grid = ". x . . . . . . . . . . . . . ."
sound = { role = "hat" }

[voices.bell]
grid = "X . x . x x . x . x . x"
sound = { role = "bell" }
"""


@pytest.mark.req("REQ-BEN-13")
@pytest.mark.req("REQ-REN-06")
def test_a_triplet_song_runs_at_12_lines_a_beat() -> None:
    loaded = score.load_text(TRIPLETS.replace("bars = 5", "bars = 1"))
    found = score.events(loaded)
    assert (song_plan.lpb(loaded), song_plan.pattern_lines(loaded)) == (12, 192)
    bell = [(n["line"], n["delay"]) for n in song_plan.notes(loaded, found, "bell")]
    # Pulses of a beat start on lines 0, 4 and 8 when even. The feel's long first
    # pulse moves the second to 4.92 lines and the third to 8.64: the delay column.
    assert bell == [(0, 0), (8, 164), (16, 236), (20, 164), (28, 236), (36, 0), (44, 164)]
    even = replace(loaded, feel=score.EVEN)
    lines = [n["line"] for n in song_plan.notes(even, score.events(even), "bell")]
    assert lines == [0, 8, 16, 20, 28, 36, 44]
    assert all(n["delay"] == 0 for n in song_plan.notes(even, score.events(even), "bell"))
    # A sixteenth is 3 lines; swing still moves it in the delay column (0.6 of 2 steps).
    assert [(n["line"], n["delay"]) for n in song_plan.notes(loaded, found, "chh")] == [(3, 154)]
    song = song_plan.song(loaded, found, [], rate=96000, save="x", renders=[])
    assert (song["lpb"], song["patterns"], song["lines"]) == (12, [{"lines": 60}], 60)
    straight = score.load_text(SHUFFLE)
    assert (song_plan.lpb(straight), song_plan.pattern_lines(straight)) == (4, 64)


@pytest.mark.lua
@pytest.mark.req("REQ-BEN-13")
def test_the_tool_builds_a_triplet_song(tmp_path: Path) -> None:
    loaded = score.load_text(TRIPLETS)
    hat, bell = tmp_path / "hat.wav", tmp_path / "bell.wav"
    hat.write_bytes(b"x")
    bell.write_bytes(b"x")
    tracks = [song_plan.Track("chh", str(hat), 1.0), song_plan.Track("bell", str(bell), 1.0)]
    song = song_plan.song(loaded, score.events(loaded), tracks, rate=96000, save="x", renders=[])
    path = tmp_path / "plan.lua"
    path.write_text(luadata.document(song), "utf-8")

    built = lua.run("build", str(path))

    assert (built["bpm"], built["lpb"]) == (120, 12)
    assert built["patterns"] == [192, 60]  # 5 bars and a tail, 4 bars a pattern
    notes = [(n["track"], n["line"], n["delay"]) for n in built["notes"]]
    assert (2, 8, 164) in notes  # the bell's third pulse, leaning late
    assert (2, 0, 0) in notes and (2, 192, 0) in notes  # bar 5 starts the second pattern
    assert (1, 3, 154) in notes  # a swung sixteenth


# --- sampled synths (REQ-REN-09) ------------------------------------------------------

ACID = """
id = "M"
bpm = 120
bars = 1

[voices.bass]
notes  = "C2 C2 C3 C3 F1 F1 F2 F1 G1 A1 G2 G1 C2 C2 C3 C2"
gate   = "x  .  x  -  x  .  .  .  x  x  .  .  .  .  .  ."
accent = ".  .  X  .  .  .  .  .  .  .  .  .  .  .  .  ."
slide  = ".  .  .  .  .  .  .  .  S  .  .  .  .  .  .  ."
sound = { synth = "mph_bass" }
"""


@pytest.mark.req("REQ-REN-09")
def test_each_key_plays_the_nearest_sample() -> None:
    assert song_plan.key_ranges([36]) == [(0, 119)]
    assert song_plan.key_ranges([36, 24, 29]) == [(0, 26), (27, 32), (33, 119)]
    assert song_plan.key_ranges([24, 25]) == [(0, 24), (25, 119)]


@pytest.mark.req("REQ-REN-09")
def test_a_glide_covers_its_interval_in_the_synths_glide_time() -> None:
    line_s = 0.0625  # 120 BPM at 8 lines a beat: a tick is 1/16 of that
    assert song_plan.glide_speed(12, 0.05, line_s) == 15  # 192 sixteenths over 12.8 ticks
    assert song_plan.glide_speed(-12, 0.05, line_s) == 15  # down as fast as up
    assert song_plan.glide_speed(2, 0.001, line_s) == 32  # under a tick: all in one
    assert song_plan.glide_speed(0, 0.05, line_s) == 1  # the same note: the slowest glide
    assert song_plan.glide_speed(48, 0.0, line_s) == 0xFF  # no glide time: at once
    assert song_plan.glide_speed(48, 0.001, line_s) == 0xFF  # as fast as 0Gxx goes


@pytest.mark.req("REQ-REN-09")
def test_melodic_notes_carry_accents_glides_and_note_offs() -> None:
    loaded = score.load_text(ACID)
    assert (song_plan.lpb(loaded), song_plan.seconds_per_line(loaded)) == (8, 0.0625)
    families = (
        song_plan.Family((song_plan.Zone("c2.wav", 24),)),
        song_plan.Family((song_plan.Zone("c3.wav", 36),), accent=True),
    )
    synth = song_plan.Synth(families, 0.02, 0.05)
    found = song_plan.melodic_notes(
        loaded, score.events(loaded), song_plan.Track("bass", "", 1.0, synth=synth)
    )
    shown = [
        (n["line"], n.get("note", "off" if n.get("off") else None), n.get("sound"), n.get("glide"))
        for n in found
    ]
    assert shown == [
        (0, 24, None, None),
        (1, "off", None, None),  # a plain note's gate: half a sixteenth
        (4, 36, 1, None),  # accented, and held through "-": the next note ends it
        (8, 17, None, None),
        (9, "off", None, None),
        (16, 19, None, None),  # slid: held its whole step, tied into the next
        (18, 21, None, song_plan.glide_speed(2, 0.05, 0.0625)),  # glides, no new note
        (19, "off", None, None),
    ]
    # A synth with no accent samples plays every note from its one instrument.
    plain = song_plan.Track("bass", "", 1.0, synth=replace(synth, families=families[:1]))
    notes = song_plan.melodic_notes(loaded, score.events(loaded), plain)
    assert not any(n.get("sound") for n in notes)


LEAD = """
[voices.lead]
notes  = "C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3"
gate   = "x  .  .  .  x  .  .  .  x  .  .  .  x  .  .  ."
accent = "X  .  .  .  .  .  .  .  .  .  .  .  .  .  .  ."
sound = { synth = "mph_acid" }
"""


@pytest.mark.req("REQ-REN-09")
def test_accent_instruments_come_after_every_track() -> None:
    loaded = score.load_text(ACID + LEAD)
    synth = song_plan.Synth(
        (
            song_plan.Family((song_plan.Zone("a.wav", 24),)),
            song_plan.Family((song_plan.Zone("b.wav", 36),), accent=True),
        )
    )
    tracks = [
        song_plan.Track("bass", "", 1.0, synth=synth),
        song_plan.Track("lead", "", 1.0, synth=synth),
    ]
    song = song_plan.song(loaded, score.events(loaded), tracks, rate=48000, save="x", renders=[])
    found = cast("list[dict[str, Any]]", song["tracks"])
    planned = [(t["instrument"], [m["instrument"] for m in t.get("more", [])]) for t in found]
    assert (planned, song["instruments"]) == ([(1, [3]), (2, [4])], 4)
    assert [t["more"][0]["name"] for t in found] == ["bass accent", "lead accent"]
    assert "mix" not in song  # no mix and no sidechain: no mixer to build


@pytest.mark.req("REQ-REN-09")
def test_samples_lowered_to_full_scale_get_their_gain_back_on_their_volume() -> None:
    loaded = score.load_text(ACID + LEAD)
    zones = (song_plan.Family((song_plan.Zone("a.wav", 24),)),)
    tracks = [
        song_plan.Track("bass", "", 0.25, synth=song_plan.Synth(zones, boost=7.5)),
        song_plan.Track("lead", "", 0.25, synth=song_plan.Synth(zones)),
    ]
    song = song_plan.song(loaded, score.events(loaded), tracks, rate=48000, save="x", renders=[])
    found = cast("list[dict[str, Any]]", song["tracks"])
    assert [t["volume"] for t in found] == [1.875, 0.25]  # 0.25 x 7.5, and 0.25 as it was


@pytest.mark.lua
@pytest.mark.req("REQ-REN-01")
def test_the_tool_adds_tracks_before_the_master(tmp_path: Path) -> None:
    # A new song has fewer tracks than a track's voices; a track added at the
    # master would be a send track, so the tool adds them at the front.
    hat = tmp_path / "hat.wav"
    hat.write_bytes(b"x")
    track: dict[str, luadata.Data] = {
        "sample": str(hat),
        "volume": 1.0,
        "transpose": 0,
        "fine_tune": 0,
        "slices": [],
    }
    plan: dict[str, luadata.Data] = {
        "bpm": 120,
        "lpb": 4,
        "lines": 16,
        "patterns": [{"lines": 16}],
        "rate": 48000,
        "save": "x",
        "renders": [],
        "tracks": [{**track, "name": f"voice {n}", "notes": []} for n in range(1, 15)],
    }
    path = tmp_path / "plan.lua"
    path.write_text(luadata.document(plan), "utf-8")
    built = lua.run("build", str(path))
    names = [(t["name"], t["type"]) for t in built["mixer"]]
    assert names == [*((f"voice {n}", 1) for n in range(1, 15)), ("Master", 2)]


# --- plug-in instruments (REQ-REN-13) --------------------------------------------------

CHORDS = """
id = "P"
bpm = 120
bars = 1

[voices.keys]
notes = "C4 C4 C4 C4 F4 F4 F4 F4 G4 G4 G4 G4 C4 C4 C4 C4"
gate  = "x  -  -  -  x  .  .  .  x  .  .  .  .  .  .  ."
chord = [0, 4, 7]
sound = { synth = "mph_stab" }

[voices.hat]
grid = "x . . . x . . . x . . . x . . ."
sound = { role = "hat" }
"""

VST3 = "Audio/Generators/VST3/ABCDEF019182FAEB566D624153675854"  # the fake's Surge XT
AU = "Audio/Generators/AU/aumu:SgXT:VmbA"


def _shown(found: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [(n["line"], n["delay"], n["column"], n.get("note", "off")) for n in found]


@pytest.mark.req("REQ-REN-13")
def test_a_plug_in_plays_midi_notes_legato_where_they_tie() -> None:
    loaded = score.load_text(ACID)
    found = cast(
        "list[dict[str, Any]]", song_plan.plugin_notes(loaded, score.events(loaded), "bass")
    )
    assert _shown(found) == [
        (0, 0, 1, 36),  # C2 is MIDI's 36, as Renoise sends a plug-in its notes
        (1, 0, 1, "off"),  # a plain note's gate: half a sixteenth
        (4, 0, 1, 48),  # held through "-": the next note, in the same column, ends it
        (8, 0, 1, 29),
        (9, 0, 1, "off"),
        (16, 0, 1, 31),  # slid into the next note...
        (18, 0, 2, 33),  # ...which starts in the other column...
        (18, 1, 1, "off"),  # ...before this one ends, so the two overlap
        (19, 0, 2, "off"),
    ]
    # Velocity is how a plug-in hears an accent: the plain notes are hit softer.
    assert [n["volume"] for n in found if "note" in n] == [0x60, 0x80, 0x60, 0x60, 0x60]
    assert not any("glide" in n for n in found)  # 0Gxx moves samples, not plug-ins
    assert song_plan.note_columns(loaded, score.events(loaded), "bass") == 2


@pytest.mark.req("REQ-REN-13")
def test_a_plug_in_plays_a_chord_side_by_side_and_a_hit_at_middle_c() -> None:
    loaded = score.load_text(CHORDS)
    found = score.events(loaded)
    keys = cast("list[dict[str, Any]]", song_plan.plugin_notes(loaded, found, "keys"))
    # Renoise sends a plug-in a note's value as its MIDI number, so C4, E4 and G4
    # go in as MIDI's 60, 64 and 67 (C-5, E-5 and G-5 in Renoise), a column each.
    assert _shown(keys) == [
        (0, 0, 1, 60),
        (0, 0, 2, 64),
        (0, 0, 3, 67),
        (8, 0, 1, 65),  # the next chord ends the held one, column by column
        (8, 0, 2, 69),
        (8, 0, 3, 72),
        (9, 0, 1, "off"),
        (9, 0, 2, "off"),
        (9, 0, 3, "off"),
        (16, 0, 1, 67),
        (16, 0, 2, 71),
        (16, 0, 3, 74),
        (17, 0, 1, "off"),
        (17, 0, 2, "off"),
        (17, 0, 3, "off"),
    ]
    assert song_plan.note_columns(loaded, found, "keys") == 3
    # A drum voice's hits play middle C, MIDI's 60, in one column, each let go a
    # sixteenth note later, as the Surge XT lab plays a hit.
    hat = song_plan.plugin_notes(loaded, found, "hat")
    held = song_plan.notes(loaded, found, "hat", held_s=loaded.beat_s / 4)
    assert hat == [n if n.get("off") else {**n, "note": 60} for n in held]
    assert [(n["line"], n.get("off", False)) for n in hat] == [
        (0, False), (2, True), (8, False), (10, True), (16, False), (18, True), (24, False),
        (26, True),
    ]  # fmt: skip
    assert song_plan.note_columns(loaded, found, "hat") == 1
    # A tied chord takes twice its notes' columns, and a track has 12.
    wide = score.load_text(
        ACID.replace('sound = { synth = "mph_bass" }', "chord = [0, 2, 4, 5, 7, 9, 11]")
    )
    with pytest.raises(ValueError, match="needs 14 note columns; a track has 12"):
        song_plan.note_columns(wide, score.events(wide), "bass")


@pytest.mark.req("REQ-REN-15")
def test_a_plug_in_voices_notes_move_by_its_transpose() -> None:
    # A patch made to sound two octaves under the keys it's played on (Surge XT's
    # Bass N4) is played two octaves up: every note moves, its hits too, and the
    # note-offs stay where they were.
    loaded = score.load_text(CHORDS)
    found = score.events(loaded)
    up = song_plan.Plugin("Surge XT", transpose=24)
    tracks = [song_plan.Track(name, "", 1.0, plugin=up) for name in ("keys", "hat")]
    song = song_plan.song(loaded, found, tracks, rate=48000, save="x", renders=[])
    keys, hat = cast("list[dict[str, Any]]", song["tracks"])
    as_written = cast("list[dict[str, Any]]", song_plan.plugin_notes(loaded, found, "keys"))
    assert _shown(keys["notes"]) == [
        (line, delay, column, note if note == "off" else note + 24)
        for line, delay, column, note in _shown(as_written)
    ]
    assert [n.get("note", "off") for n in hat["notes"]] == [84, "off"] * 4  # MIDI's C6, not C4
    assert [n["line"] for n in hat["notes"]] == [0, 2, 8, 10, 16, 18, 24, 26]
    assert "transpose" not in keys["plugin"]  # the notes move, the plug-in doesn't
    down = cast("list[dict[str, Any]]", song_plan.plugin_notes(loaded, found, "keys", -12))
    assert [n["note"] for n in down[:3]] == [48, 52, 55]  # MIDI's C3, E3 and G3


def _surge(values: dict[str, float]) -> str:
    """A patch as the fake Surge XT keeps it as a VST3, by its parameters'
    storage names: a choice's number, else a 0 to 1 value."""
    lines = [
        f'<{k} type="0" value="{v}" />' if isinstance(v, int) else f'<{k} type="2" value="{v}" />'
        for k, v in values.items()
    ]
    xml = '<patch revision="21"><meta name="mph" /><parameters>' + "".join(lines) + "</parameters>"
    return base64.b64encode(surge.Patch(xml + "</patch>").state()).decode()


def _plugin_song(tmp_path: Path, keys: song_plan.Plugin, hat: song_plan.Plugin) -> Path:
    loaded = score.load_text(CHORDS)
    tracks = [
        song_plan.Track("keys", "", 0.5, plugin=keys),
        song_plan.Track("hat", "", 2.0, plugin=hat),
    ]
    song = song_plan.song(loaded, score.events(loaded), tracks, rate=48000, save="x", renders=[])
    path = tmp_path / "plan.lua"
    path.write_text(luadata.document(song), "utf-8")
    return path


@pytest.mark.req("REQ-REN-13")
def test_a_plug_in_voice_plans_its_plug_in_patch_and_settings() -> None:
    loaded = score.load_text(CHORDS)
    plugin = song_plan.Plugin(
        "Surge XT", "VST3", "c3Vi", (song_plan.Setting("A Filter 1 Cutoff", 1000.0, "Hz"),)
    )
    tracks = [song_plan.Track("keys", "", 0.5, plugin=plugin)]
    song = song_plan.song(loaded, score.events(loaded), tracks, rate=48000, save="x", renders=[])
    (keys,) = cast("list[dict[str, Any]]", song["tracks"])
    assert keys["plugin"] == {
        "name": "Surge XT",
        "kind": "VST3",
        "chunk": "c3Vi",
        "settings": [{"name": "A Filter 1 Cutoff", "value": 1000.0, "unit": "Hz"}],
    }
    assert (keys["volume"], keys["columns"], song["instruments"]) == (0.5, 3, 1)
    assert "zones" not in keys  # nothing sampled from SuperCollider
    plain = song_plan.song(
        loaded,
        score.events(loaded),
        [song_plan.Track("keys", "", 1.0, plugin=song_plan.Plugin("Surge XT"))],
        rate=48000,
        save="x",
        renders=[],
    )
    assert cast("list[dict[str, Any]]", plain["tracks"])[0]["plugin"] == {
        "name": "Surge XT",
        "settings": [],
    }


@pytest.mark.req("REQ-REN-13")
def test_a_song_with_a_plug_in_starts_with_a_lead_in_of_whole_bars() -> None:
    loaded = score.load_text(CHORDS)
    surge = [song_plan.Track("keys", "", 1.0, plugin=song_plan.Plugin("Surge XT"))]
    sampled = [song_plan.Track("keys", "/s/keys.wav", 1.0)]

    def planned(text: str, tracks: list[song_plan.Track]) -> dict[str, Any]:
        found = score.load_text(text)
        return song_plan.song(found, score.events(found), tracks, rate=48000, save="x", renders=[])

    # Surge XT loses the notes that start in a render's first moments (Dean's
    # Mac, 2026-12-05): the music starts after at least two seconds, in bars.
    song = planned(CHORDS, surge)
    assert song["lead"] == {"lines": 32, "name": "lead-in"}  # a bar at 8 lines a beat
    assert song_plan.lead_in_s(song) == 2.0
    assert song["patterns"] == song_plan.patterns(loaded, cast("int", song["lines"]))
    faster = planned(CHORDS.replace("bpm = 120", "bpm = 150"), surge)
    assert (
        song_plan.lead_in_bars(score.load_text(CHORDS.replace("bpm = 120", "bpm = 150"))),
        song_plan.lead_in_s(faster),
    ) == (2, 3.2)
    # Samples play from a render's first sample, so a song of them needs none.
    assert "lead" not in planned(CHORDS, sampled)
    assert song_plan.lead_in_s(planned(CHORDS, sampled)) == 0.0


@pytest.mark.lua
@pytest.mark.req("REQ-REN-13")
def test_the_tool_loads_a_plug_in_its_patch_and_its_settings(tmp_path: Path) -> None:
    patch = _surge({"a_osc1_type": 1, "a_amp_eg_release": 0.6})
    cutoff = song_plan.Setting("A Filter 1 Cutoff", 1000.0, "Hz")
    keys = song_plan.Plugin("Surge XT", "VST3", patch, (cutoff,), describe=True)
    built = lua.run("build", str(_plugin_song(tmp_path, keys, song_plan.Plugin("surge xt", "AU"))))

    assert "error" not in built
    first, second = built["instrument_states"]
    assert (first["plugin"]["path"], second["plugin"]["path"]) == (VST3, AU)
    assert first["plugin"]["chunk"] == patch  # the patch went in whole
    shows = first["plugin"]["shows"]
    assert shows["A Osc 1 Type"] == "Sine"  # from the patch
    assert shows["A Amp EG Release"] == "870.6 ms"
    assert float(shows["A Filter 1 Cutoff"].split()[0]) == pytest.approx(1000, rel=0.02)
    assert shows["B Osc 1 Type"] == "Classic"  # left as the patch had it
    assert "chunk" not in second["plugin"]  # no patch: the plug-in keeps its own
    assert (first["plugin"]["volume"], second["plugin"]["volume"]) == (0.5, 2.0)
    assert [t["note_columns"] for t in built["tracks"]] == [3, 1]
    # A bar of nothing first, a pattern of its own, before the music's.
    assert (built["patterns"], built["pattern_names"]) == ([32, 48], ["lead-in", ""])
    notes = [(n["track"], n["line"] - 32, n["column"], n["note"]) for n in built["notes"]]
    assert {(1, 8, 1, 65), (1, 8, 2, 69), (1, 8, 3, 72), (1, 9, 3, 120)} <= set(notes)
    assert (2, 8, 1, 60) in notes  # a hit plays middle C, MIDI's 60 (C-5)
    assert min(line for _, line, _, _ in notes) == 0  # the music starts after the lead-in
    plugins = built["shown"]["plugins"]
    # Renoise names an instrument after the plug-in it loads; the tool names
    # it after its voice again.
    assert [(p["track"], p["instrument"], p["path"], p["volume"]) for p in plugins] == [
        ("keys", "keys", VST3, 0.5),
        ("hat", "hat", AU, 2.0),
    ]
    listed = {p["name"]: p["shows"] for p in plugins[0]["parameters"]}
    assert listed == shows  # every parameter, as it shows once the patch is in
    assert plugins[0]["listed"] == {
        "name": "VST3: Surge Synth Team: Surge XT",
        "short_name": "Surge XT",
    }
    # Asked to, it first reports what each parameter shows across its range.
    described = {p["name"]: p["shows"] for p in built["described"][VST3]}
    assert described["A Osc 1 Type"] == ["Classic", "Classic", "Alias"]
    assert len(described) == 40 and AU not in built["described"]
    # Its preset data holds the state it has now: the patch, and the setting on it.
    chunk = plugins[0]["preset"].split("<ParameterChunk>")[1].split("</ParameterChunk>")[0]
    assert chunk.startswith("<![CDATA[") and chunk.endswith("]]>")  # as Renoise keeps it
    now = surge.find(chunk).patch
    assert (surge.name(now), surge.value(now, "a_osc1_type")) == ("mph", "1")
    assert float(surge.value(now, "a_filter1_cutoff") or 0) == pytest.approx(0.5709, abs=0.002)


@pytest.mark.lua
@pytest.mark.req("REQ-REN-13")
def test_a_plug_in_or_parameter_renoise_lacks_fails_naming_look_alikes(tmp_path: Path) -> None:
    both = "AU: Surge Synth Team: Surge XT, VST3: Surge Synth Team: Surge XT"
    hat = song_plan.Plugin("Surge XT")
    built = lua.run("build", str(_plugin_song(tmp_path, song_plan.Plugin("Surge XX"), hat)))
    assert built["error"] == f"keys: Renoise has no plug-in Surge XX (it has {both})"
    built = lua.run("build", str(_plugin_song(tmp_path, song_plan.Plugin("Surge XT", "VST"), hat)))
    assert built["error"] == f"keys: Renoise has no plug-in Surge XT as VST (it has {both})"
    wrong = song_plan.Plugin(
        "Surge XT",
        settings=(
            song_plan.Setting("A Osc 1 Typo", "Sine"),
            song_plan.Setting("A Osc 2 Type", "Theremin"),
        ),
    )
    built = lua.run("build", str(_plugin_song(tmp_path, wrong, hat)))
    assert built["error"].splitlines() == [
        # Of its 40 parameters, those sharing the most words with the one asked for.
        "keys: no parameter called A Osc 1 Typo"
        " (it has 40, among them A Osc 1 Type, A Osc 1 Pitch, A Osc 1 Retrigger,"
        " A Osc 1 Unison Detune)",
        "keys: A Osc 2 Type never shows Theremin",
    ]


def _recipe(*turns: tuple[str, float, str], types: int = 1) -> song_plan.Plugin:
    """Surge XT given a patch, then the knobs a lab recipe turned, each by its raw value."""
    patch = _surge({"a_osc1_type": 0, "a_amp_eg_release": 0.6})
    settings = tuple(song_plan.Setting(name, raw, "raw", shows) for name, raw, shows in turns)
    return song_plan.Plugin("Surge XT", "VST3", patch, settings, types=types)


SINE = ("A Osc 1 Type", 1 / 11, "sine")  # in any case
DETUNE = ("A Osc 1 Unison Detune", 0.25, "25.00 cents")
CUTOFF = ("A Filter 1 Cutoff", 0.4375, "367.3 Hz")  # a digit short of what it shows


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
def test_a_recipe_turns_the_types_then_the_rest_once_a_block_has_played(tmp_path: Path) -> None:
    keys = _recipe(SINE, DETUNE, CUTOFF)
    built = lua.run("build", str(_plugin_song(tmp_path, keys, song_plan.Plugin("Surge XT"))))

    # Once Surge XT takes the patch, its knobs are new objects, as in Renoise: the
    # bridge kept their places and asked for them again (renoise-check, 2026-12-04).
    assert "error" not in built
    first, second = built["instrument_states"]
    # Kept playing while it was set up, so it took the knobs, then suspended
    # as Renoise had it: kept playing, it rendered a hair differently each time.
    assert (first["plugin"]["auto_suspend"], second["plugin"]["auto_suspend"]) == (True, True)
    shows = first["plugin"]["shows"]
    assert (shows["A Osc 1 Type"], shows["A Osc 1 Unison Detune"]) == ("Sine", "25.00 cents")
    assert (shows["A Filter 1 Cutoff"], shows["A Amp EG Release"]) == ("367.33 Hz", "870.6 ms")
    # The patch went in, then Sine's own oscillator settings with the type, then the knobs.
    chunk = built["shown"]["plugins"][0]["preset"]
    now = surge.find(chunk.split("<ParameterChunk>")[1].split("</ParameterChunk>")[0]).patch
    assert (surge.name(now), surge.value(now, "a_osc1_type")) == ("mph", "1")
    assert surge.value(now, "a_osc1_param2") == "1"  # Sine's FM behaviour, where Classic has 0.5
    assert float(surge.value(now, "a_osc1_unison_detune") or 0) == pytest.approx(0.25)


@pytest.mark.lua
@pytest.mark.req("REQ-REN-15")
def test_a_knob_that_does_not_show_what_its_recipe_says_fails_the_build(tmp_path: Path) -> None:
    # Taken for one lot, the type takes effect on the block after the detune, which it undoes.
    late = _recipe(SINE, DETUNE, ("A Filter 1 Cutoff", 0.4375, "233.08 Hz"), types=0)
    built = lua.run("build", str(_plugin_song(tmp_path, late, song_plan.Plugin("Surge XT"))))
    assert built["error"].splitlines() == [
        "keys: A Osc 1 Unison Detune shows 10.00 cents, not 25.00 cents",
        "keys: A Filter 1 Cutoff shows 367.33 Hz, not 233.08 Hz",
    ]
