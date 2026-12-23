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
    return np.stack([middle + sides, middle - sides], axis=1) / 4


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
        (track({(30, 120): 4.0, (4000, 16000): -12.0}), "dull"),
        (track(sides_db=-60), "narrow"),  # a mono mix
        (track(sides_db=0), "loose"),
        (track(gap=45), "empty"),  # a kick and nothing round it
        (track(gap=0.5), "dense"),
    ],
)
def test_each_thing_that_is_out_of_line_gets_its_word(data: np.ndarray, word: str) -> None:
    assert words(data) == [word]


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
    assert "shape" not in trial("")  # a pattern isn't a master
