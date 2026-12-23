"""scripts/delivery_paths.py: one song out of Renoise two ways (spec/components/benchmarks.md:
BM-MST-03), measured on made-up files and run through the fake Renoise."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest
import soundfile
from scipy import signal

from mph.bench import audio, render, score
from mph.renoise import bridge
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.test_render import cfg_for, renoise_ready, runner
from tests.renoise.test_mixer import ARRANGED

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "delivery_paths.py"
RATE = 48000


@pytest.fixture(scope="module")
def paths() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("delivery_paths", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["delivery_paths"] = module  # its dataclasses look their module up
    spec.loader.exec_module(module)
    yield module
    del sys.modules["delivery_paths"]


def music(seconds: float = 6.0) -> np.ndarray:
    """Noise with every octave in it, a little different in each channel."""
    rng = np.random.default_rng(3)
    frames = round(seconds * RATE)
    shared, own = rng.standard_normal((frames, 1)), rng.standard_normal((frames, 2))
    return np.asarray(0.05 * shared + 0.01 * own)


def stepped(data: np.ndarray, bits: int, *, dither: bool) -> np.ndarray:
    """``data`` in steps of ``bits``, cut off or with triangular dither."""
    scale, rng = 2.0 ** (bits - 1), np.random.default_rng(4)
    noise = rng.uniform(-0.5, 0.5, data.shape) + rng.uniform(-0.5, 0.5, data.shape)
    return np.asarray(np.round(data * scale + (noise if dither else 0.0)) / scale)


@pytest.mark.req("BM-MST-03")
def test_a_late_and_darker_file_is_told_apart_from_a_step_of_bits(paths: ModuleType) -> None:
    through = music()
    late_s = 3.4 / RATE  # three samples and a bit
    dull = signal.sosfilt(signal.butter(1, 9000, fs=RATE, output="sos"), through, axis=0)
    direct = paths.moved(dull, -late_s, RATE)
    files = {
        paths.HIGH: through,
        paths.AGAIN: through + 1e-7 * music()[::-1],
        paths.FLOAT: direct,
        paths.REPEAT: direct + 1e-9 * through,
        paths.DIRECT: stepped(direct, 24, dither=True),
    }
    found = paths.compared(files, RATE, 24)
    # Its filter delays it too, by 1 / (2 pi 9 kHz) = 18 us, under its corner.
    assert found.lag_us == pytest.approx(1e6 * late_s + 17.0, abs=2.0)
    apart = {band.hz: band.apart for band in found.bands}
    assert apart[1000.0] == pytest.approx(0.0, abs=0.2)
    assert apart[16000.0] < -4.0
    left = {band.hz: band.left for band in found.bands}
    assert left[500.0] < -40.0 < -10.0 < left[16000.0]
    assert found.left_twice < -130.0
    assert found.step_error == pytest.approx(paths.DITHERED, abs=0.01)
    files[paths.DIRECT] = stepped(direct, 24, dither=False)
    cut = paths.compared(files, RATE, 24)
    assert cut.step_error == pytest.approx(paths.CUT, abs=0.01)
    assert "24 bits add 0.29 of a step (-149 dBFS): cut off" in paths.said(cut, 24)
    assert "24 bits add 0.50 of a step (-144 dBFS): dithered" in paths.said(found, 24)
    # Noise nine steps deep is a dither of Renoise's own, unless two float files differ so too.
    noisy = 9.0 * 2.0**-23 * np.random.default_rng(5).standard_normal(direct.shape)
    files[paths.DIRECT] = direct + noisy
    own = paths.said(paths.compared(files, RATE, 24), 24)
    assert "add 9.0" in own and "an error of its own, where a plain dither adds 0.50" in own
    files[paths.REPEAT] = direct + noisy[::-1]
    assert "two files in float differ by 9.0" in paths.said(paths.compared(files, RATE, 24), 24)


@pytest.mark.lua
@pytest.mark.req("BM-MST-03")
@pytest.mark.req("REQ-REN-03")
def test_a_song_goes_out_both_ways_and_the_pair_is_there_to_hear_blind(
    paths: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(render, "load", lambda _: score.load_text(ARRANGED))
    cfg = cfg_for(tmp_path, rate=2 * RATE)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    here = paths.Here(cfg, runner(), home, fake.clock())
    folder = tmp_path / "ab"
    text = paths.compare(paths.arguments(["BM-ARR", "--pair", str(folder)]), here)
    song = fake.performed[0]["songs"][0]
    asked = [(r["file"].rsplit("/", 1)[1], r.get("rate"), r.get("bits")) for r in song["renders"]]
    assert asked == [
        ("warm-up.wav", None, None),
        ("high.wav", None, None),
        ("again-high.wav", None, None),
        ("direct.wav", RATE, 24),
        ("direct-float.wav", RATE, None),
        ("again-float.wav", RATE, None),
    ]
    assert "through mph" in text and "kept in" in text
    (kept,) = (cfg.data_dir / "renders").rglob("paths.json")
    found = json.loads(kept.read_text("utf-8"))
    assert found["left_twice"] < -100.0  # the fake plays the same song the same way
    assert abs(found["lag_us"]) < 1.0
    assert not list(kept.parent.rglob("*.wav")) or all(
        "sounds" in p.parts or "clips" in p.parts for p in kept.parent.rglob("*.wav")
    )
    # Both files are as delivered, at one loudness, and only the key says which is which.
    files = {name: soundfile.info(str(folder / name)) for name in ("one.aiff", "two.aiff")}
    assert {(i.samplerate, i.subtype, i.format) for i in files.values()} == {
        (RATE, "PCM_24", "AIFF")
    }
    loudness = [audio.integrated_lufs(audio.read(folder / name)[0], RATE) for name in files]
    assert loudness[0] == pytest.approx(loudness[1], abs=0.05)
    said = (folder / "which-is-which.txt").read_text("utf-8")
    assert "through mph" in said and "straight from Renoise" in said


@pytest.mark.req("BM-MST-03")
def test_it_says_why_it_cant_compare(
    paths: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["delivery_paths.py", "BM-NOPE-00"])
    assert paths.main() == 2
    assert "BM-NOPE-00" in capsys.readouterr().err
