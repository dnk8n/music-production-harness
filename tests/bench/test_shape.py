"""What a master is short of, in words (spec/components/mastering.md, REQ-MST-11)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import scipy.signal

from mph.bench import commands, render, score, shape
from tests.bench.test_mix import MIXED
from tests.bench.test_render import cfg_for, runner

RATE = 48000
SECONDS = 8.0


def gain(db: float) -> float:
    return float(10 ** (db / 20))


def spread(tilts: dict[tuple[float, float], float], seed: int = 5) -> np.ndarray:
    """Eight seconds of noise that falls 4.5 dB an octave, as electronic music does, with
    more or less of it between some frequencies (Hz), in dB."""
    count = round(SECONDS * RATE)
    freqs = np.fft.rfftfreq(count, 1 / RATE)
    level = np.zeros(len(freqs))
    heard = (freqs >= 30) & (freqs < 16000)
    level[heard] = 10 ** (-4.5 * np.log2(freqs[heard] / 1000) / 20)
    level *= 0.1 * count / math.sqrt(2 * float(np.sum(level**2)))  # 0.1 rms, before the tilts
    for (low, high), db in tilts.items():
        level[(freqs >= low) & (freqs < high)] *= gain(db)
    phases = np.random.default_rng(seed).uniform(0, 2 * np.pi, len(freqs))
    return np.fft.irfft(level * np.exp(1j * phases), count)


def pumped(wave: np.ndarray, gap_db: float) -> np.ndarray:
    """The same with a beat in it: loud for half of each half second, then ``gap_db`` down."""
    at = np.arange(len(wave)) / RATE
    level = np.where((at % 0.5) < 0.25, 1.0, gain(-gap_db))
    smooth = scipy.signal.sosfiltfilt(scipy.signal.butter(1, 40, fs=RATE, output="sos"), level)
    return np.asarray(wave * smooth)


def track(
    tilts: dict[tuple[float, float], float] | None = None, *, sides_db: float = -7, gap: float = 12
) -> np.ndarray:
    middle = pumped(spread(tilts or {(30, 120): 4.0}), gap)
    sides = pumped(spread({}, seed=6), gap) * gain(sides_db)
    return np.asarray(np.stack([middle + sides, middle - sides], axis=1) / 4)


def words(data: np.ndarray) -> list[str]:
    return [said.split(":")[0] for said in shape.words(shape.of(data, RATE))]


@pytest.mark.req("REQ-MST-11")
def test_a_track_like_the_ones_that_sound_full_gets_no_word() -> None:
    found = shape.of(track(), RATE)
    assert shape.words(found) == ()
    assert found.lows == pytest.approx(4.0, abs=1.0)
    assert found.top == pytest.approx(0.0, abs=1.0)
    assert found.width == pytest.approx(-7.0, abs=1.0)
    assert found.gap == pytest.approx(12.0, abs=2.5)
    kept = json.loads(json.dumps(found.to_dict()))
    assert kept["says"] == [] and len(kept["bands_hz"]) == len(kept["tone_db"]) == 9
    assert kept["lows_db"] == found.lows and kept["gap_db"] == found.gap


@pytest.mark.req("REQ-MST-11")
@pytest.mark.parametrize(
    ("data", "word"),
    [
        (track({(30, 120): 14.0}), "boomy"),  # a sub over everything
        (track({(30, 120): -6.0}), "thin"),
        (track({(30, 120): 4.0, (4000, 16000): 9.0}), "sharp"),  # a hiss
        (track({(30, 120): 4.0, (4000, 16000): -30.0}, sides_db=-11), "dull"),
        (track(sides_db=-60), "narrow"),  # a mono mix
        (track(sides_db=0), "loose"),
        (track(gap=45), "empty"),  # a kick and nothing round it
        (track(gap=0.5), "dense"),
    ],
)
def test_each_thing_that_is_out_of_line_gets_its_word(data: np.ndarray, word: str) -> None:
    assert words(data) == [word]


# The loudest minute of the masters that Dean loves, of a record Dean plays, and of
# the one Dean heard as "cold, one dimensional and empty": tone, sides and gaps (dB), an
# octave each from 30 Hz (measured 2026-12-23, docs/research/warmth-and-depth.md).
LOVED = {
    "the free remix's club master, in Renoise": (
        (-0.7, -0.4, 1.2, 1.5, 0.9, -1.8, -1.8, -2.3, -4.6),
        (-30.1, -25.1, -15.0, -6.4, -4.7, -5.1, -6.8, -6.5, -7.5),
        (17.1, 17.0, 14.0, 13.5, 12.2, 13.2, 16.9, 16.8, 16.7),
    ),
    "the free remix in SuperCollider": (
        (5.4, 3.5, 0.2, 2.2, 1.2, 0.1, -3.7, -1.3, 1.4),
        (-41.0, -20.6, -12.4, -6.9, -5.5, -6.6, -8.3, -15.8, -18.1),
        (23.5, 22.3, 20.1, 8.8, 10.1, 14.4, 11.0, 16.7, 17.3),
    ),
    "remix 1 in Renoise": (
        (-0.2, 1.9, -1.0, 0.4, 0.6, 0.0, 0.0, 0.7, 0.2),
        (-26.1, -22.2, -12.7, -10.4, -10.4, -10.4, -12.2, -9.1, -7.8),
        (27.5, 26.7, 20.2, 11.0, 11.5, 14.0, 15.3, 13.3, 13.0),
    ),
    "All night long in SuperCollider": (
        (1.6, 1.6, -2.8, 1.7, 1.8, 1.3, -2.0, -3.8, -3.4),
        (-45.6, -30.7, -13.9, -6.0, -5.8, -6.9, -8.5, -12.0, -15.7),
        (18.1, 21.8, 7.5, 8.5, 10.0, 14.6, 12.7, 8.3, 12.0),
    ),
    "It's a beat in SuperCollider": (
        (4.4, 4.6, -1.1, 0.5, 2.4, 1.2, -3.0, -5.0, -0.7),
        (-49.1, -35.0, -17.6, -9.5, -8.4, -11.3, -9.0, -10.4, -13.5),
        (22.7, 21.6, 11.5, 10.6, 12.6, 16.9, 15.7, 16.2, 27.7),
    ),
    "the Love Train record": (
        (4, 6, 5, -3, -1, -1, -1, 0, -1),
        (-39, -35, -20, -7, -8, -9, -13, -18, -16),
        (18, 15, 14, 16, 20, 15, 20, 16, 16),
    ),
}
COLD = (
    (0, 1, -1, 1, 2, 0, -1, -5, -3),
    (-37, -25, -22, -12, -10, -10, -10, -13, -14),
    (34, 32, 25, 14, 14, 20, 22, 24, 31),
)


@pytest.mark.req("REQ-MST-11")
@pytest.mark.parametrize("name", LOVED)
def test_what_dean_loves_gets_no_word(name: str) -> None:
    assert shape.words(shape.Shape(0.0, *LOVED[name])) == ()


@pytest.mark.req("REQ-MST-11")
def test_what_dean_heard_as_empty_is_called_empty() -> None:
    (said,) = shape.words(shape.Shape(0.0, *COLD))
    assert said.startswith("empty: it falls 23 dB between hits")


@pytest.mark.req("REQ-MST-11")
def test_the_loudest_minute_is_where_the_music_is_not_where_the_bass_is() -> None:
    at = np.arange(120 * RATE) / RATE
    sub = np.where(at < 60, 0.9 * np.sin(2 * np.pi * 45 * at), 0.0)
    tune = np.where(at >= 60, 0.2 * np.sin(2 * np.pi * 440 * at), 0.0)
    both = np.stack([sub + tune] * 2, axis=1)
    assert shape.of(both, RATE).from_s == pytest.approx(60, abs=1)


@pytest.mark.req("REQ-MST-11")
def test_silence_and_a_second_of_sound_have_a_shape_too() -> None:
    for data in (np.zeros((RATE, 2)), track()[: RATE // 10]):
        found = shape.of(data, RATE)
        assert all(math.isfinite(v) for v in (*found.tone_db, *found.sides_db, *found.gaps_db))


@pytest.mark.req("REQ-MST-11")
@pytest.mark.req("REQ-MST-07")
def test_a_mastered_takes_report_and_its_line_say_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    master = "[master]\nmaximizer = { boost = 11, ceiling = -1.2 }\nloudness = -9\nsettle = true\n"
    cfg = cfg_for(tmp_path)

    def trial(master: str) -> dict[str, Any]:
        monkeypatch.setattr(render, "load", lambda _: score.load_text(MIXED.format(master=master)))
        return render.run("BM-MIX", cfg, runner(), None, home=tmp_path, stems=False).report

    report = trial(master)
    held = report["shape"]
    assert held["says"]  # sines, so there is plenty to say
    commands.print_report(report)
    out = capsys.readouterr().out
    assert "  shape  loudest 3 s" in out and f"width {held['width_db']:+g}, gap" in out
    assert "  master " in out and " dB of boost, " in out  # what mph's mastering did (REQ-MST-10)
    assert all(said in out for said in held["says"])
    assert "on the way out" not in out  # mph's limiter leaves next to nothing to turn down
    commands.print_report({**report, "delivery_gain_db": -0.01})
    assert "on the way out" not in capsys.readouterr().out
    commands.print_report({**report, "delivery_gain_db": -0.31})  # a Renoise master's may
    assert "dBTP, then -0.31 dB on the way out   " in capsys.readouterr().out
    assert "shape" not in trial("")  # a pattern isn't a master
