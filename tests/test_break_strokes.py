"""scripts/break_strokes.py: a break's strokes, for the pads it is cut to
(spec/components/benchmarks.md: REQ-BEN-27)."""

from __future__ import annotations

import importlib.util
import json
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from mph.bench import audio
from tests.bench.test_chop import drum_break

pytestmark = pytest.mark.req("REQ-BEN-27")

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "break_strokes.py"
BPM = 170
SIXTEENTH = 60 / BPM / 4
KICKS, SNARES = (0, 10, 16, 22, 26), (4, 12, 15, 20, 28)  # drum_break's, over two bars
LATE = 0.012


@pytest.fixture(scope="module")
def finder() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("break_strokes", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["break_strokes"] = module  # its dataclass looks its module up
    spec.loader.exec_module(module)
    yield module
    del sys.modules["break_strokes"]


@pytest.fixture
def recording(tmp_path: Path) -> Path:
    path = tmp_path / "break.wav"
    drum_break(path, bpm=BPM)
    return path


def test_every_stroke_of_a_break_is_found_where_it_starts(
    finder: ModuleType, recording: Path
) -> None:
    data, rate = audio.read(recording)
    found = finder.strokes(audio.mono(data), rate)
    assert len(found) == 32  # a hat on every sixteenth, some under a kick or a snare
    for step, stroke in enumerate(found):
        assert stroke.start_s == pytest.approx(step * SIXTEENTH, abs=0.002)
        following = found[step + 1].start_s if step < 31 else len(data) / rate
        assert stroke.end_s == pytest.approx(following)
    kinds = {step: stroke.kind for step, stroke in enumerate(found)}
    assert {s for s, kind in kinds.items() if "snare" in kind} == set(SNARES)
    kicks = {s for s, kind in kinds.items() if kind == finder.KICK}
    rings = {step + 1 for step in KICKS}  # a hat with a long kick's low end still under it
    assert set(KICKS) <= kicks <= {*KICKS, *rings}


def test_a_kick_starts_where_its_body_does_and_not_at_a_hats_click(finder: ModuleType) -> None:
    """As one does in a funk break of Dean's: cut at the click, it lost its first 16 ms."""
    rate = 44100
    t = np.arange(rate // 4) / rate
    body = np.sin(2 * np.pi * 60 * t) * np.exp(-t * 14)
    click = np.diff(np.random.default_rng(7).uniform(-1, 1, 801)) * np.exp(-t[:800] * 150)
    signal = np.random.default_rng(1).normal(0, 1e-3, rate)
    signal[20000 : 20000 + len(body)] += 0.5 * body
    signal[20800:21600] += 0.5 * click  # 18 ms later
    (stroke,) = finder.strokes(signal.astype(np.float32), rate)
    assert stroke.start_s == pytest.approx(20000 / rate, abs=0.002)
    assert stroke.kind == finder.KICK


def test_a_cut_list_has_each_pads_own_kind_of_stroke(
    finder: ModuleType, recording: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert finder.main([str(recording), "--bpm", str(BPM)]) == 0
    said = capsys.readouterr().out
    assert "32 strokes, 170 BPM" in said and " 1.11 " in said  # the kick on step 11 of bar 1
    cuts = json.loads(said[said.index("cuts = ") + len("cuts = ") :])
    steps = [round(start / SIXTEENTH) for start, _ in cuts]
    assert len(cuts) == 16
    assert {steps[pad - 1] for pad in (1, 6, 9, 14)} <= set(KICKS)
    assert {steps[pad - 1] for pad in (3, 7, 11, 15)} <= set(SNARES)
    hats = {steps[pad - 1] for pad in (2, 5, 8, 13)}
    assert hats.isdisjoint({*KICKS, *SNARES})


def test_pads_that_start_late_are_named(
    finder: ModuleType, recording: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two live breaks were cut up to 28 ms into their strokes, which no check of a
    render could see: each plays as it is cut (2027-01-02)."""
    at = [step * SIXTEENTH for step in (0, 4)]
    cuts = [[at[0], at[0] + 0.08], [at[1] + LATE, at[1] + 0.08]]
    score = tmp_path / "BM-CUT-00.toml"
    score.write_text(f'[voices.break.sound]\nhash = "ab"\ncuts = {cuts}\n')
    assert tomllib.loads(score.read_text())["voices"]
    assert finder.main([str(recording), "--score", str(score)]) == 0
    on_time, late = capsys.readouterr().out.splitlines()
    assert "late" not in on_time and "+12" in late and "its attack is gone" in late
    score.write_text("bpm = 170\n")
    assert finder.main([str(recording), "--score", str(score)]) == 1
    assert "has no cuts of" in capsys.readouterr().err
    assert finder.main(["no-such-sound"]) == 1
