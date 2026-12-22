"""Renders with the real SuperCollider (marker ``tools``; skipped without it).

Run with ``uv run pytest -m tools`` on a machine with SuperCollider installed.
CI skips these: unit tests never touch real apps (REQ-ENG-03, REQ-ENG-06).
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from mph.bench import audio, kit, levels, limiter, projects, render, sc, score
from mph.brief import assemble, brief, project
from mph.catalogue import db
from mph.parts import registry
from mph.proc import SubprocessRunner
from tests.bench import test_phrases as phrases
from tests.bench.test_render import cfg_for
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
    """Render a score with the real SuperCollider; every check passes, and the
    master comes back."""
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
    return master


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
"""


@pytest.mark.req("REQ-BEN-23")
@pytest.mark.req("REQ-MST-08")
def test_a_mastered_takes_code_and_mphs_limiter_give_its_master_bit_for_bit(
    real: SubprocessRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The code renders the master as it was before mph's limiter. The limiter at the
    # score's settings turns that into the take's master.wav, written as mph writes it:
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
    made = limiter.to_loudness(
        mix,
        rate,
        target=mastering.loudness,
        ceiling_db=mastering.ceiling,
        true_peak=mastering.true_peak,
        to_rate=cfg.audio.delivery_sample_rate,
    )
    master, _ = audio.read(outcome.folder / "master.wav")
    assert not np.array_equal(mix, master)  # the limiter did master the take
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


# --- a track assembled from a brief (REQ-ASM-08) -----------------------------------------


@pytest.mark.req("REQ-ASM-08")
def test_a_block_assembled_from_the_repos_parts_passes_with_real_supercollider(
    real: SubprocessRunner, tmp_path: Path
) -> None:
    """The first example made from a brief, assembled from the parts as they are now."""
    cfg = cfg_for(tmp_path, rate=96000)
    folder = tmp_path / "mine" / "detroit-jersey-groove"
    folder.mkdir(parents=True)
    shutil.copy(projects.EXAMPLES / folder.name / projects.BRIEF_FILE, folder)
    found = assemble.assemble(brief.load(folder), registry.discover(), cfg.master, cfg.audio)
    project.write(folder, found)
    projects.use(projects.Settings(examples=False, folders=(folder.parent,)))
    outcome = render.run(found.block_id, cfg, real, None, engine="supercollider")
    failures = [m for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
