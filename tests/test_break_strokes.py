"""scripts/break_strokes.py: a break's strokes, for the pads it is cut to
(spec/components/benchmarks.md: REQ-BEN-27)."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from mph import config
from mph.bench import audio
from mph.bench.checks import EDGE_LIMIT
from mph.catalogue import db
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
        assert following - 0.01 <= stroke.end_s <= following
    kinds = {step: stroke.kind for step, stroke in enumerate(found)}
    assert {s for s, kind in kinds.items() if "snare" in kind} == set(SNARES)
    kicks = {s for s, kind in kinds.items() if kind == finder.KICK}
    rings = {step + 1 for step in KICKS}  # a hat with a long kick's low end still under it
    assert set(KICKS) <= kicks <= {*KICKS, *rings}


def test_a_stroke_doesnt_click_whichever_way_it_is_played(recording: Path) -> None:
    """A funk break's snare ended half a millisecond into the next hit, so played backwards
    it began with a click in Renoise (2027-01-02). A kick's ring is loud at most places."""
    data, rate = audio.read(recording)
    signal = audio.mono(data)
    peak = float(np.abs(signal).max())
    found = audio.strokes(signal, rate)
    assert len(found) == 32
    for start, frames in found:
        # As a score has it: to a hundredth of a millisecond.
        piece = signal[round(round(start / rate, 5) * rate) :][:frames]
        assert audio.cut_click(piece, rate, peak) < 1.5
        if start + frames < len(signal):  # the last one rings on past the recording's end
            assert audio.cut_click(piece[::-1], rate, peak) <= 1.0
    into_the_next = round((4 * SIXTEENTH + 0.0005) * rate)
    spoilt = signal[found[3][0] : into_the_next]
    assert audio.cut_click(spoilt[::-1], rate, peak) > EDGE_LIMIT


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


def test_a_softer_stroke_just_before_a_hit_isnt_its_start(finder: ModuleType) -> None:
    """A funk break's kick has a light stroke 24 ms before it. Started there, the kick came
    that much after its beat (2027-01-02)."""
    rate, at = 44100, 20000
    rng = np.random.default_rng(3)
    t = np.arange(rate // 4) / rate
    signal = rng.normal(0, 0.04, rate)  # what rings on in a break while nothing is struck
    light = round(0.024 * rate)
    signal[at - light : at] += 0.2 * rng.normal(0, 1, light) * np.exp(-t[:light] * 60)
    signal[at : at + len(t)] += 0.5 * np.sin(2 * np.pi * 60 * t) * np.exp(-t * 14)
    signal[at : at + 200] += 0.3 * rng.normal(0, 1, 200)
    starts = [stroke.start_s for stroke in finder.strokes(signal.astype(np.float32), rate)]
    assert min(starts, key=lambda s: abs(s - at / rate)) == pytest.approx(at / rate, abs=0.002)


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


def test_pads_that_arent_one_whole_stroke_are_named(
    finder: ModuleType, recording: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two live breaks were cut up to 28 ms into their strokes, which no check of a
    render could see: each plays as it is cut (2027-01-02)."""
    data, rate = audio.read(recording)
    whole = [(start / rate, (start + n) / rate) for start, n in audio.strokes(data[:, 0], rate)]
    kick, snare = whole[0], whole[4]
    cuts = [
        kick,
        (snare[0] + LATE, snare[1]),
        (snare[0], whole[5][0] + 0.006),
        (snare[0], 5 * SIXTEENTH + 0.0005),
    ]
    score = tmp_path / "BM-CUT-00.toml"
    rows = [[round(at, 5) for at in piece] for piece in cuts]
    score.write_text(f'[voices.break.sound]\nhash = "ab"\ncuts = {rows}\n')
    assert finder.main([str(recording), "--score", str(score)]) == 0
    fine, late, over, clicks = capsys.readouterr().out.splitlines()
    assert fine.split()[-1] == "kick"  # and nothing to say of it
    assert "+12" in late and "its attack is gone" in late
    assert "it ends 6 ms into the next" in over
    assert "it clicks if played backwards" in clicks
    score.write_text("bpm = 170\n")
    assert finder.main([str(recording), "--score", str(score)]) == 1
    assert "has no cuts of" in capsys.readouterr().err


@pytest.mark.req("REQ-QRY-02")
def test_it_reads_the_library_and_changes_nothing_in_it(
    finder: ModuleType, recording: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Run from a newer branch than Dean's checkout, it upgraded Dean's library, and the
    mph tools there could read it no more (2027-01-02)."""
    library = config.load().data_dir / db.FILENAME
    assert finder.main(["ab12cd"]) == 1
    assert "no catalogue yet" in capsys.readouterr().err and not library.exists()
    with closing(db.connect(library)) as conn, conn:
        where = str(recording.parent)
        conn.execute("INSERT INTO source VALUES ('dj', 'local', ?, 'pack', NULL)", (where,))
        conn.execute("INSERT INTO asset (hash, bytes, origin) VALUES ('ab12cd34', 1, 'source')")
        conn.execute(
            "INSERT INTO source_file VALUES ('dj', ?, 1, 1, ?, 1)", ("break.wav", "ab12cd34")
        )
        conn.execute("INSERT INTO tag VALUES ('ab12cd34', 'bpm', '170', 'filename', 0.9)")
    assert finder.main(["ab12cd"]) == 0
    assert "32 strokes, 170 BPM" in capsys.readouterr().out
    with closing(db.connect(library)) as conn:
        conn.execute("PRAGMA user_version = 10")
    before = library.read_bytes()
    assert finder.main(["ab12cd"]) == 1
    assert "from an older mph" in capsys.readouterr().err
    assert library.read_bytes() == before
