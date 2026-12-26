"""scripts/freesound_previews.py: a project's recordings where there are no keys."""

from __future__ import annotations

import importlib.util
import json
from contextlib import closing
from pathlib import Path
from types import ModuleType

import pytest

from mph.bench import kit, score
from mph.catalogue import db
from mph.proc import Result
from tests.fakes import FakeHttp, FakeRunner

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "freesound_previews.py"
PREVIEW = "https://cdn.freesound.org/previews/50/50722_179538-hq.ogg"
PROBE = {
    "streams": [{"codec_name": "vorbis", "sample_rate": "44100", "channels": 2}],
    "format": {"format_name": "ogg", "duration": "6.4"},
}
PINNED = f"""
id = "BM-PINNED"
title = "A recording by its original's hash"
bpm = 120
bars = 1
[voices.word]
grid = "x . . . x . . . x . . . x . . ."
sound = {{ role = "vocal", hash = "{"ab" * 32}", why = "it", from = "freesound 50722" }}
"""


@pytest.fixture(scope="module")
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("freesound_previews", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.req("REQ-PRJ-05")
@pytest.mark.req("REQ-BEN-16")
def test_a_preview_plays_where_a_score_pins_the_original(
    script: ModuleType, tmp_path: Path
) -> None:
    http = FakeHttp(files={PREVIEW: b"OggS a break"})
    runner = FakeRunner(responses={"ffprobe": Result(0, json.dumps(PROBE))})
    report = script.fetch(tmp_path / "data", ["50722_179538:cc-by"], http, runner)
    assert [line.split(" ", 1)[1] for line in report.fetched] == ["freesound 50722 (cc-by)"]
    assert http.downloads == [(PREVIEW, {})]  # no key went with it
    with closing(db.connect(tmp_path / "data" / db.FILENAME)) as conn:
        (choice,) = kit.choose(score.load_text(PINNED), conn, tmp_path / "data")
    assert choice.is_sample and choice.licence == "cc-by"
    assert choice.reason.endswith("so another file of freesound 50722 plays")
    again = script.fetch(tmp_path / "data", ["50722_179538"], http, runner)
    assert (again.fetched, again.already, len(http.downloads)) == ([], 1, 1)


@pytest.mark.req("REQ-CAT-07")
@pytest.mark.parametrize(
    ("named", "message"),
    [
        ("50722", "name a sound as SOUND_UPLOADER"),
        ("50722_179538:cc-by-nc", "cc-by-nc isn't one of cc-by, cc0, public-domain"),
    ],
)
def test_a_sound_it_cannot_take_is_refused(script: ModuleType, named: str, message: str) -> None:
    with pytest.raises(SystemExit, match=message):
        script.preview(named)
