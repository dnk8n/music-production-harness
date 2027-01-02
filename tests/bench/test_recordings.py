"""Recordings a score plays: a tune on one recorded note (REQ-BEN-25), where in a
recording a sound starts and where it came from (REQ-BEN-16), and a break chopped
by the tempo its score gives, or by mph's own drums (REQ-BEN-05; all in
spec/components/benchmarks.md).

The choosing, the OSC mph sends and renders with the fake scsynth; the real
sampler and break are measured in ``test_real_supercollider.py``.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
import soundfile

from mph.bench import audio, commands, kit, render, sc, score
from mph.catalogue import db
from tests.bench.test_mix import args_of, started
from tests.bench.test_render import add_sample, cfg_for, renoise_ready, runner

RATE = 44100  # what add_sample writes
GONE = "ab" * 32  # a hash no catalogue here has
OTHER = "cd" * 32  # and another
TUNE = """
id = "BM-TUNE"
title = "A tune on one recorded note"
bpm = 120
bars = 1

[voices.kalimba]
notes  = "C5 C5 D#5 C5 G5 C5 A#4 C5 C5 C5 C5 C5 C5 C5 C5 C5"
accent = ".  .  .   .  X  .  .   .  .  .  .  .  .  .  .  ."
slide  = "S  .  .   .  .  .  .   .  .  .  .  .  .  .  .  ."
gate   = "x  x  x   .  x  .  x   .  x  .  .  .  x  .  .  ."
params = { release = 0.2 }
"""


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = db.connect(tmp_path / "data" / db.FILENAME)
    yield connection
    connection.close()


def fetched(conn: sqlite3.Connection, digest: str, remote_id: str) -> None:
    """Record a catalogued sound as a download of a Freesound one."""
    with conn:
        conn.execute("INSERT OR IGNORE INTO source VALUES ('freesound', 'remote', '', 'varies', 0)")
        conn.execute(
            "INSERT INTO download VALUES ('freesound', ?, ?, '', '', '', 'A thumb piano', 'maker', "
            "'cc0', '', '')",
            (remote_id, digest),
        )


def tune(digest: str, more: str = 'root = "C5"') -> score.Score:
    return score.load_text(
        f'{TUNE}sound = {{ role = "kalimba", hash = "{digest}", why = "one soft note", {more} }}\n'
    )


# --- a tune on one recorded note (REQ-BEN-25) ---------------------------------------------


@pytest.mark.req("REQ-BEN-25")
def test_a_recording_plays_the_notes_at_the_pitch_it_says_it_has(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    note = add_sample(conn, tmp_path / "lib", "Sansula.wav", [], freq=523.25)
    loaded = tune(note, 'root = "C5", cents = -3, start = 0.01')
    choices = kit.choose(loaded, conn, tmp_path / "data")
    (choice,) = choices
    assert (choice.synthdef, choice.is_sample, choice.in_place) == ("mph_sampler1", True, False)
    assert choice.params["root"] == pytest.approx(523.25 * 2 ** (-3 / 1200), abs=0.01)
    assert choice.params["start"] == 441  # frames of the recording
    plan = sc.Plan(loaded, choices, 48000, tmp_path / "defs")
    bundles = sc.build(plan, score.events(loaded))
    first, *_ = notes = [args_of(m) for m in started(bundles, "mph_sampler1")]
    assert (first["buf"], first["start"], first["release"]) == (0, 441.0, 0.2)
    assert first["freq"] == pytest.approx(523.25, abs=0.01)  # the synth plays it freq/root as fast
    assert max(n["freq"] for n in notes) == pytest.approx(783.99, abs=0.01)  # type: ignore[type-var]
    slid = [m for b in bundles for m in b.messages if m.address == "/n_set" and "freq" in m.args]
    assert len(slid) == 1  # the first note slides into the second, held on the same synth


@pytest.mark.req("REQ-BEN-25")
def test_a_tune_without_its_recording_plays_a_synth_and_never_searches(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    add_sample(conn, tmp_path / "lib", "Another Kalimba.wav", [("role", "kalimba")])  # who knows
    (choice,) = kit.choose(tune(GONE), conn, tmp_path / "data")  # what note that one is
    assert choice.synthdef == "mph_kalimba"
    assert choice.reason.endswith(f"the picked sound {GONE[:12]} isn't in the catalogue")
    assert not kit.covered(conn, tmp_path / "data", tune(GONE).voice("kalimba"))
    (bare,) = kit.choose(tune(GONE), None, tmp_path)
    assert bare.synthdef == "mph_kalimba" and bare.licence == kit.OWN


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.parametrize(
    ("more", "message"),
    [
        ("pick = 1", "needs its root, the note it sounds at"),
        ('root = "H5"', "not a note: 'H5'"),
        ('root = "C5", cents = 140', "up to 100 either way"),
        ("cents = 20", "cents and chord are counted from a recording's root: give one"),
        ("chord = [0, 3, 7]", "cents and chord are counted from a recording's root: give one"),
        ('root = "C5", chord = [0, 0]', "chord lists 1 to 8 different semitones"),
        ('root = "C5", chord = [0, 40]', "a chord's notes are -24 to 36 semitones away"),
        ('root = "C5", start = -1', "start is seconds from 0"),
        ('root = "C5", start = inf', "start is seconds from 0"),
        ('root = "C5", cents = nan', "up to 100 either way"),
        ('root = "C5", from = "Freesound"', 'like "freesound 331047", not'),
        ('root = "C5", bpm = 90', "a sound's bpm is for a break that is chopped"),
        ('root = "C5", start = 2, end = 1.5', "end is where a note on the recording ends"),
        ('root = "C5", end = inf', "end is where a note on the recording ends"),
        ("end = 1.5", "end is for notes on a recording, so give its root"),
    ],
)
def test_mistakes_with_a_recorded_note_are_explained(more: str, message: str) -> None:
    with pytest.raises(score.ScoreError, match=message):
        tune(GONE, more)


@pytest.mark.req("REQ-BEN-25")
def test_a_note_ends_where_its_piece_of_the_recording_does(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    """One sung line of a take with more of them: a note held longer than it lasts would
    go on into the next, and the sooner the higher it is, since it plays faster."""
    note = add_sample(conn, tmp_path / "lib", "Two lines.wav", [], freq=523.25)
    row = " ".join(["x", *["-"] * 7, "x", *["-"] * 7])  # two notes of a second each
    high = " ".join(["C5", *["-"] * 7, "C6", *["-"] * 7])

    def held(more: str) -> list[float]:
        loaded = score.load_text(
            f'id = "BM-LINE"\ntitle = "One line"\nbpm = 120\nbars = 1\n[voices.kalimba]\n'
            f'notes = "{high}"\ngate = "{row}"\nsound = {{ role = "kalimba", hash = "{note}", '
            f'why = "the first of two lines", root = "C5"{more} }}\n'
        )
        choices = kit.choose(loaded, conn, tmp_path / "data")
        bundles = sc.build(sc.Plan(loaded, choices, 48000, tmp_path / "defs"), score.events(loaded))
        starts = [b.time_s for b in bundles for m in b.messages if "mph_sampler1" in m.args]
        ends = [b.time_s for b in bundles for m in b.messages if m.args[1:] == ("gate", 0)]
        return [end - start for start, end in zip(starts, ends, strict=True)]

    assert held("") == pytest.approx([1.0, 1.0], abs=0.001)
    assert held(", start = 0.1, end = 0.9") == pytest.approx([0.8, 0.4], abs=0.001)
    assert held(", start = 0.1, end = 9") == pytest.approx([1.0, 1.0], abs=0.001)


@pytest.mark.req("REQ-BEN-25")
def test_a_drum_has_no_root_and_a_synth_no_recording() -> None:
    drum = 'id = "X"\nbpm = 120\nbars = 1\n[voices.tom]\ngrid = "x . . . x . . . x . . . x . . ."\n'
    pinned = f'hash = "{GONE}", why = "it", root = "C3"'
    with pytest.raises(score.ScoreError, match="a root is for a recording that plays notes"):
        score.load_text(f'{drum}sound = {{ role = "tom", {pinned} }}\n')
    with pytest.raises(score.ScoreError, match="are about a sound pinned by hash"):
        score.load_text(f'{drum}sound = {{ role = "tom", start = 0.2 }}\n')


@pytest.mark.req("REQ-BEN-25")
def test_a_take_with_another_recording_says_which_note_that_one_is() -> None:
    pinned = f'role = "kalimba", hash = "{GONE}", why = "it", root = "C5", cents = 8'
    take = f'sound = {{ {pinned} }}\n[variants.low.voices.kalimba.sound]\nhash = "{OTHER}"\n'
    with pytest.raises(score.ScoreError, match="variant low, voice kalimba: a recording that"):
        score.load_text(f"{TUNE}{take}")
    low, _ = score.variant_of(score.load_text(f'{TUNE}{take}root = "A4"\n'), "low")
    # In tune as it is: it isn't the first one that was 8 cents sharp.
    assert low.voice("kalimba").sound == score.Sound("kalimba", hash=OTHER, why="it", root="A4")


@pytest.mark.req("REQ-BEN-25")
def test_a_recorded_chord_that_isnt_here_is_played_note_by_note(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    here = add_sample(conn, tmp_path / "lib", "A minor.wav", [], freq=440)
    for shape, digest, sound, chord in (
        ("", here, {"synthdef": "mph_sampler1"}, ()),  # the recording is the chord
        ("", GONE, {"synthdef": "mph_keys", "params": {"chord": 0.0}}, (-5, 0, 3)),
        ("chord = [0, 12]", GONE, {"synthdef": "mph_keys"}, (-5, 0, 3, 7, 12, 15)),
    ):
        pin = f'hash = "{digest}", why = "it", root = "A4", chord = [-5, 0, 3]'
        text = TUNE.replace("kalimba", "keys").replace("params", f"{shape}\nparams")
        loaded = score.load_text(f'{text}sound = {{ role = "keys", {pin} }}\n')
        choices = kit.choose(loaded, conn, tmp_path / "data")
        assert {key: getattr(choices[0], key) for key in sound} == sound
        setup, *_ = render.prepare(cfg_for(tmp_path), runner(), loaded, choices, "supercollider")
        assert setup.score.voice("keys").chord == chord
    assert score.recorded(loaded.voice("keys").sound)["chord"] == (-5, 0, 3)  # it's in the hash


@pytest.mark.req("REQ-BEN-25")
def test_a_synth_in_place_of_a_stab_leaves_the_chord_to_the_score(tmp_path: Path) -> None:
    """Mph's rave stab is a chord by itself, so it plays one note where the score has
    the others; a voice that asks for it by name, or has no recording, gets it whole."""
    text = TUNE.replace("kalimba", "stab").replace("params", "chord = [0, 3, 7]\nparams")
    pinned = f'role = "stab", hash = "{GONE}", why = "one note", root = "F4"'
    for sound, alone in ((pinned, {"chord": 0.0}), ('role = "stab"', {})):
        loaded = score.load_text(f"{text}sound = {{ {sound} }}\n")
        choices = kit.choose(loaded, None, tmp_path)
        assert (choices[0].synthdef, choices[0].params) == ("mph_rave", alone)
        assert kit.voiced(loaded, choices) == loaded


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.req("REQ-BEN-09")
def test_a_tune_on_a_recording_passes_its_checks(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    note = add_sample(conn, tmp_path / "lib", "Sansula.wav", [], freq=523.25, seconds=1.0)
    monkeypatch.setattr(render, "load", lambda _: tune(note))
    outcome = render.run("BM-TUNE", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    measured = {m["name"]: m for m in outcome.report["measurements"]}  # type: ignore[attr-defined]
    assert [m for m in measured.values() if not m["passed"]] == []
    assert "slide: kalimba pitch error once a glide settles (cents)" in measured
    # It isn't made of one note's harmonics, so there is no aliasing to measure.
    assert not [name for name in measured if name.startswith("aliasing")]
    kalimba = outcome.report["kit"][0]  # type: ignore[index]
    assert kalimba["gain_db"] != 0  # levelled on a note it plays


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.req("REQ-BEN-10")
def test_only_supercollider_plays_a_tune_on_a_recording_so_far() -> None:
    track = score.load_text(
        TUNE.replace("bars = 1\n", 'bars = 1\nsections = [{ name = "All", bars = [1, 1], '
                     'play = ["kalimba"] }]\n')
        + f'sound = {{ role = "kalimba", hash = "{GONE}", why = "it", root = "C5" }}\n'
    )  # fmt: skip
    assert track.supercollider_only == "a recording played as an instrument"


# --- where a pinned sound starts and came from (REQ-BEN-16) -------------------------------


SHOUT = """
id = "BM-SHOUT"
title = "A word from a sentence"
bpm = 120
bars = 1
[voices.word]
grid = "x . . . x . . . x . . . x . . ."
"""


def word(digest: str, more: str, why: str = "its last word") -> score.Score:
    return score.load_text(
        f'{SHOUT}sound = {{ role = "vocal", hash = "{digest}", why = "{why}", {more} }}\n'
    )


@pytest.mark.req("REQ-BEN-16")
def test_a_pinned_sound_can_start_partway_into_its_recording(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = add_sample(conn, tmp_path / "lib", "A question.wav", [], seconds=1.0)
    loaded = word(line, "start = 0.25")
    (choice,) = kit.choose(loaded, conn, tmp_path / "data")
    assert choice.params == {"start": 11025.0, "attack": kit.START_FADE_S}  # no click
    # Its level is measured on what plays of it.
    cut = render._sound_file(choice, tmp_path / "staging")
    whole, rate = audio.read(Path(choice.path))
    heard, _ = audio.read(cut)
    assert rate == RATE and len(heard) == len(whole) - 11025
    assert np.allclose(heard[100:], whole[11125:], atol=1e-6) and abs(heard[0, 0]) < 1e-6
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run("BM-SHOUT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    assert [m for m in outcome.report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]
    assert loaded.digest() != word(line, "start = 0.5").digest()
    # Past its end there is nothing to play, whatever plays it.
    for late in (word(line, "start = 3"), tune(line, 'root = "C5", start = 3')):
        monkeypatch.setattr(render, "load", lambda _, late=late: late)
        with pytest.raises(sc.RenderError, match=r"starts 3.00 s into .* which is only 1.00 s"):
            render.run(late.id, cfg_for(tmp_path), runner(), conn, engine="supercollider")


@pytest.mark.req("REQ-BEN-16")
@pytest.mark.req("REQ-BEN-05")
def test_a_cymbal_is_judged_by_the_part_of_its_recording_that_plays(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    """Rave roots' crash ends a drum fill, and the fill opens with something that rings."""
    name = "A fill and a crash.wav"
    fill = add_sample(conn, tmp_path / "lib", name, [("role", "crash")], seconds=2.0)
    fetched(conn, fill, "478554")
    second = np.arange(RATE) / RATE
    rings = 0.5 * np.sin(2 * np.pi * 9000 * second)
    hisses = np.random.default_rng(1).uniform(-0.5, 0.5, RATE)

    def crash(recording: list[np.ndarray], digest: str) -> kit.Choice:
        soundfile.write(str(tmp_path / "lib" / name), np.concatenate(recording), RATE)
        pin = f'hash = "{digest}", from = "freesound 478554", why = "it", start = 1.0'
        loaded = score.load_text(f'{SHOUT}sound = {{ role = "crash", {pin} }}\n')
        (choice,) = kit.choose(loaded, conn, tmp_path / "data")
        return choice

    heard = crash([rings, hisses], fill)
    assert (heard.reason, heard.params["start"]) == ("picked: it", RATE)
    # One that rings where it starts is turned down, and the search that follows doesn't
    # play the recording from its beginning, whichever file of it is here.
    for digest in (fill, GONE):
        turned_down = crash([hisses, rings], digest)
        assert not turned_down.is_sample
        assert turned_down.reason.endswith("whistles rather than hisses")


@pytest.mark.req("REQ-BEN-05")
def test_a_cymbal_with_an_empty_top_isnt_taken_for_a_whistle(tmp_path: Path) -> None:
    """A lossy file holds nothing near the top, and a real crash little in its original too."""
    hiss = np.fft.rfft(np.random.default_rng(1).uniform(-0.5, 0.5, RATE))
    high = np.fft.rfftfreq(RATE, 1 / RATE) > 17000
    ring = 0.5 * np.sin(2 * np.pi * 9000 * np.arange(RATE) / RATE)
    for left, kind in ((0.0, "ogg"), (0.003, "wav")):  # of the top, -50 dB in the original
        crash = np.fft.irfft(np.where(high, left * hiss, hiss))
        assert audio.flatness(crash[:, None].astype(np.float32), RATE) < kit.TONAL_FLATNESS
        for name, sound in (("crash", crash), ("ring", ring)):
            soundfile.write(str(tmp_path / f"{name}.{kind}"), sound, RATE)
        assert not kit.tonal(tmp_path / f"crash.{kind}")
        assert kit.tonal(tmp_path / f"ring.{kind}")


@pytest.mark.req("REQ-BEN-24")
def test_a_struck_recording_can_play_at_a_speed_of_its_own(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A loop recorded at 100 BPM is on the beat at 120 when it plays a fifth faster."""
    line = add_sample(conn, tmp_path / "lib", "A loop at 100.wav", [], seconds=1.0)
    params = "params = { rate = 1.2, attack = 0.01, release = 0.02, cutoff = 900 }\n"
    loaded = score.load_text(
        f'{SHOUT}{params}seconds = 0.4\nsound = {{ role = "conga", hash = "{line}", why = "it" }}\n'
    )
    (choice,) = kit.choose(loaded, conn, tmp_path / "data")
    assert choice.params == {"rate": 1.2, "attack": 0.01, "release": 0.02}  # what a player has
    plan = sc.Plan(loaded, [choice], RATE, tmp_path)
    hit = next(m for b in sc.build(plan, score.events(loaded)) for m in b.messages
               if str(m.args[0]).startswith("mph_play"))  # fmt: skip
    args = dict(zip(hit.args[4::2], hit.args[5::2], strict=True))
    assert (args["rate"], args["attack"], args["dur"]) == (1.2, 0.01, 0.4)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run("BM-SHOUT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    assert [m for m in outcome.report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]


def bed(digest: str, starts: str, more: str = "") -> score.Score:
    """A bed of rain struck four times a bar, each time from where the knob says."""
    return score.load_text(
        f"{SHOUT}{more}knobs = {{ start = {starts} }}\n"
        f'sound = {{ role = "place", hash = "{digest}", why = "rain", start = 0.5 }}\n'
    )


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.req("REQ-ASM-22")
def test_each_hit_of_a_recording_can_start_somewhere_else_in_it(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So a bed of rain goes on from stroke to stroke, and never says the same again."""
    rain = add_sample(conn, tmp_path / "lib", "Rain.wav", [], seconds=2.0)
    loaded = bed(rain, "[[1, 0.1], [2, 1.3]]")
    choices = kit.choose(loaded, conn, tmp_path / "data")
    assert choices[0].params["start"] == RATE // 2  # the sound's own, which the knob replaces
    setup, *_ = render.prepare(cfg_for(tmp_path), runner(), loaded, choices, "supercollider")
    strokes = [args_of(m) for m in started(sc.build(setup.plan, setup.found), "mph_play1")]
    assert [s["start"] for s in strokes] == [4410.0, 17640.0, 30870.0, 44100.0]  # its frames
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run("BM-SHOUT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    assert [m for m in outcome.report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]
    # None of them past its end, which is said before anything renders.
    late = bed(rain, "[[1, 0.1], [2, 2.5]]")
    with pytest.raises(sc.RenderError, match=r"word starts 2.50 s into .* which is only 2.00 s"):
        render.prepare(cfg_for(tmp_path), runner(), late, choices, "supercollider")


@pytest.mark.req("REQ-BEN-24")
def test_two_strokes_in_one_place_of_a_recording_are_in_step() -> None:
    """Four digits of 61.83517 s would be 5 ms off, and two such strokes filter each other."""
    loaded = bed(GONE, "[[1, 61.83517], [2, 61.83517]]")
    assert {dict(e.knobs)["start"] for e in score.events(loaded)} == {61.83517}


@pytest.mark.req("REQ-BEN-24")
def test_where_a_recording_starts_says_nothing_of_another_sound(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    add_sample(conn, tmp_path / "lib", "Another street.wav", [("role", "place")], seconds=0.5)
    loaded = bed(GONE, "[[1, 0.1], [2, 90]]")
    for library, sound in ((conn, "mph_play1"), (None, "mph_weather")):
        choices = kit.choose(loaded, library, tmp_path / "data")
        assert (choices[0].synthdef, choices[0].stands_in) == (sound, True)
        setup, *_ = render.prepare(cfg_for(tmp_path), runner(), loaded, choices, "supercollider")
        strokes = [args_of(m) for m in started(sc.build(setup.plan, setup.found), sound)]
        assert len(strokes) == 4 and {s.get("start", 0.0) for s in strokes} == {0.0}


@pytest.mark.req("REQ-BEN-24")
def test_a_note_on_a_recording_has_no_knob_for_where_it_starts(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    note = add_sample(conn, tmp_path / "lib", "Sansula.wav", [], freq=523.25)
    turned = TUNE.replace("params", "knobs = { start = [[1, 0], [2, 0.1]] }\nparams")
    pin = f'role = "kalimba", hash = "{note}", why = "one soft note", root = "C5"'
    loaded = score.load_text(f"{turned}sound = {{ {pin} }}\n")
    with pytest.raises(sc.RenderError, match="kalimba turns start, and mph_sampler1 has no such"):
        sc.check_knobs(loaded, kit.choose(loaded, conn, tmp_path / "data"))


@pytest.mark.req("REQ-BEN-30")
@pytest.mark.req("REQ-BEN-05")
def test_mphs_rain_fades_out_after_its_seconds_as_the_recording_it_stands_in_for(
    tmp_path: Path,
) -> None:
    fades = "seconds = 0.5\nparams = { attack = 0.25, release = 0.3 }\n"
    loaded = bed(GONE, "[[1, 0.1], [2, 90]]", fades)
    choices = kit.choose(loaded, None, tmp_path)
    plan = sc.Plan(kit.voiced(loaded, choices), choices, 48000, tmp_path / "defs")
    bundles = sc.build(plan, score.events(plan.score))
    strokes = [args_of(m) for m in started(bundles, "mph_weather")]
    assert {(s["length"], s["attack"], s["release"]) for s in strokes} == {(0.8, 0.25, 0.3)}
    # So nothing else ends it, as its gate ends any other synth's hit then (REQ-BEN-24).
    assert not [m for b in bundles for m in b.messages if m.args[1:] == ("gate", 0)]
    # And each stroke is other rain, the same each time it renders (REQ-AUD-05).
    assert [s["seed"] for s in strokes] == [1, 1001, 2001, 3001]


@pytest.mark.req("REQ-BEN-16")
def test_another_file_of_the_same_sound_plays_before_any_search(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    lib, data = tmp_path / "lib", tmp_path / "data"
    preview = add_sample(conn, lib, "A question.preview.ogg.wav", [], seconds=0.5)
    add_sample(conn, lib, "Somebody else.wav", [("role", "vocal")])  # what a search would find
    fetched(conn, preview, "610528")
    loaded = word(GONE, 'from = "freesound 610528", start = 0.1')
    (choice,) = kit.choose(loaded, conn, data)
    assert choice.digest == preview and choice.licence == "cc0"
    assert choice.params["start"] == 4410  # the pin's own details hold for the same sound
    assert choice.reason == (
        f"picked: its last word; the file it pins, {GONE[:12]}, isn't in the catalogue, "
        "so another file of freesound 610528 plays"
    )
    assert kit.covered(conn, data, loaded.voice("word"))
    sentence = word(GONE, 'from = "freesound 610528", start = 0.1', why="Its last word.")
    assert kit.choose(sentence, conn, data)[0].reason.startswith("picked: Its last word; the file")
    # Where it came from is for fetching it: the score's hash is about its sound.
    assert loaded.digest() == word(GONE, "start = 0.1").digest()
    # Without either, a search finds another, which starts at its own beginning.
    other = word(GONE, 'from = "freesound 4", start = 0.1')
    (found,) = kit.choose(other, conn, data)
    assert found.label == "Somebody else.wav" and found.params == {}
    assert not kit.covered(conn, data, other.voice("word"))  # it isn't the sound it names
    kept = {"word": kit.Kept(found.digest, found.label, "catalogue: best", "feedfacefeedface")}
    (again,) = kit.choose(other, conn, data, keep=kept)
    assert again.digest == found.digest and again.params == {}  # and so when it is kept


@pytest.mark.req("REQ-BEN-16")
def test_the_report_says_what_is_wrong_with_each_file_of_a_pinned_sound(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    """Rave roots' crowd: its preview was pinned, and its original is an MP3."""
    original = add_sample(conn, tmp_path / "lib", "Crowd.mp3.wav", [], seconds=0.5)
    fetched(conn, original, "729994")
    with conn:
        conn.execute("UPDATE asset SET container = 'mp3' WHERE hash = ?", (original,))
    cant = "is mp3, which SuperCollider can't play as it is"
    (choice,) = kit.choose(word(GONE, 'from = "freesound 729994"'), conn, tmp_path / "data")
    assert choice.reason.endswith(
        f"the picked sound {GONE[:12]} isn't in the catalogue, and the file of freesound 729994 "
        f"that is here {cant}"
    )
    (choice,) = kit.choose(word(original, 'from = "freesound 729994"'), conn, tmp_path / "data")
    assert choice.reason.endswith(f"the picked sound {original[:12]} {cant}")


@pytest.mark.req("REQ-BEN-16")
def test_a_pick_that_didnt_play_has_a_line_of_its_own(
    conn: sqlite3.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A lost crash was said at the end of one line of forty, and nobody read it."""
    here = add_sample(conn, tmp_path / "lib", "A question.wav", [], seconds=1.0)
    said = []
    for digest in (here, GONE):
        loaded = word(digest, "start = 0.25")
        monkeypatch.setattr(render, "load", lambda _, loaded=loaded: loaded)
        outcome = render.run("BM-SHOUT", cfg_for(tmp_path), runner(), conn, engine="supercollider")
        commands.print_report(outcome.report)
        said.append(capsys.readouterr().out)
    line = "  ! not the sound the score picks, as said above: word\n"
    assert [line in out for out in said] == [False, True]


@pytest.mark.req("REQ-BEN-16")
def test_a_take_that_plays_another_sound_leaves_behind_what_the_first_one_was() -> None:
    """Where it came from and where it starts are true of the score's recording alone."""
    pinned = f'role = "vocal", hash = "{GONE}", why = "its last word"'
    loaded = score.load_text(
        f"""{SHOUT}sound = {{ {pinned}, from = "freesound 4", start = 0.5 }}
[variants.another.voices.word.sound]
hash = "{OTHER}"
why = "another word"
[variants.shouted.voices.word.sound]
hash = ""
synth = "mph_shout"
[variants.later.voices.word.sound]
start = 0.7
"""
    )

    def plays(take: str) -> score.Sound:
        return score.variant_of(loaded, take)[0].voice("word").sound

    assert plays("another") == score.Sound("vocal", hash=OTHER, why="another word")
    assert plays("shouted") == score.Sound("vocal", synth="mph_shout", why="its last word")
    assert plays("synth-kit") == score.Sound("vocal", synth="auto")
    same = plays("later")  # the same recording, from further in
    assert (same.hash, same.source, same.start) == (GONE, "freesound 4", 0.7)


# --- a break: its own tempo, and mph's own drums (REQ-BEN-05) -----------------------------


CHOPPED = """
id = "BM-CHOP"
title = "A chopped break"
bpm = 128
bars = 1
[voices.break]
slices = [1, 2, 3, 4, 1, 6, 7, 8]
"""


@pytest.mark.req("REQ-BEN-05")
@pytest.mark.req("REQ-BEN-16")
def test_a_break_is_chopped_by_the_tempo_its_score_gives(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The catalogue may not have measured it, or may have read it at half its speed."""
    loop = add_sample(conn, tmp_path / "lib", "Live kit.wav", [], form="loop", seconds=5.4)
    pin = f'role = "break", hash = "{loop}", why = "a live kit"'
    untimed = score.load_text(f"{CHOPPED}sound = {{ {pin} }}\n")
    (choice,) = kit.choose(untimed, conn, tmp_path / "data")
    assert choice.reason.endswith("has no known tempo to slice it by")
    loaded = score.load_text(f"{CHOPPED}sound = {{ {pin}, bpm = 90 }}\n")
    (choice,) = choices = kit.choose(loaded, conn, tmp_path / "data")
    assert (choice.digest, choice.bpm) == (loop, 90.0)
    slices, rate, native = render._slicing(loaded, choices)
    assert len(slices) == 8 and rate == pytest.approx(128 / 90) and native == RATE
    # An eighth at 90 bpm along, give or take the snap to an onset.
    snap = (audio.ONSET_SNAP_S + 0.002) * RATE
    assert slices[1].start == pytest.approx(60 / 90 / 2 * RATE, abs=snap)
    slow = score.load_text(f"{CHOPPED}sound = {{ {pin}, bpm = 60 }}\n")
    _, faster, _ = render._slicing(slow, kit.choose(slow, conn, tmp_path / "data"))
    assert faster == pytest.approx(128 / 60)  # as it says, not doubled to sit near the track
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run("BM-CHOP", cfg_for(tmp_path), runner(), conn, engine="supercollider")
    assert [m for m in outcome.report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]


@pytest.mark.req("REQ-BEN-05")
def test_mphs_own_drums_stand_in_for_a_break_in_supercollider_only(tmp_path: Path) -> None:
    loaded = score.load("BM-DRUM-09")
    choices = kit.choose(loaded, None, tmp_path)
    assert [c.synthdef for c in choices] == ["mph_break"]
    assert choices[0].reason == "synth fallback: no catalogue"
    bundles = sc.build(sc.Plan(loaded, choices, 48000, tmp_path / "d"), score.events(loaded))
    hits = [args_of(m) for m in started(bundles, "mph_break")]
    written = [e.slice for e in score.events(loaded)]
    assert [h["slice"] for h in hits] == written and len(set(written)) > 4
    assert {h["step"] for h in hits} == {loaded.step_s}
    outcome = render.run("BM-DRUM-09", cfg_for(tmp_path), runner(), None, home=tmp_path)
    assert [m for m in outcome.report["measurements"] if not m["passed"]] == []  # type: ignore[attr-defined]
    cfg = cfg_for(tmp_path)
    with pytest.raises(kit.KitError, match=r"needs a break loop in the catalogue, .* for Renoise"):
        render.run("BM-DRUM-09", cfg, runner(), None, home=renoise_ready(tmp_path, cfg))
