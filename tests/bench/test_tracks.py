"""Arranged scores: sections, clips of a recording and excerpts (spec/components/tracks.md).

A small track, eight bars at 120 BPM over a recording of noise, runs through
the score rules, the Renoise plan, the Lua build and both engines' fakes, so
CI covers REQ-TRK-01 to 04 without real apps. The remix scores themselves
(spec/tracks/love-train.md) load here too, and their blocks are checked
against the whole track.
"""

from __future__ import annotations

import math
import shutil
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile

from mph.bench import audio, checks, ideas, kit, render, sc, scmix, score
from mph.bench.score import Clip, Play, Section
from mph.catalogue import db
from mph.renoise import bridge, luadata
from mph.renoise import plan as song_plan
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.fake_sc import _playbuf
from tests.bench.test_render import add_sample, cfg_for, renoise_ready, runner
from tests.fakes import FakeRunner
from tests.renoise import lua

FAKE_HASH = "ab" * 32  # a recording that only has to be pinned, not found
INTRO = '{ name = "Intro", bars = [1, 2], play = ["kick", "hat"] }'
TRACK = """
id = "BM-TT"
title = "A test track"
bpm = 120
bars = 8
swing = 0.58
sections = [
  {intro},
  {{ name = "Drop", bars = [3, 4], play = ["song:a"] }},
  {{ name = "Drop", bars = [5, 6], play = ["song", "kick"] }},
  {{ name = "Out", bars = [7, 8], play = ["kick", "hat", "song:b"] }},
]

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = {{ role = "kick" }}

[voices.hat]
grid = "x x x x x x x x x x x x x x x x"
sound = {{ role = "hat" }}
humanise = 0.1

[voices.song]
sound = {{ role = "track", hash = "{song}", why = "a recording to cut" }}

[voices.song.clips]
a = [1, 4]
b = [9, 10]
c = [5, 6]
"""
SONG_SECONDS = 24.0  # 12 bars: clip b, bars 9 and 10, ends at 20 s
SONG_TOP_HZ = 2000.0  # the test song is noise below this


def track_text(song: str = FAKE_HASH, intro: str = INTRO) -> str:
    return TRACK.format(song=song, intro=intro)


def track(song: str = FAKE_HASH, intro: str = INTRO) -> score.Score:
    return score.load_text(track_text(song, intro))


def changed(old: str, new: str, song: str = FAKE_HASH) -> score.Score:
    text = track_text(song)
    assert old in text, old
    return score.load_text(text.replace(old, new))


def bar_of(event: score.Event, voice: score.Voice) -> int:
    return event.step // voice.steps + 1


def own(found: list[score.Event], voice: str) -> list[score.Event]:
    return [e for e in found if e.voice == voice]


def shifted(found: list[score.Event], bars: int, steps: int, bar_s: float) -> list[score.Event]:
    """The track's notes as a block that starts ``bars`` bars in plays them: a
    note nudged early can't start before the block's bar 1 (REQ-BEN-20)."""
    out: list[score.Event] = []
    for e in found:
        on_step = e.time_s - e.offset_s - bars * bar_s
        at = max(on_step + e.offset_s, 0.0)
        moved = replace(e, step=e.step - bars * steps, time_s=at, offset_s=at - on_step)
        out.append(*rounded([moved]))
    return out


def rounded(found: list[score.Event]) -> list[score.Event]:
    return [replace(e, time_s=round(e.time_s, 9), offset_s=round(e.offset_s, 9)) for e in found]


# --- sections (REQ-TRK-01) -----------------------------------------------------------------


@pytest.mark.req("REQ-TRK-01")
def test_sections_say_which_voices_play_in_which_bars() -> None:
    loaded = track()
    assert [(s.name, s.first, s.last) for s in loaded.sections] == [
        ("Intro", 1, 2),
        ("Drop", 3, 4),
        ("Drop", 5, 6),
        ("Out", 7, 8),
    ]
    found = score.events(loaded)
    kick, hat = loaded.voice("kick"), loaded.voice("hat")
    assert sorted({bar_of(e, kick) for e in own(found, "kick")}) == [1, 2, 5, 6, 7, 8]
    assert sorted({bar_of(e, hat) for e in own(found, "hat")}) == [1, 2, 7, 8]
    # The patterns run on underneath: the hats come back in bar 7 with the
    # velocities and humanising they have there when every bar plays.
    every_bar = score.events(replace(loaded, sections=()))
    assert own(found, "hat") == [e for e in own(every_bar, "hat") if bar_of(e, hat) in (1, 2, 7, 8)]


@pytest.mark.req("REQ-TRK-01")
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("bars = [3, 4]", "bars = [4, 4]", "'Drop' starts at bar 4, .* should start at bar 3"),
        ("bars = [3, 4]", "bars = [2, 4]", "'Drop' starts at bar 2, .* should start at bar 3"),
        ("bars = [7, 8]", "bars = [7, 7]", "the sections end at bar 7, not 8"),
        ('play = ["song", "kick"]', 'play = ["song", "snare"]', "names an unknown voice 'snare'"),
        ('play = ["song", "kick"]', 'play = ["kick", "kick"]', "lists a voice twice"),
        ('{ name = "Out", ', '{ name = " ", ', "section 4 needs a name, its bars and the voices"),
        ("bars = [7, 8]", "bars = [8, 7]", "section 4 \\(Out\\) needs a first and last bar"),
        ('play = ["song", "kick"]', 'play = "kick"', "section 3: play lists voice names"),
    ],
)
def test_sections_follow_each_other_and_name_their_voices(old: str, new: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        changed(old, new)


# --- clips (REQ-TRK-02) --------------------------------------------------------------------


@pytest.mark.req("REQ-TRK-02")
def test_a_section_cues_a_clip_that_plays_until_something_stops_it() -> None:
    loaded = track()
    # a plays on through the section that lists the song on its own; b is cut by the end.
    assert score.plays(loaded) == [Play("song", 0, 3, 4), Play("song", 1, 7, 2)]
    clips = [e for e in score.events(loaded) if e.voice == "song"]
    assert [(e.time_s, e.velocity, e.length_s, e.clip) for e in clips] == [
        (4.0, 1.0, 8.0, 1),
        (12.0, 1.0, 4.0, 2),
    ]
    left_out = changed('play = ["song", "kick"]', 'play = ["kick"]')
    assert score.plays(left_out)[0] == Play("song", 0, 3, 2)  # a section left it out
    recued = changed('play = ["song", "kick"]', 'play = ["song:c", "kick"]')
    assert score.plays(recued)[:2] == [Play("song", 0, 3, 2), Play("song", 2, 5, 2)]
    longer = changed("b = [9, 10]", "b = [9, 12]")
    assert score.plays(longer)[-1] == Play("song", 1, 7, 2)  # the end of the score
    # Its place in the recording: bar 1 starts at the first sample, or at bar_one_s.
    song = loaded.voice("song")
    assert score.clip_start_s(loaded, song, song.clips[1]) == 16.0
    later = replace(song, bar_one_s=0.5)
    assert score.clip_start_s(loaded, later, song.clips[1]) == 16.5


@pytest.mark.req("REQ-TRK-02")
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (', hash = "' + FAKE_HASH + '"', "", "a clip voice pins its recording by its hash"),
        ("[voices.song.clips]", "humanise = 0.1\n[voices.song.clips]", "takes no notes, veloc"),
        ("[voices.song.clips]", 'grid = "x"\n[voices.song.clips]', "exactly one of grid, pul"),
        ("[voices.song.clips]", "bar_one_s = -1.0\n[voices.song.clips]", "bar_one_s can't be"),
        ("c = [5, 6]", '"c:d" = [5, 6]', "a clip's name can't hold ':'"),
        ("c = [5, 6]", "c = [6, 5]", "voice song, clip c needs a first and last bar"),
        ('play = ["kick", "hat"]', 'play = ["kick:a", "hat"]', "cues 'a' on kick, which plays no"),
        ('play = ["song:a"]', 'play = ["song:z"]', "cues 'z', which isn't one of song's clips"),
        ('play = ["song:a"]', 'play = ["song"]', "'Drop' lets song carry on, .* like song:a"),
        ("[voices.kick]", '[voices.kick]\nchokes = ["song"]', "kick chokes song, but a clip"),
    ],
)
def test_clip_voices_play_their_recording_as_it_is(old: str, new: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        changed(old, new)


@pytest.mark.req("REQ-TRK-02")
def test_clips_need_sections_and_get_no_synth_kit_take() -> None:
    text = track_text()
    plain = text[: text.index("sections = [")] + text[text.index("[voices.kick]") :]
    with pytest.raises(score.ScoreError, match="sections cue clips, so song needs sections"):
        score.load_text(plain)
    with pytest.raises(score.ScoreError, match="clips names bars, like"):
        score.load_text(text[: text.index("[voices.song.clips]")] + "clips = 4\n")
    assert [v.name for v in score.all_variants(track())] == ["renoise", "supercollider"]


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = db.connect(tmp_path / "data" / db.FILENAME)
    yield connection
    connection.close()


def add_song(
    conn: sqlite3.Connection,
    tmp_path: Path,
    bpm: str = "120",
    seconds: float = SONG_SECONDS,
    leftovers_db: float | None = None,
) -> str:
    """A recording of noise in the catalogue: every bar of it sounds different.
    It stays below 2 kHz, as most of a song's energy does, where the engine's
    resampling follows it closely. With ``leftovers_db``, bar 4 holds only
    bright noise that much below bar 1, as a stem holds leftovers between
    lines."""
    tags = [("bpm", bpm)] if bpm else []
    name = f"Song {bpm or 'untimed'}.wav"
    found = add_sample(
        conn, tmp_path / "lib", name, tags, form="track", seconds=seconds, noise=True
    )
    path = tmp_path / "lib" / name
    signal, rate = soundfile.read(str(path), dtype="float64")
    spectrum = np.fft.rfft(signal)
    spectrum[np.fft.rfftfreq(len(signal), 1 / rate) > SONG_TOP_HZ] = 0
    signal = np.fft.irfft(spectrum, len(signal))
    if leftovers_db is not None:
        bar = 2 * rate
        bright = np.random.default_rng(4).uniform(-1, 1, bar)
        level = audio.rms(signal[:bar]) * 10 ** (leftovers_db / 20)
        signal[3 * bar : 4 * bar] = bright * level / audio.rms(bright)
    soundfile.write(str(path), signal, rate, subtype="PCM_16")
    return found


@pytest.mark.req("REQ-TRK-02")
def test_a_clip_voice_takes_its_recording_or_stops(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    song = add_song(conn, tmp_path)
    chosen = {c.voice: c for c in kit.choose(track(song), conn, data)}
    assert (chosen["song"].digest, chosen["song"].bpm) == (song, 120.0)
    assert chosen["song"].reason == "picked: a recording to cut"
    assert chosen["kick"].synthdef == "mph_kick"  # the kit searches and falls back as ever
    with pytest.raises(kit.KitError, match="plays clips of abababababab, which isn't in the cat"):
        kit.choose(track(), conn, data)
    with pytest.raises(kit.KitError, match=f"{song[:12]}, which needs the catalogue"):
        kit.choose(track(song), None, data)
    untimed = add_song(conn, tmp_path, bpm="")
    with pytest.raises(kit.KitError, match="has no known tempo to place its clips by"):
        kit.choose(track(untimed), conn, data)


@pytest.mark.req("REQ-TRK-02")
def test_clips_play_at_the_recordings_tempo_and_inside_it(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    fast = track(add_song(conn, tmp_path, bpm="121"))
    with pytest.raises(sc.RenderError, match="never stretched, so the score must be 121 BPM, not"):
        render.clip_rates(fast, kit.choose(fast, conn, data))
    short = add_song(conn, tmp_path, bpm="120.004", seconds=16.0)  # 8 bars, a hair off 120
    inside = changed("b = [9, 10]", "b = [7, 8]", short)
    assert render.clip_rates(inside, kit.choose(inside, conn, data)) == {"song": 44100}
    past = track(short)
    with pytest.raises(
        sc.RenderError, match=r"clip b runs to 20.00 s, past the end .* \(16.00 s\)"
    ):
        render.clip_rates(past, kit.choose(past, conn, data))


# --- excerpts (REQ-TRK-03) -----------------------------------------------------------------


@pytest.mark.req("REQ-TRK-03")
def test_an_excerpt_plays_the_tracks_own_bars() -> None:
    whole = track()
    part = score.excerpt(whole, 4, 7, id="BM-TT-X", title="Bars 4-7")
    assert (part.id, part.title, part.bars, part.lead_bars) == ("BM-TT-X", "Bars 4-7", 4, 3)
    assert part.excerpt == score.Excerpt("BM-TT", 4, 7)
    assert part.sections == (
        Section("Drop", 1, 1, ("song:a from bar 2",)),  # a is playing: cued from where it is
        Section("Drop", 2, 3, ("song", "kick")),
        Section("Out", 4, 4, ("kick", "hat", "song:b")),
    )
    # Only the clips it plays, in the order it cues them; c never plays here.
    assert part.voice("song").clips == (Clip("a from bar 2", 2, 4), Clip("b", 9, 10))
    assert score.plays(part) == [Play("song", 0, 1, 3), Play("song", 1, 4, 1)]
    # Each pattern plays exactly what the track plays in those bars.
    steps, bar_s = whole.voice("kick").steps, whole.bar_s
    for name in ("kick", "hat"):
        voice = whole.voice(name)
        inside = [e for e in own(score.events(whole), name) if 4 <= bar_of(e, voice) <= 7]
        assert rounded(own(score.events(part), name)) == shifted(inside, 3, steps, bar_s)
    resting = score.excerpt(whole, 1, 2, id="BM-TT-I")
    assert resting.voice("song").clips == (Clip("a", 1, 4),)  # still a clip voice, resting
    assert score.plays(resting) == []
    assert score.all_variants(part) == score.all_variants(whole)


@pytest.mark.req("REQ-TRK-03")
def test_only_the_tracks_own_bars_shape_an_excerpts_hash() -> None:
    def cut(loaded: score.Score) -> str:
        return score.excerpt(loaded, 4, 7, id="BM-TT-X").digest()

    before = cut(track())
    assert cut(track(intro=INTRO.replace('"kick", "hat"', '"kick"'))) == before
    assert cut(changed("c = [5, 6]", "c = [3, 4]")) == before
    assert cut(changed("b = [9, 10]", "b = [10, 11]")) != before
    assert cut(changed('play = ["kick", "hat", "song:b"]', 'play = ["kick", "song:b"]')) != before
    assert score.excerpt(track(), 4, 6, id="BM-TT-X").digest() != before


@pytest.mark.req("REQ-TRK-03")
@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('id = "X"\nbpm = 120\nexcerpt = { of = "BM-LTDJ-05", bars = [1, 4] }', "can't set bpm"),
        ('id = "X"\nexcerpt = { bars = [1, 4] }', 'needs an id, and excerpt = { of = "<id>"'),
        ('excerpt = { of = "BM-LTDJ-05", bars = [1, 4] }', "needs an id"),
        ('id = "X"\nexcerpt = { of = "BM-LTDJ-05", bars = [4] }', "X: the excerpt needs a first"),
        ('id = "X"\nexcerpt = { of = "BM-LTDJ-05", bars = [230, 250] }', "aren't all in BM-LTD"),
        ('id = "X"\nexcerpt = { of = "BM-LTDJ-01", bars = [1, 4] }', "BM-LTDJ-01 is an excerpt"),
        ('id = "X"\nexcerpt = { of = "BM-NONE", bars = [1, 4] }', "no score for BM-NONE"),
    ],
)
def test_an_excerpt_names_its_track_and_bars_and_nothing_else(text: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        score.load_text(text)


BLOCKS = {  # block: (its bars of the whole track, what its clips play, as (voice, clip, bar, bars))
    "BM-LTDJ-01": (
        (25, 52),
        [
            ("vox", "teaser", 4, 2),
            ("vox", "horn-1", 10, 4),
            ("vox", "verse-1a", 16, 4),
            ("vox", "verse-1b", 20, 4),
            ("vox", "verse-1c", 24, 4),
            ("vox", "pre-1", 28, 1),
            ("siren", "horn-1", 10, 4),
        ],
    ),
    "BM-LTDJ-02": (
        (53, 80),
        [
            ("vox", "pre-1 from bar 49", 1, 7),
            ("vox", "hook-1a", 8, 4),
            ("vox", "hook-1b", 12, 4),
            ("vox", "hook-1c", 16, 4),
            ("vox", "vamp", 20, 9),
        ],
    ),
    "BM-LTDJ-03": (
        (97, 128),
        [
            ("vox", "pre-2 from bar 123", 1, 7),
            ("vox", "hook-2a", 8, 4),
            ("vox", "horn-2", 14, 4),
            ("vox", "hook-2b", 20, 4),
            ("vox", "hook-2c", 24, 4),
            ("vox", "hook-1a", 28, 4),
            ("siren", "horn-2", 14, 4),
        ],
    ),
    "BM-LTDJ-04": (
        (173, 204),
        [
            ("vox", "adlib-3 from bar 151", 1, 3),
            ("vox", "tag", 8, 6),
            ("vox", "horn-2", 22, 4),
            ("vox", "hook-1a", 28, 4),
            ("siren", "horn-2", 22, 4),
        ],
    ),
}


def _cued(loaded: score.Score) -> list[tuple[str, str, int, int]]:
    return [
        (p.voice, loaded.voice(p.voice).clips[p.clip].name, p.bar, p.bars)
        for p in score.plays(loaded)
    ]


@pytest.mark.req("REQ-TRK-03")
@pytest.mark.req("REQ-TRK-07")
@pytest.mark.parametrize("block", sorted(BLOCKS))
def test_remix_ones_blocks_are_cut_from_the_whole_track(block: str) -> None:
    whole, part = score.load("BM-LTDJ-05"), score.load(block)
    (first, last), cues = BLOCKS[block]
    assert part.excerpt == score.Excerpt("BM-LTDJ-05", first, last)
    assert (part.bars, part.lead_bars, part.bpm, part.swing, part.rate) == (
        last - first + 1,
        first - 1,
        120,
        0.55,
        48000,
    )
    assert part.project == whole.project == "Love Train remix 1: Detroit x Jersey"
    assert _cued(part) == cues
    steps, bar_s = 16, whole.bar_s
    track_plays, block_plays = score.events(whole), score.events(part)  # 8 minutes: once each
    for voice in (v for v in whole.voices if not v.clips):
        inside = [e for e in own(track_plays, voice.name) if first <= bar_of(e, voice) <= last]
        assert rounded(own(block_plays, voice.name)) == shifted(inside, first - 1, steps, bar_s)


@pytest.mark.req("REQ-TRK-02")
@pytest.mark.req("REQ-TRK-07")
def test_remix_ones_whole_track_weaves_the_vocals_and_horn_through_new_parts() -> None:
    whole = score.load("BM-LTDJ-05")
    assert (whole.bars, whole.bpm, whole.rate, whole.swing, len(whole.sections)) == (
        240,
        120,
        48000,
        0.55,
        22,
    )
    assert whole.length_s == 481.0  # 8:00 and the tail
    # Nothing of the original's band plays: the only recordings are two stems.
    vox, siren = whole.voice("vox"), whole.voice("siren")
    assert [v.name for v in whole.voices if v.clips] == ["vox", "siren"]
    assert vox.sound.hash.startswith("c2b24168a2cb") and siren.sound.hash.startswith("4ed4ea4d21f7")
    cued = _cued(whole)
    assert [(v, bar) for v, clip, bar, _ in cued if clip.startswith("horn")] == [
        ("vox", 34), ("vox", 110), ("vox", 194), ("siren", 34), ("siren", 110), ("siren", 194),
    ]  # fmt: skip
    assert len([c for c in cued if c[0] == "vox" and not c[1].startswith("horn")]) == 28
    # Each line moves by an even number of bars, so it stays on the chords it was sung on.
    for play in score.plays(whole):
        clip = whole.voice(play.voice).clips[play.clip]
        assert (play.bar - clip.first) % 2 == 0, clip.name
    assert whole.mixed and whole.sidechain is not None
    # A take per software (REQ-BEN-07): Renoise builds it with its own mixer (REQ-REN-10).
    assert [v.name for v in score.all_variants(whole)] == ["renoise", "supercollider"]


# --- sections in Renoise (REQ-TRK-04) ------------------------------------------------------


@pytest.mark.req("REQ-TRK-04")
def test_each_section_starts_a_named_pattern() -> None:
    loaded = track()
    lines = song_plan.lines_for(loaded.length_s, song_plan.seconds_per_line(loaded))
    assert song_plan.patterns(loaded, lines) == [
        {"lines": 32, "section": "Intro"},
        {"lines": 32, "section": "Drop"},
        {"lines": 32, "section": "Drop"},
        {"lines": 32, "section": "Out"},
        {"lines": 8},  # the tail
    ]
    long = replace(loaded, sections=(replace(loaded.sections[0], last=6), loaded.sections[3]))
    found = song_plan.patterns(long, lines)
    assert found[:3] == [
        {"lines": 64, "section": "Intro"},
        {"lines": 32},
        {"lines": 32, "section": "Out"},
    ]
    plain = score.load("BM-DRUM-02")
    assert all("section" not in p for p in song_plan.patterns(plain, 200))


@pytest.mark.req("REQ-TRK-04")
def test_a_clip_is_one_note_and_a_clip_cut_short_gets_a_note_off() -> None:
    loaded = track()
    notes = song_plan.notes(loaded, score.events(loaded), "song")
    assert notes == [
        {"line": 32, "delay": 0, "volume": 128, "clip": 1},
        {"line": 96, "delay": 0, "volume": 128, "clip": 2},
    ]
    left_out = changed('play = ["song", "kick"]', 'play = ["kick"]')
    offs = [n for n in song_plan.notes(left_out, score.events(left_out), "song") if n.get("off")]
    assert offs == [{"line": 64, "delay": 0, "volume": 0, "off": True}]
    part = score.excerpt(loaded, 4, 7, id="BM-TT-X")
    ends = song_plan.notes(part, score.events(part), "song")
    assert [(n["line"], n.get("clip"), n.get("off")) for n in ends] == [
        (0, 1, None),
        (48, 2, None),
        (64, None, True),  # b stops with the excerpt, not in its tail
    ]
    too_many = song_plan.Track("song", "", 1.0, clips=tuple(("x.wav", str(n)) for n in range(73)))
    with pytest.raises(ValueError, match="song has 73 clips; a Renoise instrument fits 72"):
        song_plan.song(loaded, score.events(loaded), [too_many], rate=48000, save="x", renders=[])


def _build(tmp_path: Path, loaded: score.Score, tracks: list[song_plan.Track]) -> dict[str, object]:
    song = song_plan.song(loaded, score.events(loaded), tracks, rate=48000, save="x", renders=[])
    path = tmp_path / "plan.lua"
    path.write_text(luadata.document(song), "utf-8")
    built: dict[str, object] = lua.run("build", str(path))
    return built


def _files(tmp_path: Path, *names: str) -> list[str]:
    paths = []
    for name in names:
        path = tmp_path / name
        path.write_bytes(b"x")
        paths.append(str(path))
    return paths


@pytest.mark.lua
@pytest.mark.req("REQ-TRK-02")
@pytest.mark.req("REQ-TRK-04")
def test_the_tool_names_sections_and_puts_each_clip_on_its_own_key(tmp_path: Path) -> None:
    loaded = track()
    kick, hat, a, b, c = _files(tmp_path, "kick.wav", "hat.wav", "a.wav", "b.wav", "c.wav")
    clips = ((a, "a"), (b, "b"), (c, "c"))
    tracks = [
        song_plan.Track("kick", kick, 1.0),
        song_plan.Track("hat", hat, 1.0),
        song_plan.Track("song", "", 0.5, clips=clips),
    ]
    built = _build(tmp_path, loaded, tracks)
    assert built["patterns"] == [32, 32, 32, 32, 8]
    assert built["sections"] == [
        {"position": 1, "line": 0, "name": "Intro"},
        {"position": 2, "line": 32, "name": "Drop"},
        {"position": 3, "line": 64, "name": "Drop"},
        {"position": 4, "line": 96, "name": "Out"},
    ]
    song = built["tracks"][2]  # type: ignore[index]
    assert song["zones"] == [
        {
            "name": name,
            "sample": path,
            "base_note": key,
            "note_range": [key, key],
            "volume": 0.5,
            "autoseek": True,
            "autofade": True,
        }
        for (path, name), key in zip(clips, (48, 49, 50), strict=True)
    ]
    notes = [(n["line"], n["note"]) for n in built["notes"] if n["track"] == 3]  # type: ignore[attr-defined]
    assert notes == [(32, 48), (96, 49)]  # C-4 cues a, C#4 cues b
    # The template song's clip track loads nothing: clips have no templates.
    empty = _build(tmp_path, loaded, [song_plan.Track("song", "", 1.0, clips=())])
    assert not empty["tracks"][0]["zones"]  # type: ignore[index]


# --- both engines --------------------------------------------------------------------------


def _scores(monkeypatch: pytest.MonkeyPatch, song: str) -> dict[str, score.Score]:
    whole = track(song)
    found = {
        "BM-TT": whole,
        "BM-TT-X": score.excerpt(whole, 4, 7, id="BM-TT-X"),
        "BM-TT-Y": score.excerpt(whole, 3, 4, id="BM-TT-Y"),  # clips only: the kit rests
    }
    monkeypatch.setattr(render, "load", found.__getitem__)
    return found


def _measured(report: dict[str, object]) -> dict[str, dict[str, object]]:
    return {m["name"]: m for m in report["measurements"]}  # type: ignore[attr-defined]


OFFSET = "clips: song worst offset from the recording (ms)"
MATCH = "clips: song worst match to the recording (dB left after cancelling)"


@pytest.mark.req("REQ-TRK-02")
@pytest.mark.req("REQ-TRK-03")
@pytest.mark.parametrize("benchmark_id", ["BM-TT", "BM-TT-X", "BM-TT-Y"])
def test_supercollider_plays_clips_from_the_recording(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, benchmark_id: str
) -> None:
    _scores(monkeypatch, add_song(conn, tmp_path))
    cfg = cfg_for(tmp_path)
    outcome = render.run(benchmark_id, cfg, runner(), conn, engine="supercollider")
    report = outcome.report
    failures = [m for m in _measured(report).values() if not m["passed"]]
    assert failures == []
    assert _measured(report)[OFFSET]["value"] <= 0.1  # type: ignore[operator]
    assert _measured(report)[MATCH]["value"] <= -40  # type: ignore[operator]
    song = next(k for k in report["kit"] if k["voice"] == "song")  # type: ignore[attr-defined]
    assert (song["sound"], song["gain_db"], song["why"]) == (
        "Song 120.wav",
        0.0,
        "picked: a recording to cut",
    )
    if benchmark_id == "BM-TT":
        assert report["sections"][1] == {"name": "Drop", "bars": [3, 4]}  # type: ignore[index]
    else:
        assert report["excerpt"]["of"] == "BM-TT"  # type: ignore[index]


LATE_S = 294 / 44100  # 6.67 ms: whole samples at 44.1 and 48 kHz, as an engine's error is


@pytest.mark.req("REQ-TRK-02")
@pytest.mark.parametrize(
    ("moved_s", "failing"),
    [(2.0, MATCH), (LATE_S, OFFSET)],  # the next bar of the recording; a cue 6.67 ms off
)
def test_a_clip_from_the_wrong_place_fails_its_check(
    conn: sqlite3.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    moved_s: float,
    failing: str,
) -> None:
    _scores(monkeypatch, add_song(conn, tmp_path))
    right = score.clip_start_s
    monkeypatch.setattr(sc, "clip_start_s", lambda s, v, c: right(s, v, c) + moved_s)
    outcome = render.run("BM-TT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    found = _measured(outcome.report)
    assert not outcome.passed
    assert not found[failing]["passed"]
    if failing == OFFSET:
        assert found[OFFSET]["value"] == pytest.approx(1000 * LATE_S, abs=0.01)
        assert found[MATCH]["passed"]  # the right bars, just late


@pytest.mark.req("REQ-TRK-02")
@pytest.mark.parametrize(("leftovers_db", "passes"), [(-40.0, True), (0.0, False)])
def test_faint_leftovers_are_judged_against_the_line_they_follow(
    conn: sqlite3.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    leftovers_db: float,
    passes: bool,
) -> None:
    # Clip a ends on bar 4 of the recording, which holds only bright noise. The
    # engine's cubic resampling follows it less closely than the song (white
    # noise keeps about -11 dB after cancelling). Faint, that is far below the
    # cue's loudest stretch, so it passes; as loud as the song, it is heard.
    _scores(monkeypatch, add_song(conn, tmp_path, leftovers_db=leftovers_db))
    outcome = render.run("BM-TT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    found = _measured(outcome.report)
    assert found[OFFSET]["passed"]  # lined up either way
    assert found[MATCH]["passed"] is passes
    assert "the cue at bar 3" in str(found[MATCH]["note"])  # clip a, cued at bar 3


@pytest.mark.lua
@pytest.mark.req("REQ-TRK-02")
@pytest.mark.req("REQ-TRK-03")
@pytest.mark.req("REQ-TRK-04")
def test_renoise_cuts_each_clip_once_and_plays_it_from_one_note(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _scores(monkeypatch, add_song(conn, tmp_path))
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    cut: dict[str, soundfile._SoundFileInfo] = {}  # work/ is cleared once a render is done
    cut_clips = render.cut_clips

    def cut_and_look(setup: render.Setup) -> dict[str, list[Path]]:
        found = cut_clips(setup)
        cut.update(
            {str(p.relative_to(setup.folder)): soundfile.info(str(p)) for p in found["song"]}
        )
        return found

    monkeypatch.setattr(render, "cut_clips", cut_and_look)
    outcome = render.run("BM-TT", cfg, runner(), conn, home=home, clock=fake.clock())
    assert outcome.report["engine"] == "renoise"
    assert [m for m in _measured(outcome.report).values() if not m["passed"]] == []
    main, templates = fake.performed[0]["songs"]
    assert [p.get("section") for p in main["patterns"]] == ["Intro", "Drop", "Drop", "Out", None]
    song = main["tracks"][2]
    assert (song["sample"], [c["name"] for c in song["clips"]]) == ("", ["a", "b", "c"])
    assert [Path(c["file"]) for c in song["clips"]] == [
        outcome.folder / "work" / "clips" / "song" / f"0{n}.wav" for n in (1, 2, 3)
    ]
    sizes = [(c.samplerate, c.frames, c.subtype) for c in cut.values()]
    assert sizes == [(44100, bars * 2 * 44100, "FLOAT") for bars in (4, 2, 2)]  # a, b, c
    assert templates["tracks"][2]["clips"] == []  # nothing to load where nothing plays
    # Renoise gets time for every second it renders: the warm-up, two mixes and a
    # stem per voice of the song, then the templates' warm-up and a render for
    # each voice that has templates (the kick and the hat; the clips have none).
    song_s, template_s = 136 * 0.125, templates["lines"] * 0.125
    expected = render.RENOISE_TIMEOUT_S + 6 * song_s + 3 * template_s
    assert render.renoise_timeout_s(fake.performed[0]) == pytest.approx(expected)
    # An excerpt's song holds only the clips it plays.
    part = render.run("BM-TT-X", cfg, runner(), conn, home=home, clock=fake.clock())
    assert [m for m in _measured(part.report).values() if not m["passed"]] == []
    clips = fake.performed[1]["songs"][0]["tracks"][2]["clips"]
    assert [c["name"] for c in clips] == ["a from bar 2", "b"]


@pytest.mark.req("REQ-TRK-01")
def test_a_template_render_ignores_sections(tmp_path: Path) -> None:
    loaded = track()
    found = score.events(loaded)
    templates = render.template_events(loaded, found)
    assert {e.voice for e in templates} == {"kick", "hat"}  # clips are checked another way
    solo = render.template_score(loaded, templates)
    assert (solo.sections, solo.lead_bars) == ((), 0)
    assert render.template_score(loaded, []).tail_s == render.TEMPLATE_GAP_S


@pytest.mark.req("REQ-TRK-02")
def test_a_silent_stem_cancels_nothing_so_its_clip_fails() -> None:
    wanted = np.ones((100, 1), np.float32)
    lag, left, level = audio.aligned(np.zeros((1000, 2), np.float32), wanted, 400, 10)
    assert (left, level) == (0.0, -math.inf)
    found = checks.clips("song", [(3, 1000 * lag / 48000, left, level)])
    assert [(c.value, c.passed) for c in found][1] == (0.0, False)
    assert checks.clips("song", []) == []  # a clip voice that rests has nothing to check


@pytest.mark.req("REQ-TRK-02")
def test_whats_left_is_measured_against_the_louder_stretch() -> None:
    rng = np.random.default_rng(3)
    wanted = rng.standard_normal((4800, 1)).astype(np.float32)
    stem = np.zeros((8000, 2), np.float32)
    stem[400:5200] = wanted + 0.1 * rng.standard_normal((4800, 2))  # 20 dB of something else

    def left(against: np.ndarray | None) -> float:
        lag, found, level = audio.aligned(stem, wanted, 400, 10, against=against)
        assert (lag, round(level, 1)) == (0, 0.0)
        return found

    assert left(None) == pytest.approx(-20, abs=0.3)
    assert left(10 * wanted) == pytest.approx(-40, abs=0.3)  # a stretch 20 dB louder
    assert left(0.1 * wanted) == left(None)  # never against anything quieter than itself


@pytest.mark.req("REQ-TRK-02")
def test_a_window_that_ends_as_a_line_starts_lines_up_where_it_is(tmp_path: Path) -> None:
    # A 150 Hz voice comes in near the end of a check window, over faint
    # leftovers, as a sung line does. Matched by size, the window lined up one
    # pitch period (6.7 ms) late, where the voice is louder: block 1 of remix
    # 1's second version, 2026-11-14. Matched by shape, it lines up where it is.
    native, rate = 44100, 48000
    t = np.arange(2 * native) / native
    rise = np.clip((t - 0.95) / 0.02, 0, 1) ** 2
    voice = 0.3 * rise * sum(np.sin(2 * np.pi * 150 * k * t + k) / k for k in range(1, 40))
    faint = 10 ** (-45 / 20) * np.random.default_rng(7).uniform(-1, 1, len(t))
    path = tmp_path / "line.wav"
    soundfile.write(str(path), faint + voice, native, subtype="FLOAT")
    recording, _ = audio.read(path)
    cue = native // 2  # the cue starts 0.5 s in, so the voice comes in 0.45 s into it
    stem = _playbuf(np.repeat(recording, 2, axis=1), cue, rate, native / rate)
    window = audio.excerpt_at(path, native, cue + round(0.02 * native), native // 2, rate)
    lag, left, level = audio.aligned(stem, window, round(0.02 * rate), round(0.01 * rate))
    assert lag == 0
    assert left < -30
    assert level == pytest.approx(0, abs=0.1)


@pytest.mark.req("REQ-TRK-03")
def test_chokes_and_humanising_rest_with_their_voices() -> None:
    # The first departure: the strings, the shaker and the horn; the kit and the hats rest.
    block = score.excerpt(score.load("BM-LTDJ-05"), 33, 36, id="BM-LTDJ-X")
    found = score.events(block)
    assert {e.voice for e in found} == {"strings_a", "strings_b", "shaker", "vox", "siren"}
    silent = {v.name: np.zeros((48000, 2), np.float32) for v in block.voices}
    assert checks.chokes(block, found, silent, {}, 48000) == []
    resting = score.excerpt(track(), 3, 4, id="BM-TT-Y")
    assert checks.humanise(resting, {"kick": [], "hat": []}) == []


@pytest.mark.req("REQ-TRK-03")
def test_any_score_can_be_excerpted() -> None:
    whole = score.load("BM-DRUM-02")
    part = score.excerpt(whole, 2, whole.bars, id="BM-DRUM-02-X")
    assert (part.sections, part.lead_bars, part.bars) == ((), 1, whole.bars - 1)
    later = [e for e in score.events(whole) if e.time_s >= whole.bar_s - 1e-9]
    assert rounded(score.events(part)) == sorted(
        shifted(later, 1, 16, whole.bar_s), key=lambda e: (e.time_s, e.voice)
    )


@pytest.mark.req("REQ-TRK-03")
def test_the_listing_reads_the_track_specs(tmp_path: Path) -> None:
    found = {benchmark: project for benchmark, _, project in ideas.specced()}
    assert found["BM-LTDJ-05"] == found["BM-LTDJ-01"] == "Love Train remix 1: Detroit x Jersey"
    assert "BM-DRUM-02" in found
    assert ideas.specced(tmp_path / "missing.md") == []


# --- stems keep their recording's tempo and licence (REQ-TRK-05) -------------------------


def add_stem(conn: sqlite3.Connection, data: Path, song: str, part: str = "vocals") -> str:
    """A stem of ``song`` in the cache, recorded as Demucs' work: no tempo of its own."""
    row = conn.execute(
        "SELECT s.location, f.rel_path FROM source_file f JOIN source s ON s.id = f.source_id "
        "WHERE f.asset_hash = ?",
        (song,),
    ).fetchone()
    signal, rate = soundfile.read(str(Path(row[0]) / row[1]), dtype="float32", always_2d=True)
    digest = f"{abs(hash(song + part)):064x}"[:64]
    path = data / "cache" / digest[:2] / f"{digest}.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(str(path), np.repeat(signal, 2, axis=1) * 0.5, rate, subtype="FLOAT")
    with conn:
        conn.execute(
            "INSERT INTO asset (hash, bytes, container, sample_rate, channels, duration_s, "
            "origin) VALUES (?, 1, 'wav', ?, 2, ?, 'derivative')",
            (digest, rate, len(signal) / rate),
        )
        conn.execute(
            "INSERT OR IGNORE INTO recipe VALUES ('stems-1', 'stems', 1, '{}')",
        )
        conn.execute(
            "INSERT INTO derivation VALUES (?, 'stems-1', ?, '2026-11-14T00:00:00Z')",
            (digest, f'["{song}"]'),
        )
    return digest


@pytest.mark.req("REQ-TRK-05")
def test_a_stem_plays_at_its_recordings_tempo(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    song = add_song(conn, tmp_path)
    stem = add_stem(conn, data, song)
    chosen = {c.voice: c for c in kit.choose(track(stem), conn, data)}
    assert (chosen["song"].digest, chosen["song"].bpm) == (stem, 120.0)
    # It has its recording's licence too: on Dean's Mac a stem of a private
    # recording was listed as "unknown" (2026-11-14).
    assert chosen["song"].licence == "commercial-pack"
    _scores(monkeypatch, stem)
    outcome = render.run("BM-TT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    assert [m for m in _measured(outcome.report).values() if not m["passed"]] == []
    # A stem of a recording with no tempo has none either.
    untimed = add_stem(conn, data, add_song(conn, tmp_path, bpm=""), part="other")
    with pytest.raises(kit.KitError, match="has no known tempo to place its clips by"):
        kit.choose(track(untimed), conn, data)


# --- a track's own rate (REQ-TRK-06) ------------------------------------------------------


@pytest.mark.req("REQ-TRK-06")
def test_a_track_can_render_at_a_rate_of_its_own(tmp_path: Path) -> None:
    own_rate = changed("bars = 8", "bars = 8\nrate = 48000")
    assert own_rate.rate == 48000 and track().rate == 0
    assert own_rate.digest() != track().digest()
    cfg = cfg_for(tmp_path, rate=96000)
    assert render.production_rate(cfg, own_rate) == 48000
    assert render.production_rate(cfg, track()) == 96000
    low = changed("bars = 8", "bars = 8\nrate = 44100")
    with pytest.raises(sc.RenderError, match="44100 Hz, below the delivery rate \\(48000 Hz\\)"):
        render.production_rate(cfg, low)
    with pytest.raises(score.ScoreError, match=r"rate is one of 44100, 48000, .* not 22050"):
        changed("bars = 8", "bars = 8\nrate = 22050")


@pytest.mark.req("REQ-TRK-06")
def test_a_take_at_the_tracks_rate_needs_no_conversion(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    song = add_song(conn, tmp_path)
    whole = changed("bars = 8", "bars = 8\nrate = 48000", song)
    monkeypatch.setattr(render, "load", lambda _: whole)
    outcome = render.run("BM-TT", cfg_for(tmp_path, rate=96000), runner(), conn, home=tmp_path)
    assert outcome.report["production_rate"] == 48000
    assert audio.info(outcome.folder / "master.wav")[0] == 48000
    assert [m for m in _measured(outcome.report).values() if not m["passed"]] == []


def _headers(made: FakeRunner) -> dict[str, str]:
    """Each scsynth pass's file, and the kind of file it asked for."""
    runs = [argv for argv, _ in made.calls if "-N" in argv]
    return {Path(argv[argv.index("-N") + 3]).name: argv[-2] for argv in runs}


@pytest.mark.req("REQ-TRK-06")
def test_a_pass_that_a_wav_cant_hold_is_an_rf64(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """scsynth cuts a WAV short at 4 GB without a word (Linux, 2026-12-22)."""
    acid_clave = score.load("BM-ACL-05")  # 38 voices for 5:30
    layout = scmix.Layout(acid_clave)
    assert not layout.fits(48000)
    assert layout.wav_bytes(48000) == pytest.approx(5.6e9, rel=0.01)
    assert replace(layout, master_only=True).fits(48000)
    # The same take, with room for its passes in a WAV and without: the same files.
    made = {}
    for holds in (scmix.MAX_WAV_BYTES, 10_000_000):  # a pass of BM-SC-01 is 30 MB
        monkeypatch.setattr(scmix, "MAX_WAV_BYTES", holds)
        ran = runner()
        cfg = cfg_for(tmp_path / str(holds))
        outcome = render.run("BM-SC-01", cfg, ran, None, variant="supercollider")
        assert outcome.passed
        made[holds] = (_headers(ran), sorted(outcome.folder.rglob("*.wav")))
    (small, whole), (big, apart) = made.values()
    assert set(small.values()) == {"WAV"}
    assert {name for name, kind in big.items() if kind == "RF64"} >= {"render.wav", "dry.wav"}
    assert big["probe-acid.wav"] == "WAV"
    assert [f.name for f in whole] == [f.name for f in apart]
    assert {"acid.wav", "pad.wav", "kick.wav", "master.wav"} <= {f.name for f in whole}
    assert all(a.read_bytes() == b.read_bytes() for a, b in zip(whole, apart, strict=True))


@pytest.mark.req("REQ-TRK-06")
def test_a_pass_the_disk_has_no_room_for_stops_before_it_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=50_000_000))
    ran = runner()
    says = r"BM-SC-01 needs 0\.1 GB of disk to render its 10 channels at 48000 Hz, and 0\.1 GB is"
    with pytest.raises(sc.RenderError, match=says):  # 60 MB: its pass, and its parts beside it
        render.run("BM-SC-01", cfg_for(tmp_path), ran, None, variant="supercollider")
    assert "render.wav" not in _headers(ran)


# --- cues inside a section (REQ-TRK-07) ---------------------------------------------------


CUES = "[voices.song.clips]"


def cued(cues: str, song: str = FAKE_HASH, intro: str = INTRO) -> score.Score:
    text = track_text(song, intro)
    return score.load_text(text.replace(CUES, f"cues = {cues}\n{CUES}"))


@pytest.mark.req("REQ-TRK-07")
def test_a_clip_voice_cues_clips_at_any_bar_its_section_lists_it() -> None:
    loaded = cued('[[6, "c"]]')
    assert loaded.voice("song").cues == ((6, "c"),)
    # a plays from bar 3 until the cue at 6; c until the next section cues b.
    assert score.plays(loaded) == [
        Play("song", 0, 3, 3),
        Play("song", 2, 6, 1),
        Play("song", 1, 7, 2),
    ]
    # A section may list the voice alone while nothing plays, if a cue falls inside it.
    intro = INTRO.replace('"kick", "hat"', '"kick", "hat", "song"')
    early = cued('[[2, "c"]]', intro=intro)
    assert score.plays(early)[0] == Play("song", 2, 2, 1)
    with pytest.raises(score.ScoreError, match="'Intro' lets song carry on, but none of its clips"):
        track(intro=intro)
    # An excerpt keeps the cues in its bars, counted from its first bar.
    part = score.excerpt(loaded, 4, 7, id="BM-TT-X")
    assert part.voice("song").cues == ((3, "c"),)
    assert [(part.voice("song").clips[p.clip].name, p.bar, p.bars) for p in score.plays(part)] == [
        ("a from bar 2", 1, 2),
        ("c", 3, 1),
        ("b", 4, 1),
    ]
    assert score.excerpt(loaded, 7, 8, id="BM-TT-Z").voice("song").cues == ()


@pytest.mark.req("REQ-TRK-07")
@pytest.mark.parametrize(
    ("cues", "message"),
    [
        ('[[1, "c"]]', "cues 'c' at bar 1, but section 'Intro' leaves song out"),
        ('[[3, "c"]]', "section 'Drop' already cues 'a' there"),
        ('[[5, "c"], [5, "a"]]', "cues two clips in one bar"),
        ('[[5, "z"]]', "cues 'z', which isn't one of its clips"),
        ('[[9, "c"]]', "cues 'c' at bar 9, outside its 8 bars"),
        ("[5]", "cues lists \\[bar, clip\\] pairs"),
        ('[["5", "c"]]', "cues lists \\[bar, clip\\] pairs"),
        ('"c"', "cues lists \\[bar, clip\\] pairs"),
    ],
)
def test_a_cue_names_a_clip_in_a_bar_its_voice_plays(cues: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        cued(cues)


@pytest.mark.req("REQ-TRK-07")
def test_only_clip_voices_take_cues() -> None:
    with pytest.raises(score.ScoreError, match="cue clips or phrases, so the voice needs some"):
        changed("[voices.kick]\n", '[voices.kick]\ncues = [[1, "a"]]\n')


# --- checking a cue where it sings (REQ-TRK-02) -------------------------------------------


@pytest.mark.req("REQ-TRK-02")
def test_a_cue_that_starts_in_silence_is_checked_where_it_sings(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The song is silent for the first beat of every clip, as a vocal line that
    # starts on beat 2 is; the check finds the singing, not the silence.
    song = add_song(conn, tmp_path)
    row = conn.execute("SELECT rel_path FROM source_file WHERE asset_hash = ?", (song,)).fetchone()
    path = tmp_path / "lib" / row[0]
    signal, rate = soundfile.read(str(path), dtype="float32")
    beat = rate // 2
    for bar in range(len(signal) // (4 * beat)):
        signal[bar * 4 * beat : bar * 4 * beat + beat] = 0.0
    soundfile.write(str(path), signal, rate, subtype="PCM_16")
    _scores(monkeypatch, song)
    outcome = render.run("BM-TT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    found = _measured(outcome.report)
    assert found[MATCH]["passed"] and found[OFFSET]["passed"]
    assert render._loudest(path, rate, 0, span=(0.02, 2.0), window=0.5, step=1 / 300) >= 0.5
