"""Renders with the real SuperCollider (marker ``tools``; skipped without it).

Run with ``uv run pytest -m tools`` on a machine with SuperCollider installed.
CI skips these: unit tests never touch real apps (REQ-ENG-03, REQ-ENG-06).
"""

from __future__ import annotations

import itertools
import math
import shutil
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
import soundfile

from mph.bench import audio, bundle, kit, levels, limiter, projects, render, sc, scmix, score
from mph.bench import mastering as stages
from mph.brief import assemble, brief, project
from mph.catalogue import db
from mph.parts import registry
from mph.proc import SubprocessRunner
from tests.bench import test_phrases as phrases
from tests.bench.test_chop import CUT, CUTS, catalogue_think
from tests.bench.test_recordings import tune
from tests.bench.test_render import add_sample, cfg_for
from tests.bench.test_singing import UNDER_RAIN
from tests.bench.test_tracks import add_song, track

pytestmark = pytest.mark.tools


@pytest.fixture
def real() -> SubprocessRunner:
    runner = SubprocessRunner(timeout_s=300)
    if sc.find_tools(runner) is None:
        pytest.skip("SuperCollider isn't installed")
    return runner


@pytest.mark.req("REQ-BEN-01")
@pytest.mark.req("REQ-AUD-05")
@pytest.mark.req("REQ-AUD-04")
@pytest.mark.req("REQ-BEN-12")
@pytest.mark.parametrize(
    "benchmark_id", ["BM-DRUM-02", "BM-DRUM-06", "BM-DRUM-08", "BM-BASS-01", "BM-SC-01"]
)
def test_synth_kit_benchmarks_pass_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, benchmark_id: str
) -> None:
    outcome = render.run(
        benchmark_id, cfg_for(tmp_path, rate=96000), real, None, engine="supercollider"
    )
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []


@pytest.mark.req("REQ-BEN-05")
def test_a_break_mph_plays_itself_passes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path
) -> None:
    """With no sound library, its own kick, snare and hats play each slice."""
    cfg = cfg_for(tmp_path, rate=96000)
    outcome = render.run("BM-DRUM-09", cfg, real, None, engine="supercollider")
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    assert outcome.report["kit"][0]["sound"] == "mph_break"  # type: ignore[index]


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.parametrize("channels", [1, 2])
def test_a_chopped_breaks_pitched_and_reversed_slices_pass_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, channels: int
) -> None:
    """Each pitched and reversed slice matches the recording's slice changed the
    same way by mph, and not the slice played plain or the other way round."""
    connection = db.connect(tmp_path / "data" / db.FILENAME)
    try:
        catalogue_think(connection, tmp_path / "lib", channels)
        outcome = render.run(
            "BM-DRUM-09", cfg_for(tmp_path, rate=96000), real, connection,
            engine="supercollider", variant="jungle-supercollider",
        )  # fmt: skip
    finally:
        connection.close()
    measured = cast("dict[str, Any]", outcome.report)["measurements"]
    assert [m for m in measured if not m["passed"]] == []
    chops = next(m for m in measured if m["name"].startswith("chops"))
    assert chops["value"] >= 0.99  # 0.998 in stereo and 0.999 in mono on 2026-12-26


@pytest.mark.req("REQ-BEN-27")
def test_pieces_cut_out_of_order_and_tuned_pass_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each strike plays its own piece of the recording, two semitones down, and no other."""
    connection = db.connect(tmp_path / "data" / db.FILENAME)
    loaded = score.load_text(CUT)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    try:
        think = catalogue_think(connection, tmp_path / "lib")
        outcome = render.run(loaded.id, cfg_for(tmp_path, rate=RATE), real, connection)
    finally:
        connection.close()
    measured = cast("dict[str, Any]", outcome.report)["measurements"]
    assert [m for m in measured if not m["passed"]] == []
    signal, native = audio.read(think)
    stem = audio.lowpassed(audio.read(outcome.folder / "stems" / "break.wav")[0], RATE, 4000)
    speed = 165 / 170 * 2 ** (-2 / 12)
    pieces = [
        audio.lowpassed(audio.played_slice(
            signal, native, round(a * native), round((b - a) * native),
            speed=speed, backwards=False, to_rate=RATE,
        ), RATE, 4000)[: round(loaded.step_s * RATE)]
        for a, b in CUTS
    ]  # fmt: skip
    for event in (e for e in score.events(loaded) if not e.shift and not e.backwards):
        heard = stem[round(event.time_s * RATE) :]
        alike = [audio.likeness(heard, piece, RATE) for piece in pieces]
        own = alike[event.slice - 1]  # its two snares are one sound, with a hat of its own each
        assert own > 0.98 and own >= max(alike) - 0.01, event


@pytest.mark.req("REQ-BEN-27")
@pytest.mark.req("REQ-BEN-05")
def test_a_chop_mph_plays_itself_passes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path
) -> None:
    """With no sound library, its own drums play the jungle take's slices and rolls."""
    cfg = cfg_for(tmp_path, rate=96000)
    outcome = render.run("BM-DRUM-09", cfg, real, None, variant="jungle-supercollider")
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    assert outcome.report["kit"][0]["sound"] == "mph_break"  # type: ignore[index]


@pytest.mark.req("REQ-BEN-12")
@pytest.mark.parametrize("take", ["exaggerated", "over-the-top", "bypass"])
def test_bm_sc_01_takes_pass_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, take: str
) -> None:
    outcome = render.run(
        "BM-SC-01", cfg_for(tmp_path, rate=96000), real, None, engine="supercollider", variant=take
    )
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []


@pytest.mark.req("REQ-AUD-05")
@pytest.mark.req("REQ-BEN-01")
def test_hits_under_a_long_noise_sound_as_they_do_alone(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rain for 14 s: a hit that drew from its random generator would match no template."""
    _rendered(real, tmp_path, monkeypatch, UNDER_RAIN)


@pytest.mark.req("REQ-BEN-13")
@pytest.mark.req("REQ-BEN-01")
@pytest.mark.parametrize(
    ("benchmark_id", "take"),
    [
        ("BM-AFRO-01", "supercollider"),
        ("BM-AFRO-01", "flattened"),
        ("BM-AFRO-02", "supercollider"),
        ("BM-AFRO-02", "even"),
    ],
)
def test_north_star_takes_pass_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, benchmark_id: str, take: str
) -> None:
    outcome = render.run(
        benchmark_id,
        cfg_for(tmp_path, rate=96000),
        real,
        None,
        engine="supercollider",
        variant=take,
    )
    measured = outcome.report["measurements"]
    failures = [m for m in measured if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    has_feel = any(m["name"].startswith("feel:") for m in measured)  # type: ignore[attr-defined]
    assert has_feel == (take != "flattened")  # the flattened take has no triplets left


# --- the mix (REQ-MIX-01 to REQ-MIX-04) --------------------------------------------------

RATE = 96000
ONE_HIT = " | ".join(["X" + " ." * 15] + [" ".join(["."] * 16)] * 3)
INTO = """
id = "BM-INTO"
title = "One rim hit into a send"
bpm = 120
bars = 4

[voices.rim]
grid = "{grid}"
sound = {{ role = "rim" }}

[voices.rim.mix]
send = {{ {send} = 0 }}

[sends.{send}]
{settings}
"""
ECHO = 'kind = "delay"\nbeats = 1\nfeedback = 0.5\nlowpass = 20000\npingpong = true'
HALL = 'kind = "reverb"\ndecay_s = 2'
HELD = " ".join(["C3"] * 16)
LEVELS = f"""
id = "BM-LEVELS"
title = "A held organ, turned down and back up"
bpm = 120
bars = 4

[voices.organ]
notes = "{HELD}"
gate  = "x - - - - - - - - - - - - - - ."
sound = {{ synth = "mph_organ" }}

[voices.organ.automate]
level = [[2, 0], [3, -12], [4, -12], [4, 0]]
lowpass = [[1, 20000]]
"""
NEW_SYNTHS = f"""
id = "BM-SYNTHS"
title = "The new synths, mixed"
bpm = 120
bars = 2
swing = 0.55

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = {{ role = "kick" }}

[voices.bass]
notes  = "C2 C2 C3 C2 C2 C2 C3 C2 C2 C2 C3 C2 C2 C2 G2 G2"
gate   = "x x x x x x x x x x x x x x x x"
accent = ". . X . . . X . . . X . . . X ."
slide  = ". . . . . . . . . . . . . . . S"
sound = {{ synth = "mph_bass" }}

[voices.organ]
notes = "C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3 C3"
gate  = ". . x . . . x . . . x . . . x -"
sound = {{ synth = "mph_organ" }}

[voices.stab]
notes = "E4 E4 E4 E4 E4 E4 E4 E4 E4 E4 E4 E4 E4 E4 E4 E4"
gate  = ". . . x - . . . . . x - . . . ."
chord = [0, 3, 7, 10]
sound = {{ synth = "mph_stab" }}

[voices.strings]
notes = "{" ".join(["C4"] * 16)} | {" ".join(["C4"] * 16)}"
gate  = "x - - - - - - - - - - - - - - - | . . . . . . . . . . . . . . . ."
chord = [0, 4, 7, 11]
sound = {{ synth = "mph_strings" }}

[voices.bass.mix]
highpass = 35
lowpass = 900
resonance = 0.4

[voices.stab.mix]
pan = 0.3
send = {{ echo = -6, hall = -12 }}

[voices.strings.mix]
level = -4
send = {{ hall = -8 }}

[voices.stab.automate]
lowpass = [[1, 800], [3, 6000]]

[sends.echo]
kind = "delay"
beats = 0.75
feedback = 0.45
lowpass = 3000
pingpong = true
send = {{ hall = -10 }}

[sends.hall]
kind = "reverb"
decay_s = 3
level = -2

[master]
highpass = 25

[sidechain]
trigger = "kick"
targets = ["bass", "strings"]
depth_db = 8
release_ms = 400
"""


def _master(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> np.ndarray:
    return _rendered(real, tmp_path, monkeypatch, text)[0]


def _rendered(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> tuple[np.ndarray, Path]:
    """Render a score with the real SuperCollider; every check passes, and the
    master and its folder come back."""
    loaded = score.load_text(text)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run(
        loaded.id, cfg_for(tmp_path, rate=RATE), real, None, engine="supercollider"
    )
    failures = [
        (m["name"], m["value"], m["note"])
        for m in outcome.report["measurements"]  # type: ignore[attr-defined]
        if not m["passed"]
    ]
    assert failures == []
    master, rate = audio.read(outcome.folder / "master.wav")
    assert rate == RATE
    return master, outcome.folder


def _found(channel: np.ndarray, template: np.ndarray, at: int, reach: int) -> tuple[int, float]:
    """Where ``template`` lines up best with ``channel`` within ``reach`` of ``at``,
    and how loud the channel is there against the template (dB)."""
    segment = channel[at - reach : at + reach + len(template)]
    lag = int(np.argmax(np.abs(np.correlate(segment, template, mode="valid"))))
    piece = segment[lag : lag + len(template)]
    return at - reach + lag, audio.db(audio.rms(piece) / audio.rms(template))


@pytest.mark.req("REQ-MIX-02")
@pytest.mark.req("REQ-MIX-04")
def test_an_echo_repeats_on_the_beat_halving_and_swapping_sides(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    master = _master(
        real, tmp_path, monkeypatch, INTO.format(grid=ONE_HIT, send="echo", settings=ECHO)
    )
    left, right = master[:, 0], master[:, 1]
    start = int(np.flatnonzero(np.abs(left) > 1e-3)[0])
    hit = left[start : start + RATE // 50]  # the rim, dry
    beat, reach = RATE // 2, RATE // 100
    levels = []
    for k, (heard, other) in enumerate([(left, right), (right, left), (left, right)], start=1):
        at, level = _found(heard, hit, start + k * beat, reach)
        assert abs(at - (start + k * beat)) <= RATE // 10000, k  # within 0.1 ms
        quiet = audio.db(audio.rms(other[at : at + len(hit)]) / audio.rms(hit))
        assert quiet < level - 40, k  # the other side is silent
        levels.append(level)
    # The first echo is the hit in mono, as loud as it; each one after is half as loud.
    assert levels == pytest.approx([0.0, -6.02, -12.04], abs=0.5)


@pytest.mark.req("REQ-TRK-06")
def test_a_pass_too_big_for_a_wav_sounds_the_same(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pass past a WAV's 4 GB is an RF64: here, with a WAV held to 1 MB."""
    split, kinds, made = audio.apart, [], []

    def apart(source: Path, files: Sequence[Path]) -> None:
        with source.open("rb") as whole:
            kinds.append(whole.read(4))
        split(source, files)

    monkeypatch.setattr(audio, "apart", apart)
    text = INTO.format(grid=ONE_HIT, send="echo", settings=ECHO)
    for holds in (scmix.MAX_WAV_BYTES, 1_000_000):
        monkeypatch.setattr(scmix, "MAX_WAV_BYTES", holds)
        _, folder = _rendered(real, tmp_path / str(holds), monkeypatch, text)
        made.append([(folder / f).read_bytes() for f in ("master.wav", "stems/rim.wav")])
    assert set(kinds) == {b"RIFF", b"RF64"}
    assert made[0] == made[1]


@pytest.mark.req("REQ-MIX-02")
@pytest.mark.req("REQ-MIX-04")
def test_a_hall_dies_away_over_its_decay_time(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    master = _master(
        real, tmp_path, monkeypatch, INTO.format(grid=ONE_HIT, send="hall", settings=HALL)
    )
    signal = audio.mono(master)
    hit = int(np.argmax(np.abs(signal[: RATE // 4])))
    # The tail from 50 ms after the hit (the rim itself lasts 30 ms), in the
    # band where damping takes little away, integrated backwards (Schroeder).
    tail = signal[hit + RATE // 20 :]
    spectrum = np.fft.rfft(tail)
    hz = np.fft.rfftfreq(len(tail), 1 / RATE)
    band = np.fft.irfft(spectrum * ((hz >= 300) & (hz <= 3000)), len(tail))
    energy = np.cumsum(band[::-1] ** 2)[::-1]
    curve = 10 * np.log10(energy / energy[0])
    seconds = np.arange(len(curve)) / RATE
    used = (curve <= -5) & (curve >= -25)
    slope = np.polyfit(seconds[used], curve[used], 1)[0]
    assert -60 / slope == pytest.approx(2.0, rel=0.15)  # the time to fall 60 dB


@pytest.mark.req("REQ-MIX-03")
@pytest.mark.req("REQ-MIX-04")
def test_automation_moves_a_level_along_a_line_and_jumps(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    master = _master(real, tmp_path, monkeypatch, LEVELS)
    bar = 2 * RATE

    def level(first: float, last: float) -> float:
        return audio.db(audio.rms(master[round(first * bar) : round(last * bar)]))

    whole = level(0.05, 0.95)
    assert level(2.05, 2.95) - whole == pytest.approx(-12.0, abs=0.3)  # bar 3, turned down
    assert level(3.05, 3.95) - whole == pytest.approx(0.0, abs=0.3)  # bar 4, back up at once
    # Halfway down the line, in the middle of bar 2: half the dB, against the
    # same part of bar 1's note.
    assert level(1.45, 1.55) - level(0.45, 0.55) == pytest.approx(-6.0, abs=0.5)


@pytest.mark.req("REQ-MIX-01")
@pytest.mark.req("REQ-MIX-02")
@pytest.mark.req("REQ-MIX-04")
@pytest.mark.req("REQ-BEN-18")
@pytest.mark.req("REQ-AUD-04")
@pytest.mark.req("REQ-BEN-12")
def test_the_new_synths_pass_in_a_mix_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Every check passes: timing, levels, aliasing of each synth alone, the
    # sidechain's dip on its targets and on the whole mix, and determinism.
    master = _master(real, tmp_path, monkeypatch, NEW_SYNTHS)
    assert np.isfinite(master).all() and 0 < np.abs(master).max() < 1


# --- the sounds of a rave (REQ-BEN-28) -------------------------------------------------------

# role -> the synth that stands in for it, a note of its own, and what leaves that
# note alone, to hear its pitch by: no chord, second pitch, sweep, organ or grit.
RAVING: dict[str, tuple[str, str, dict[str, int]]] = {
    "sub": ("mph_sub", "F1", {}),
    "reese": ("mph_reese", "F2", {"detune": 0, "under": 0, "move": 0}),
    "stab": (
        "mph_rave",
        "F4",
        {"chord": 0, "detune": 0, "organ": 0, "chiff": 0, "bits": 24, "crush": 1},
    ),
    "hoover": ("mph_hoover", "F3", {"detune": 0, "under": 0, "swoop": 0, "pwm": 0, "chorus": 0}),
    "siren": ("mph_siren", "F5", {"depth": 0}),
}


def _raving(*, bare: bool) -> score.Score:
    """Each synth on its own beat, a plain note and then an accented one."""
    bars, voices = len(RAVING), ""
    rest = " ".join(["."] * 16)

    def on(bar: int, row: str) -> str:
        return " | ".join(row if n == bar else rest for n in range(bars))

    for bar, (role, (_, note, alone)) in enumerate(RAVING.items()):
        voices += (
            f'[voices.{role}]\nnotes = "{" | ".join([" ".join([note] * 16)] * bars)}"\n'
            f'gate = "{on(bar, "x - - - - - . . x - - - - - . .")}"\n'
            f'accent = "{on(bar, ". . . . . . . . X . . . . . . .")}"\n'
            f'sound = {{ role = "{role}" }}\n'
        )
        if bare and alone:
            voices += "params = { " + ", ".join(f"{k} = {v}" for k, v in alone.items()) + " }\n"
    return score.load_text(f'id = "BM-RAVING"\nbpm = 120\nbars = {bars}\n{voices}')


@pytest.mark.req("REQ-BEN-28")
@pytest.mark.req("REQ-AUD-04")
@pytest.mark.parametrize("bare", [False, True])
def test_the_rave_synths_stand_in_and_pass_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bare: bool
) -> None:
    """Every check passes, accents and aliasing among them, and a note alone is in tune."""
    loaded = _raving(bare=bare)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run(loaded.id, cfg_for(tmp_path, rate=RATE), real, None)
    report = cast("dict[str, Any]", outcome.report)
    assert [(m["name"], m["value"]) for m in report["measurements"] if not m["passed"]] == []
    heard = {k["voice"]: k["sound"] for k in report["kit"]}
    assert heard == {role: synth for role, (synth, _, _) in RAVING.items()}
    if not bare:
        return
    for event in score.events(loaded):
        stem, _ = audio.read(outcome.folder / "stems" / f"{event.voice}.wav")
        first = round((event.time_s + 0.15) * RATE)  # past an attack, and a filter's opening
        piece = audio.mono(stem[first : first + round(0.4 * RATE)])
        wanted = sc.hz(event.pitch)
        found = audio.pitch_hz(piece, RATE, wanted * 0.8, wanted * 1.25)
        assert found is not None, event
        assert 1200 * math.log2(found / wanted) == pytest.approx(0, abs=3), event


# Recordings nobody here has, and what mph plays for each: a whole chord, one note of a
# piano, and one note of a stab whose chord is the score's. The semitones over the note it
# plays that must sound, and those that a chord of the synth's own would add.
MISSING: dict[str, tuple[str, str, tuple[int, ...], tuple[int, ...]]] = {
    "chord": ('role = "keys", root = "A4", chord = [-5, 0, 3]', "", (-5, 0, 3), (10,)),
    "note": ('role = "keys", root = "C4"', "", (0,), (3, 7, 10)),
    "stab": ('role = "stab", root = "F4"', "chord = [0, 3, 7]", (0, 3, 7), (6, 10, 14)),
}


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.req("REQ-BEN-18")
def test_a_missing_recordings_synth_plays_its_notes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every check passes, accents and aliasing among them, and the harmony is the recording's."""
    voices = "".join(
        f'[voices.{name}]\nnotes = "{" ".join(["A4"] * 16)}"\n'
        'gate = "x - - - - - . . x - - - - - . ."\n'
        'accent = ". . . . . . . . X . . . . . . ."\n'
        f'{row}\nsound = {{ hash = "{"ab" * 32}", why = "gone", {sound} }}\n'
        for name, (sound, row, _, _) in MISSING.items()
    )
    loaded = score.load_text(f'id = "BM-MISSING"\nbpm = 120\nbars = 1\n{voices}')
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run(loaded.id, cfg_for(tmp_path, rate=RATE), real, None)
    report = cast("dict[str, Any]", outcome.report)
    assert [(m["name"], m["value"]) for m in report["measurements"] if not m["passed"]] == []
    for name, (_, _, sounding, silent) in MISSING.items():
        stem, _ = audio.read(outcome.folder / "stems" / f"{name}.wav")
        piece = audio.mono(stem[round(0.1 * RATE) : round(0.6 * RATE)])
        spectrum = np.abs(np.fft.rfft(piece * np.hanning(len(piece))))
        at = np.fft.rfftfreq(len(piece), 1 / RATE)

        def level(steps: int, spectrum: Any = spectrum, at: Any = at) -> float:
            near = abs(at / (440 * 2 ** (steps / 12)) - 1) < 0.012  # a fifth of a tone
            return 20 * math.log10(spectrum[near].max())

        loudest = max(level(steps) for steps in sounding)
        assert min(level(steps) for steps in sounding) > loudest - 20, name
        assert max(level(steps) for steps in silent) < loudest - 35, name


# --- twisted (REQ-MIX-06, REQ-MIX-07, REQ-BEN-24, REQ-BEN-25) --------------------------------

BAR_S = 2.0  # at 120 bpm
SWEPT = """
id = "BM-SWEPT"
title = "A snare on every bar into a phaser"
bpm = 120
bars = 3

[voices.snare]
grid = "X . . . . . . . . . . . . . . ."
sound = { synth = "mph_snare" }
mix = { send = { phaser = 0 } }

[sends.phaser]
kind = "phaser"
beats = 8
low = 300
high = 4000
"""
DRIVEN = f"""
id = "BM-DRIVEN"
title = "A held organ, clean and then overdriven"
bpm = 120
bars = 2

[voices.organ]
notes = "{HELD}"
gate  = "x - - - - - - - - - - - - - - ."
sound = {{ synth = "mph_organ" }}
mix = {{ send = {{ grit = 0 }} }}

[sends.grit]
kind = "drive"
drive = 0
tone = 12000
automate = {{ drive = [[1, 0], [2, 0], [2, 36]] }}
"""
WIDENED = """
id = "BM-WIDENED"
title = "A held organ and its chorus"
bpm = 60
bars = 1

[voices.organ]
notes = "C2 - - - - - - - - - - - - - - -"
gate  = "x  - - - - - - - - - - - - - - -"
sound = { synth = "mph_organ" }
mix = { width = 0, send = { wide = 0 } }

[sends.wide]
kind = "chorus"
rate = 0.5
"""
SIDES = """
id = "BM-SIDES"
title = "Strings through a strip that widens"
bpm = 120
bars = 1

[voices.strings]
notes = "C4 - - - - - - - - - - - - - - -"
gate  = "x  - - - - - - - - - - - - - - -"
sound = { synth = "mph_strings" }
params = { attack = 0.01 }
mix = { width = 1 }
"""
CHOKED = """kind = "delay"
beats = 1
feedback = 0.5
lowpass = 20000
automate = { feedback = [[1, 0.5], [1.625, 0.5], [1.625, 0]] }"""
BENT = f"""
id = "BM-BENT"
title = "An organ's echo, its time halved over a bar"
bpm = 120
bars = 3

[voices.organ]
notes = "{HELD}"
gate  = "x - - - - - - - - - - - - - - -"
sound = {{ synth = "mph_organ" }}
mix = {{ send = {{ echo = 0 }} }}

[sends.echo]
kind = "delay"
beats = 1
feedback = 0
lowpass = 20000
automate = {{ beats = [[1, 1], [2, 1], [3, 0.5]] }}
"""
THROWN = """
id = "BM-THROWN"
title = "Two rim hits, one thrown into the echo"
bpm = 120
bars = 2

[voices.rim]
grid = "X . . . . . . . . . . . . . . . | X . . . . . . . . . . . . . . ."
sound = { role = "rim" }
mix = { send = { echo = 0 } }
throws = { echo = ". . . . . . . . . . . . . . . . | X . . . . . . . . . . . . . . ." }

[sends.echo]
kind = "delay"
beats = 1
feedback = 0
lowpass = 20000
"""
SQUELCH = """
id = "BM-SQUELCH"
title = "A 303 with every knob turning"
bpm = 128
bars = 4

[voices.acid]
notes  = "C2 C2 C3 C2 D#2 C2 C2 G2 C2 C2 C3 C2 A#1 C2 G1 C2"
gate   = "x  .  x  x  -   .  x  x  .  x  x  -  x   .  x  x"
accent = ".  .  X  .  .   .  .  X  .  .  X  .  .   .  X  ."
slide  = ".  .  .  S  .   .  .  .  .  .  S  .  .   .  .  ."
sound = { synth = "mph_acid" }

[voices.acid.knobs]
cutoff = [[1, 200], [4, 2500], [5, 700]]
resonance = [[1, 0.3], [5, 0.92]]
envmod = [[1, 0.2], [3, 0.9], [5, 0.4]]
decay = [[1, 0.12], [5, 0.6]]
drive = [[1, 0], [3, 0], [5, 20]]
square = [[1, 0], [3, 0], [3, 1]]
"""


def _wet(master: np.ndarray, outcome_folder: Path, voice: str) -> np.ndarray:
    """What the effects add to a voice whose strip only sends: the master less
    the voice as it enters it."""
    dry, _ = audio.read(outcome_folder / "stems" / f"{voice}.wav")
    return np.asarray(master - dry[: len(master)])


@pytest.mark.req("REQ-MIX-06")
def test_a_phasers_notches_move_through_the_sound(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Eight allpasses beside the sound leave four notches, the third at about one
    and a half times the phaser's frequency: 449 Hz at its low end, 5,986 at its high."""
    master, folder = _rendered(real, tmp_path, monkeypatch, SWEPT)
    dry, _ = audio.read(folder / "stems" / "snare.wav")
    third = math.tan(5 * math.pi / 16)  # where 8 allpasses turn the phase by 5 half circles

    def change(bar: int, hz: float) -> float:
        """How much the phaser changes the bar's snare around a frequency (dB)."""
        at = slice(round(bar * BAR_S * RATE), round((bar * BAR_S + 0.1) * RATE))
        spectra = [np.abs(np.fft.rfft(x[at, 0])) for x in (master, dry)]
        bins = slice(round(hz * 0.98 / 10), round(hz * 1.02 / 10) + 1)  # 10 Hz apart
        return audio.db(audio.rms(spectra[0][bins]) / audio.rms(spectra[1][bins]))

    low, high = 300 * third, 4000 * third
    assert change(0, low) < -15 and change(0, high) > -6
    assert change(1, high) < -15 and change(1, low) > -6  # two seconds on, at the top
    assert change(2, low) < -15  # and back again


@pytest.mark.req("REQ-MIX-06")
def test_a_drive_adds_harmonics_as_it_turns_up(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    master, folder = _rendered(real, tmp_path, monkeypatch, DRIVEN)
    wet = _wet(master, folder, "organ")

    def bright(bar: int) -> float:
        """How much of the bar is above 3 kHz (dB), where an organ has little."""
        held = wet[round((bar + 0.1) * BAR_S * RATE) : round((bar + 0.9) * BAR_S * RATE), 0]
        power = np.abs(np.fft.rfft(held * np.hanning(len(held)))) ** 2
        hz = np.fft.rfftfreq(len(held), 1 / RATE)
        return float(10 * np.log10(power[hz > 3000].sum() / power.sum()))

    assert bright(1) > bright(0) + 10


def _side_over_mid(sound: np.ndarray, low: float, high: float) -> float:
    """How loud what the sides don't share is against what they do, in a band (dB)."""
    window = np.hanning(len(sound))
    hz = np.fft.rfftfreq(len(sound), 1 / RATE)
    band = (hz >= low) & (hz < high)
    mid, side = ((sound[:, 0] + k * sound[:, 1]) * window for k in (1, -1))
    powers = [(np.abs(np.fft.rfft(x))[band] ** 2).sum() for x in (mid, side)]
    return float(10 * np.log10(max(powers[1], 1e-20) / powers[0]))


@pytest.mark.req("REQ-MIX-08")
def test_a_chorus_makes_a_mono_chord_wide_but_not_its_low_end(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    master, folder = _rendered(real, tmp_path, monkeypatch, WIDENED)
    organ, _ = audio.read(folder / "stems" / "organ.wav")
    dry = audio.mono(organ)[: len(master), None]  # its strip makes it mono, then sends it
    held = slice(round(0.5 * RATE), round(3.5 * RATE))  # between the note's ends
    assert _side_over_mid(master[held], 200, 4000) > -12
    assert _side_over_mid(master[held], 40, 90) < -20  # its lowest partial, 65 Hz, stays put
    # It drifts either side of the note, by no more than its sweep's speed: 3.7 ms a second.
    wet = master - dry
    furthest = 0.0
    for at in np.arange(0.5, 3.3, 0.1):  # beside the organ, whose own pitch wavers a little
        during = slice(round(at * RATE), round((at + 0.2) * RATE))
        heard = [audio.pitch_hz(x[during], RATE, 50, 90) for x in (dry[:, 0], *wet.T)]
        assert None not in heard
        cents = [1200 * math.log2(x / heard[0]) for x in heard[1:]]
        furthest = max(furthest, *map(abs, cents))
    assert 4 < furthest < 6.4 + 1


@pytest.mark.req("REQ-MIX-08")
def test_a_strips_width_turns_its_sides_and_nothing_else(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dry, wide = {}, {}
    for said in ("1", "0", "2"):
        text = SIDES.replace("width = 1", f"width = {said}")
        wide[said], folder = _rendered(real, tmp_path / said, monkeypatch, text)
        dry[said], _ = audio.read(folder / "stems" / "strings.wav")
    assert np.array_equal(dry["0"], dry["1"]) and np.array_equal(dry["2"], dry["1"])
    voice = dry["1"][: len(wide["1"])]
    assert np.abs(voice[:, 0] - voice[:, 1]).max() > 0.01  # there is something to widen
    assert np.array_equal(wide["1"], voice)
    assert np.abs(wide["0"][:, 0] - wide["0"][:, 1]).max() < 1e-6
    side, mid = ((voice[:, 0] + k * voice[:, 1]) / 2 for k in (-1, 1))
    settled = slice(round(0.1 * RATE), None)  # a strip's controls glide from rest at its start
    assert np.allclose(wide["2"][settled, 0], (mid + 2 * side)[settled], atol=1e-5)
    assert np.allclose(wide["0"][settled, 0], mid[settled], atol=1e-5)


@pytest.mark.req("REQ-MIX-06")
def test_an_echos_feedback_closes_when_its_automation_does(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = INTO.format(grid=ONE_HIT, send="echo", settings=CHOKED)
    left = _master(real, tmp_path, monkeypatch, text)[:, 0]
    start = int(np.flatnonzero(np.abs(left) > 1e-3)[0])
    hit = left[start : start + RATE // 50]
    levels = [_found(left, hit, start + k * RATE // 2, RATE // 100)[1] for k in range(1, 5)]
    assert levels[:3] == pytest.approx([0.0, -6.02, -12.04], abs=0.5)
    assert levels[3] < -60  # the third echo came back after it closed


@pytest.mark.req("REQ-MIX-06")
def test_an_echo_whose_time_shortens_plays_sharp_as_a_tape_does(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    master, folder = _rendered(real, tmp_path, monkeypatch, BENT)
    wet = audio.mono(_wet(master, folder, "organ"))
    note = sc.hz(48)

    def cents(first: float, last: float) -> float:
        heard = audio.pitch_hz(wet[round(first * RATE) : round(last * RATE)], RATE, 100, 200)
        assert heard is not None
        return 1200 * math.log2(heard / note)

    assert cents(1.0, 1.8) == pytest.approx(0, abs=3)
    # Half a second less over two: it reads the note an eighth faster as it moves.
    assert cents(2.8, 3.6) == pytest.approx(1200 * math.log2(1 + 0.25 / 2), abs=3)
    assert cents(4.8, 5.6) == pytest.approx(0, abs=3)


@pytest.mark.req("REQ-MIX-07")
def test_a_throw_echoes_only_the_hit_it_marks(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    left = _master(real, tmp_path, monkeypatch, THROWN)[:, 0]
    start = int(np.flatnonzero(np.abs(left) > 1e-3)[0])
    hit = left[start : start + RATE // 50]
    kept, thrown = (
        _found(left, hit, start + round(at * RATE), RATE // 100)[1] for at in (0.5, 2.5)
    )
    assert kept < -80 and thrown == pytest.approx(0.0, abs=0.5)


@pytest.mark.req("REQ-BEN-24")
@pytest.mark.req("REQ-BEN-01")
@pytest.mark.req("REQ-AUD-04")
@pytest.mark.req("REQ-AUD-05")
def test_a_303_with_every_knob_turning_passes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every check passes, its aliasing at its hardest drive among them; and what
    turns is heard: the same accented note, bar by bar."""
    master = _master(real, tmp_path, monkeypatch, SQUELCH)
    step = 60 / 128 / 4
    spectra = []
    for bar in range(4):
        at = round((bar * 16 + 2) * step * RATE)
        spectra.append(np.abs(np.fft.rfft(master[at : at + round(step * RATE), 0])))
    hz = np.fft.rfftfreq(round(step * RATE), 1 / RATE)
    centres = [float((s * hz).sum() / s.sum()) for s in spectra]
    assert centres[1] > centres[0] * 1.5 and centres[2] > centres[1]


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.req("REQ-BEN-16")
def test_a_tune_on_one_recorded_note_is_in_tune_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The recording is a C5 eleven cents flat, with a tenth of a second of nothing first."""
    conn = db.connect(tmp_path / "data" / db.FILENAME)
    rate, silence = 44100, 4410
    t = np.arange(round(2.0 * rate)) / rate
    flat = 523.2511 * 2 ** (-11 / 1200)
    tone = sum(np.sin(2 * np.pi * flat * k * t) / k**2 for k in (1, 2, 3)) * np.exp(-1.5 * t)
    digest = add_sample(conn, tmp_path / "lib", "One note.wav", [])
    audio.write_float(
        tmp_path / "lib" / "One note.wav",
        np.concatenate([np.zeros(silence), 0.4 * tone]).astype(np.float32)[:, None],
        rate,
    )
    loaded = tune(digest, 'root = "C5", cents = -11, start = 0.1')
    monkeypatch.setattr(render, "load", lambda _: loaded)
    try:
        outcome = render.run(
            loaded.id, cfg_for(tmp_path, rate=RATE), real, conn, engine="supercollider"
        )
    finally:
        conn.close()
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    stem, _ = audio.read(outcome.folder / "stems" / "kalimba.wav")
    for event in score.events(loaded):
        if event.tie:
            continue  # it glides
        first = round((event.time_s + 0.03) * RATE)
        piece = audio.mono(stem[first : first + round(0.08 * RATE)])
        wanted = sc.hz(event.pitch)
        heard = audio.pitch_hz(piece, RATE, wanted * 0.8, wanted * 1.25)
        assert heard is not None
        if event.step != 1:  # the note slid into is still on its way
            assert 1200 * math.log2(heard / wanted) == pytest.approx(0, abs=4), event


# --- played, not programmed (REQ-BEN-20) -----------------------------------------------------


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-BEN-01")
@pytest.mark.parametrize("take", ["supercollider", "tight", "wild"])
def test_a_played_pattern_passes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, take: str
) -> None:
    # Missed, double-tapped, fumbled and nudged hats and rim: every strike is
    # found where chance put it, the swing where the notes were written, and
    # every closed hat still chokes the open one.
    outcome = render.run(
        "BM-DRUM-12",
        cfg_for(tmp_path, rate=96000),
        real,
        None,
        engine="supercollider",
        variant=take,
    )
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-BEN-01")
def test_a_ducked_groove_played_by_chance_passes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Restruck, fumbled, nudged and missed acid notes (with slides and accents),
    # a kick that rings into its second strikes and ducks the rest on each, and
    # a restruck pad. A second strike is timed but not levelled: the kick's read
    # 0.14 too loud, in the first strike's ring.
    loose: dict[str, dict[str, Any]] = {
        "acid": {"double": 0.4, "fumble": 0.2, "nudge_ms": 6.0, "drop": 0.1},
        "kick": {"double": 0.3},
        "pad": {"double": 0.6},
    }
    ducked = score.load("BM-SC-01")
    voices = tuple(replace(v, **loose.get(v.name, {})) for v in ducked.voices)
    loaded = replace(ducked, voices=voices)
    struck = {e.voice for e in score.events(loaded) if e.strike}
    assert struck == set(loose)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run(
        "BM-SC-01", cfg_for(tmp_path, rate=96000), real, None, engine="supercollider"
    )
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []


# --- clips (REQ-TRK-02) --------------------------------------------------------------------


@pytest.mark.req("REQ-TRK-02")
@pytest.mark.req("REQ-TRK-06")
@pytest.mark.parametrize(("leftovers_db", "passes"), [(-40.0, True), (0.0, False)])
def test_clips_play_from_a_recording_at_another_rate_with_real_supercollider(
    real: SubprocessRunner,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    leftovers_db: float,
    passes: bool,
) -> None:
    # A 44.1 kHz recording played at 48 kHz, through PlayBuf's cubic resampling,
    # with bright noise on the last bar of a clip: faint, as a stem's leftovers
    # between lines are, it passes; as loud as the song, it fails, as the fake
    # engine says it does.
    conn = db.connect(tmp_path / "data" / db.FILENAME)
    loaded = track(add_song(conn, tmp_path, leftovers_db=leftovers_db))
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run("BM-TT", cfg_for(tmp_path), real, conn, engine="supercollider")
    conn.close()
    failures = [m["name"] for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == (
        [] if passes else ["clips: song worst match to the recording (dB left after cancelling)"]
    )


# --- the free version of remix 1: a 909 kit, singing and a horn (issue #68) ---------------

KIT_909 = """
id = "BM-909"
bpm = 120
bars = 1
[voices.kick]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "kick", synth = "mph_kick909" }
[voices.chh]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "hat", synth = "mph_hat909" }
[voices.ohh]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "hat_open", synth = "mph_hat909" }
params = { decay = 0.3 }
[voices.ride]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "ride", synth = "mph_ride909" }
[voices.shaker]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "shaker", synth = "mph_beads" }
"""


def _rms_db(signal: np.ndarray, rate: int, at_s: float, span_s: float = 0.005) -> float:
    piece = signal[round(at_s * rate) : round((at_s + span_s) * rate)]
    return float(20 * np.log10(np.sqrt(np.mean(piece**2)) + 1e-12))


@pytest.mark.req("REQ-BEN-05")
def test_the_909_kit_hisses_and_its_kick_gets_out_of_the_way(
    real: SubprocessRunner, tmp_path: Path
) -> None:
    loaded = score.load_text(KIT_909)
    tools = sc.find_tools(real)
    assert tools is not None
    defs = sc.compile_synthdefs(real, tools, tmp_path)
    plan = sc.Plan(loaded, kit.choose(loaded, None, tmp_path), 48000, defs)
    out = sc.render(real, tools, plan, score.events(loaded), tmp_path / "kit.wav")
    data, rate = audio.read(out)
    stems = audio.split(data, [v.name for v in loaded.voices])
    # The kick is down at least 12 dB 150 ms after it hits, so a duck is heard
    # after it (spec/tracks/love-train.md, the free version).
    kick = audio.mono(stems["kick"])
    loudest = max(_rms_db(kick, rate, n / 1000) for n in range(50))
    assert _rms_db(kick, rate, 0.15) <= loudest - 12
    # The hats, ride and shaker hiss, well clear of a whistle.
    for name in ("chh", "ohh", "ride", "shaker"):
        assert audio.flatness(stems[name], rate) > 2 * kit.TONAL_FLATNESS, name


@pytest.mark.req("REQ-BEN-19")
@pytest.mark.req("REQ-TRK-08")
@pytest.mark.req("REQ-BEN-09")
@pytest.mark.parametrize("synth", ["mph_singer", "mph_vocoder", "mph_talkbox", "mph_horn"])
def test_phrases_sing_and_pass_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, synth: str
) -> None:
    # A legato line, an accent, a slide and a hum: the aliasing, glide, accent,
    # slide, timing and determinism checks all hold for each singing synth.
    text = phrases.TRACK.replace('synth = "mph_singer"', f'synth = "{synth}"')
    loaded = score.load_text(text)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run("BM-PH", cfg_for(tmp_path), real, None, engine="supercollider")
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    # Each singing synth is loud enough to reach its level without the gain's
    # limit. The horn swells for seconds, so these short notes never get loud.
    low, high = levels.GAIN_RANGE_DB
    gains = {k["voice"]: k["gain_db"] for k in outcome.report["kit"]}  # type: ignore[attr-defined]
    if synth != "mph_horn":
        assert all(low < gain < high for gain in gains.values()), gains


# --- tuned drums, and what stands in for a story's recordings -------------------------------

RINGING = """
id = "BM-RING-00"
bpm = 120
bars = 1
[voices.conga]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "conga", synth = "mph_conga" }
[voices.higher]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "conga", synth = "mph_conga" }
params = { tune = 3 }
[voices.tom]
grid = "x . . . . . . . . . . . . . . ."
sound = { role = "tom", synth = "mph_tom" }
"""


@pytest.mark.req("REQ-ASM-09")
def test_the_drums_that_ring_do_so_where_mph_says_and_follow_their_tune(
    real: SubprocessRunner, tmp_path: Path
) -> None:
    loaded = score.load_text(RINGING)
    tools = sc.find_tools(real)
    assert tools is not None
    defs = sc.compile_synthdefs(real, tools, tmp_path)
    plan = sc.Plan(loaded, kit.choose(loaded, None, tmp_path), 48000, defs)
    out = sc.render(real, tools, plan, score.events(loaded), tmp_path / "ring.wav")
    data, rate = audio.read(out)
    stems = audio.split(data, [v.name for v in loaded.voices])
    settled = slice(round(0.13 * rate), round(0.3 * rate))  # once its pitch has fallen
    found = {
        n: audio.pitch_hz(audio.mono(stem)[settled], rate, 80, 600) for n, stem in stems.items()
    }
    assert found["conga"] == pytest.approx(kit.RINGS["mph_conga"], rel=0.01)
    assert found["higher"] == pytest.approx(kit.RINGS["mph_conga"] * 2 ** (3 / 12), rel=0.01)
    assert found["tom"] == pytest.approx(kit.RINGS["mph_tom"], rel=0.01)


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.req("REQ-BEN-09")
def test_mphs_keys_saxophone_and_rain_stand_in_and_end_by_themselves(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hit, rest = "x" + " ." * 15, " | ." + " ." * 15
    voices = "".join(
        f'[voices.{role}]\ngrid = "{hit}{rest * (bars - 1)}"\nsound = {{ role = "{role}" }}\n'
        for role, bars in (("keys", 1), ("sax", 4), ("place", 8))
    )
    text = f'id = "BM-TOLD-00"\nbpm = 128\nbars = 8\n{voices}'
    monkeypatch.setattr(render, "load", lambda _: score.load_text(text))
    outcome = render.run("BM-TOLD-00", cfg_for(tmp_path), real, None, engine="supercollider")
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    heard = {k["voice"]: k["sound"] for k in outcome.report["kit"]}  # type: ignore[attr-defined]
    assert heard == {"keys": "mph_keys", "sax": "mph_reed", "place": "mph_weather"}


@pytest.mark.req("REQ-BEN-25")
@pytest.mark.req("REQ-AUD-06")
def test_a_track_can_open_on_the_rain_alone(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Acid clave does, where nobody has its recordings: a fade from nothing
    # stayed under -60 dBFS for 10.15 ms, so the check for a lead-in failed.
    grid = "x" + " ." * 15 + (" | ." + " ." * 15) * 7
    text = (
        'id = "BM-TOLD-00"\nbpm = 128\nbars = 8\n'
        f'[voices.place]\ngrid = "{grid}"\nsound = {{ role = "place" }}\n'
    )
    monkeypatch.setattr(render, "load", lambda _: score.load_text(text))
    outcome = render.run("BM-TOLD-00", cfg_for(tmp_path), real, None, engine="supercollider")
    measured = {m["name"]: m for m in outcome.report["measurements"]}  # type: ignore[attr-defined]
    assert measured["lead-in before the first sound (ms)"]["passed"]
    assert measured["lead-in before the first sound (ms)"]["value"] < 2


RAINING = f"""
id = "BM-BED-00"
bpm = 120
bars = 16
[voices.hat]
grid = "x . . . x . . . x . . . x . . ."
sound = {{ role = "hat" }}
[voices.place]
grid = "x{" ." * 15} | .{" ." * 15}"
"""  # a stroke every 4 s


def _bed(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rules: str
) -> audio.Audio:
    """The stem of a bed under a hat, from a take that passes every check."""
    loaded = score.load_text(f"{RAINING}{rules}")
    monkeypatch.setattr(render, "load", lambda _: loaded)
    connection = db.connect(tmp_path / "data" / db.FILENAME)
    try:
        outcome = render.run(loaded.id, cfg_for(tmp_path, rate=RATE), real, connection)
    finally:
        connection.close()
    measured = cast("dict[str, Any]", outcome.report)["measurements"]
    assert [m for m in measured if not m["passed"]] == []
    return audio.read(outcome.folder / "stems" / "place.wav")[0]


@pytest.mark.req("REQ-BEN-30")
@pytest.mark.req("REQ-BEN-01")
def test_rain_goes_on_evenly_and_never_says_the_same_again(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fades = "params = { length = 6, attack = 2, release = 2, heavy = 0.8 }\n"
    stem = _bed(real, tmp_path, monkeypatch, f'{fades}sound = {{ role = "place" }}\n')
    strokes = [stem[n * 4 * RATE : (n + 1) * 4 * RATE] for n in range(1, 8)]
    for one, next_one in itertools.pairwise(audio.mono(s)[2 * RATE :] for s in strokes):
        assert abs(np.corrcoef(one, next_one)[0, 1]) < 0.05  # two strokes, each by itself
    both = np.mean([np.mean(np.square(s[: 2 * RATE])) for s in strokes])  # one goes, one comes
    alone = np.mean([np.mean(np.square(s[2 * RATE :])) for s in strokes])
    # Straight fades would dip by 1.8 dB there, and rain as loud as before swell by 3.
    assert 10 * math.log10(both / alone) == pytest.approx(0, abs=0.5)


@pytest.mark.req("REQ-ASM-22")
@pytest.mark.req("REQ-BEN-24")
def test_strokes_that_go_on_in_a_recording_play_it_as_if_without_a_stop(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = db.connect(tmp_path / "data" / db.FILENAME)
    try:
        street = add_sample(connection, tmp_path / "lib", "A street.wav", [], seconds=1.0)
    finally:
        connection.close()
    recording = np.random.default_rng(1).uniform(-0.3, 0.3, 40 * RATE)
    soundfile.write(str(tmp_path / "lib" / "A street.wav"), recording, RATE, subtype="PCM_24")
    stem = _bed(
        real, tmp_path, monkeypatch,
        "seconds = 4\nparams = { attack = 1, release = 1 }\n"
        "knobs = { start = [[1, 3], [17, 35]] }\n"  # as many seconds further in as went by
        f'sound = {{ role = "place", hash = "{street}", why = "rain", start = 3 }}\n',
    )  # fmt: skip
    heard = audio.mono(stem)[RATE : 31 * RATE]  # once the first stroke has come up
    played = recording[4 * RATE : 34 * RATE]
    gain = float(np.dot(heard, played) / np.dot(played, played))
    apart = float(np.sqrt(np.mean(np.square(heard - gain * played)) / np.mean(np.square(heard))))
    assert 20 * math.log10(apart) < -100  # -150 on 2027-01-02


# --- a take's code (REQ-BEN-23) -------------------------------------------------------------


def _run_code(real: SubprocessRunner, folder: Path, benchmark_id: str) -> Path:
    """Runs the take's own code with sclang, as someone without mph would."""
    tools = sc.find_tools(real)
    assert tools is not None
    code = folder / "supercollider"
    ran = real.run([tools.sclang, str(code / f"{benchmark_id}.scd")])
    assert ran.ok, (ran.stdout + ran.stderr)[-2000:]
    return code


@pytest.mark.req("REQ-BEN-23")
def test_a_mixed_takes_code_renders_its_master_sample_for_sample(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded = score.load_text(NEW_SYNTHS)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    outcome = render.run(
        loaded.id, cfg_for(tmp_path, rate=RATE), real, None, engine="supercollider"
    )
    assert outcome.report["files"]["supercollider"] == "supercollider/BM-SYNTHS.scd"  # type: ignore[index]
    code = _run_code(real, outcome.folder, loaded.id)
    mix, rate = audio.read(code / "mix.wav")
    master, _ = audio.read(outcome.folder / "master.wav")
    assert rate == RATE
    assert np.array_equal(mix, master)


MASTERED = """[master]
highpass = 25
maximizer = { boost = 12.0, ceiling = -2.1 }
loudness = -11
true_peak = -0.3
mono_below = 120
warmth = 1.5
glue = 2
clipper = 1
"""


@pytest.mark.req("REQ-BEN-23")
@pytest.mark.req("REQ-MST-08")
@pytest.mark.req("REQ-MST-10")
def test_a_mastered_takes_code_and_mphs_mastering_give_its_master_bit_for_bit(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The code renders the master as it was before mph's mastering. The stages at the
    # score's settings turn that into the take's master.wav, written as mph writes it:
    # in 32-bit floats (the limiter works in 64, so compared unrounded it differs by up
    # to half a 32-bit step, 3e-8 on the loudest samples, as first seen on Dean's Mac).
    loaded = score.load_text(NEW_SYNTHS.replace("[master]\nhighpass = 25\n", MASTERED))
    mastering = loaded.mastering
    assert mastering is not None and mastering.loudness is not None
    assert mastering.true_peak is not None
    monkeypatch.setattr(render, "load", lambda _: loaded)
    cfg = cfg_for(tmp_path, rate=RATE)
    outcome = render.run(loaded.id, cfg, real, None, engine="supercollider")
    code = _run_code(real, outcome.folder, loaded.id)
    mix, rate = audio.read(code / "mix.wav")
    ready, _ = stages.master(mix, rate, stages.Asked(120, 1.5, 2))
    chain = limiter.Chain.of(
        ready,
        rate,
        to_rate=cfg.audio.delivery_sample_rate,
        true_peak=mastering.true_peak,
        clip_db=mastering.clipper,
    )
    made = limiter.to_loudness(chain, mastering.loudness)
    master, _ = audio.read(outcome.folder / "master.wav")
    assert not np.array_equal(mix, master)  # it did master the take
    assert np.array_equal(np.asarray(made.audio, dtype=np.float32), master)


@pytest.mark.req("REQ-BEN-23")
def test_an_unmixed_takes_code_renders_each_voice_and_their_sum(
    real: SubprocessRunner, tmp_path: Path
) -> None:
    outcome = render.run(
        "BM-DRUM-02", cfg_for(tmp_path, rate=RATE), real, None, engine="supercollider"
    )
    code = _run_code(real, outcome.folder, "BM-DRUM-02")
    voices, _ = audio.read(code / "voices.wav")
    for n, voice in enumerate(score.load("BM-DRUM-02").voices):
        stem, _ = audio.read(outcome.folder / "stems" / f"{voice.name}.wav")
        assert np.array_equal(voices[:, 2 * n : 2 * n + 2], stem), voice.name
    mix, _ = audio.read(code / "mix.wav")
    master, _ = audio.read(outcome.folder / "master.wav")
    assert mix.shape == master.shape
    assert float(np.abs(mix - master).max()) < 1e-6  # summed in 32 bits, not 64


@pytest.mark.req("REQ-BEN-23")
@pytest.mark.req("REQ-FBK-09")
def test_a_saved_takes_code_run_in_its_own_folder_finds_its_recordings(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`sclang <id>.scd`, as the bundle's README says; the recordings are a folder up."""
    conn = db.connect(tmp_path / "data" / db.FILENAME)
    note = add_sample(conn, tmp_path / "lib", "One note.wav", [], freq=523.25, seconds=1.0)
    loaded, cfg = tune(note), cfg_for(tmp_path, rate=RATE)
    monkeypatch.setattr(render, "load", lambda _: loaded)
    try:
        outcome = render.run(loaded.id, cfg, real, conn, engine="supercollider")
        report = outcome.report
        made = bundle.make(report, outcome.folder, runner=real, conn=conn, data_dir=cfg.data_dir)
    finally:
        conn.close()
    saved = bundle.write_folder(made, tmp_path / "saved")
    monkeypatch.chdir(saved / "supercollider")
    tools = sc.find_tools(real)
    assert tools is not None
    ran = real.run([tools.sclang, f"{loaded.id}.scd"])
    assert ran.ok, (ran.stdout + ran.stderr)[-2000:]
    voices, _ = audio.read(Path("voices.wav"))
    stem, _ = audio.read(saved / "stems" / "kalimba.wav")
    assert np.array_equal(voices, stem) and float(np.abs(stem).max()) > 0.01


# --- a track assembled from a brief (REQ-ASM-08) -----------------------------------------


@pytest.mark.req("REQ-ASM-08")
def test_a_block_assembled_from_the_repos_parts_passes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path
) -> None:
    """The example made from a brief, with the parts it has as they are now."""
    cfg = cfg_for(tmp_path, rate=96000)
    folder = tmp_path / "mine" / "acid-clave"
    folder.mkdir(parents=True)
    for name in (projects.BRIEF_FILE, projects.ASSEMBLED_FILE):
        shutil.copy(projects.EXAMPLES / folder.name / name, folder)
    asked = brief.load(folder)
    had = project.had(folder, asked)
    found = assemble.assemble(asked, registry.discover(), cfg.master, cfg.audio, had=had)
    project.write(folder, found, force=True)
    projects.use(projects.Settings(examples=False, folders=(folder.parent,)))
    outcome = render.run(found.block_id, cfg, real, None, engine="supercollider")
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
