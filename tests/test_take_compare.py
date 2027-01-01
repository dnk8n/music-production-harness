"""scripts/take_compare.py: a take's sound against a target's (spec/components/mix.md:
REQ-MIX-05)."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from mph.bench import audio

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "take_compare.py"
RATE = 48000
SECONDS = 2.0


@pytest.fixture(scope="module")
def compare() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("take_compare", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["take_compare"] = module  # its dataclasses look their module up
    spec.loader.exec_module(module)
    yield module
    del sys.modules["take_compare"]


def sine(hz: float, db: float = -12.0) -> np.ndarray:
    t = np.arange(round(SECONDS * RATE)) / RATE
    return (10 ** (db / 20) * np.sin(2 * np.pi * hz * t)).astype(np.float32)[:, None]


def noise(db: float, seed: int, *, wide: bool = True) -> np.ndarray:
    rng = np.random.default_rng(seed)
    left = rng.standard_normal(round(SECONDS * RATE))
    right = rng.standard_normal(len(left)) if wide else left
    return (10 ** (db / 20) * np.stack([left, right], 1)).astype(np.float32)


def rendered(data: Path, benchmark: str, take: str, stems: dict[str, np.ndarray]) -> Path:
    folder = data / "renders" / benchmark / f"{benchmark.lower().replace('-', '')}0000000"
    for voice, sound in stems.items():
        audio.write_float(folder / "stems" / f"{voice}.wav", sound, RATE)
    report = {
        "variant": take,
        "score_hash": folder.name,
        "rendered_at": "2026-12-05T17:00:00Z",
        "files": {"delivery": f"{benchmark}.aiff", "stems": [f"stems/{v}.wav" for v in stems]},
    }
    (folder / "report.json").write_text(json.dumps(report), "utf-8")
    return folder


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings = tmp_path / "mph.toml"
    settings.write_text(f'[paths]\ndata_dir = "{(tmp_path / "data").as_posix()}"\n', "utf-8")
    monkeypatch.setenv("MPH_CONFIG", str(settings))
    return tmp_path / "data"


@pytest.mark.req("REQ-MIX-05")
def test_a_stem_is_measured_by_its_brightness_bands_width_and_partial(
    compare: ModuleType,
) -> None:
    kick = compare.measure(sine(57.0), RATE)
    assert kick.peak_hz == pytest.approx(57.0, abs=1.0)
    assert kick.centroid_hz == pytest.approx(57.0, abs=3.0)
    assert kick.bands_db[0] > -0.5  # all of it in the sub band
    assert kick.width_db == compare.MONO_DB  # a mono stem is heard in the middle

    hiss = compare.measure(noise(-20.0, 1), RATE)
    assert hiss.width_db == pytest.approx(0.0, abs=0.5)  # left and right apart: as wide as can be
    assert hiss.bands_db[0] == pytest.approx(10 * np.log10(40 / 19980), abs=1.0)  # by bandwidth
    assert hiss.bands_db[-1] == pytest.approx(10 * np.log10(12000 / 19980), abs=0.5)
    assert compare.measure(noise(-20.0, 1, wide=False), RATE).width_db == compare.MONO_DB


@pytest.mark.req("REQ-MIX-05")
def test_a_take_is_compared_with_its_target_role_by_role_widest_gap_first(
    compare: ModuleType, data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The take's kick is tuned to C2 and its hat is 18 dB louder; it has a
    # horn the target hasn't, and the target has vocals.
    theirs = {"kick": sine(55.0), "hat": noise(-20.0, 3, wide=False), "vox": sine(440.0)}
    rendered(data, "BM-TAK-00", "renoise",
             {"kick": sine(65.41), "hat": noise(-2.0, 2), "horn": sine(330.0)})  # fmt: skip
    rendered(data, "BM-TGT-00", "renoise", theirs)

    assert compare.main(["BM-TAK-00", "BM-TGT-00"]) == 0
    said = capsys.readouterr().out
    assert said.startswith("BM-TAK-00's renoise take (")
    assert "against BM-TGT-00's renoise take (" in said
    assert "Left out: horn (only BM-TAK-00), vox (only BM-TGT-00)." in said
    assert "65.4 Hz C2 +0" in said and "55.0 Hz A1 +0" in said  # each kick's body, by note
    widest = said.split("Widest gaps, the take's minus the target's:\n")[1].splitlines()
    assert widest[0] == "  hat loudness: +18.00 LU (4.1 against -13.9 LUFS)"
    # The take's kick sits in the low band, where the target's is all sub.
    assert sorted(widest[1:3]) == [
        "  kick low (60-250 Hz): +40.00 dB (-0.0 dB against under -40 dB of its energy)",
        "  kick sub (20-60 Hz): -40.00 dB (under -40 dB against -0.0 dB of its energy)",
    ]
    assert any(line.startswith("  kick level: -12.") for line in widest)  # its hat drowns it
    assert any(line.startswith("  hat level: +") for line in widest)
    assert "  hat width: +30.0" in said  # as wide as can be, where the target's is mono
    assert "partial       none (a noise)   target none (a noise)" in said
    assert not any(line.startswith("  kick centroid") for line in widest)  # a quarter octave


PADS = """id = "BM-TAK-00"
title = "Pads"
bpm = 120
bars = 4
styles = { jungle = 1.0 }
[roles]
four = "kick"
weight = "kick"
[voices.four]
grid = "x . . . x . . . x . . . x . . ."
sound = { synth = "mph_kick909" }
[voices.weight]
grid = "x . . . x . . . x . . . x . . ."
sound = { synth = "mph_kick909" }
"""


@pytest.mark.req("REQ-MIX-05", "REQ-PRT-03")
def test_voices_of_one_role_are_compared_together_and_where_they_play(
    compare: ModuleType, data: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two layers of a kick are as loud as another track's one, though the track they are
    in goes on for longer without them."""
    folder = tmp_path / "tracks" / "pads"
    folder.mkdir(parents=True)
    (folder / "project.toml").write_text('name = "Pads"\n', "utf-8")
    (folder / "BM-TAK-00.toml").write_text(PADS, "utf-8")
    with (tmp_path / "mph.toml").open("a", encoding="utf-8") as settings:
        settings.write(f'[projects]\nfolders = ["{folder.parent.as_posix()}"]\n')
    layer, one = sine(55.0, -18.0206), sine(55.0, -12.0)
    long, short = ((0, 10 * RATE), (0, 0)), ((0, RATE), (0, 0))
    layers = dict.fromkeys(("four", "weight"), np.pad(layer, long))
    rendered(data, "BM-TAK-00", "renoise", layers)
    rendered(data, "BM-TGT-00", "renoise", {"kick": np.pad(one, short)})
    assert compare.main(["BM-TAK-00", "BM-TGT-00"]) == 0
    said = capsys.readouterr().out
    assert "Left out" not in said
    own, target = re.findall(r"kick\n  loudness +(\S+) LUFS target +(\S+)", said)[0]
    assert float(own) == pytest.approx(float(target), abs=0.5)
    assert "Widest gaps, the take's minus the target's:\n  none" in said


@pytest.mark.req("REQ-MIX-05")
def test_a_take_with_no_render_or_no_stems_is_named(
    compare: ModuleType, data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = rendered(data, "BM-TAK-00", "renoise", {"kick": sine(55.0)})
    rendered(data, "BM-TGT-00", "renoise", {"kick": sine(55.0)})
    assert compare.main(["BM-TAK-00", "BM-TGT-00", "--take", "supercollider"]) == 2
    assert "BM-TAK-00 has no supercollider take" in capsys.readouterr().err

    (folder / "stems" / "kick.wav").unlink()  # pruned (REQ-RET-01)
    assert compare.main(["BM-TAK-00", "BM-TGT-00"]) == 2
    assert "has no stems on disk for kick" in capsys.readouterr().err
