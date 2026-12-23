"""scripts/renoise_master.py: what a Renoise take's master needs, found in one run
(spec/components/mastering.md: REQ-MST-01)."""

from __future__ import annotations

import importlib.util
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

from mph.bench import render, sc, score
from mph.renoise import bridge
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.test_render import cfg_for, renoise_ready, runner
from tests.renoise.test_mixer import ARRANGED

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "renoise_master.py"


@pytest.fixture(scope="module")
def desk() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("renoise_master", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["renoise_master"] = module  # its dataclasses look their module up
    spec.loader.exec_module(module)
    yield module
    del sys.modules["renoise_master"]


@pytest.mark.req("REQ-MST-01")
def test_a_threshold_is_read_between_the_ones_tried(desk: ModuleType) -> None:
    takes = {-40.0: 9.0, -30.0: 4.0, -20.0: 1.0, -10.0: 0.0}
    assert desk.threshold_for(takes, 2.0) == pytest.approx(-23.4)  # rounded down to a tenth
    with pytest.raises(desk.MasterError, match=r"12 dB off isn't between .* \(0\.0 and 9\.0 dB\)"):
        desk.threshold_for(takes, 12.0)


@pytest.mark.req("REQ-MST-01")
@pytest.mark.req("REQ-MST-06")
def test_a_boost_and_a_ceiling_are_read_off_the_curve(desk: ModuleType) -> None:
    def curve(peak: float) -> list[object]:
        lufs = {0.0: -20.0, 6.0: -14.2, 9.0: -11.6, 12.0: -9.9, 15.0: -9.1, 18.0: -8.8}
        return [desk.Heard(b, v, v + 2, 4.0, peak, 0.0) for b, v in lufs.items()]

    fits = desk.setting_for(curve(-0.3), -11.0, -1.5, -0.3)  # its peaks just reach the limit
    assert (fits.boost, fits.ceiling, fits.saturated) == (10.1, -1.5, False)
    # Peaks 0.5 dB over the limit: the ceiling comes down by it, and the boost makes it up.
    over = desk.setting_for(curve(0.2), -11.0, -1.5, -0.3)
    assert (over.ceiling, over.lufs) == (-2.0, pytest.approx(-11.0, abs=0.01))
    assert over.boost > fits.boost
    # And 0.5 dB under it: the ceiling, which turns the whole master down, comes up by
    # that, and saves the Maximizer as much of the work.
    under = desk.setting_for(curve(-0.8), -11.0, -1.5, -0.3)
    assert (under.ceiling, under.lufs) == (-1.0, pytest.approx(-11.0, abs=0.01))
    assert under.boost < fits.boost
    # It never goes over full scale, however far under the limit the peaks are.
    assert desk.setting_for(curve(-6.0), -11.0, -1.5, -0.3).ceiling == 0.0
    # From 12 dB on, a dB more adds a quarter of a LU: it stops there (REQ-MST-06).
    pressed = desk.setting_for(curve(-0.3), -8.0, -1.5, -0.3)
    assert (pressed.boost, pressed.saturated) == (12.0, True)
    assert pressed.lufs == pytest.approx(-9.9)


@pytest.mark.lua
@pytest.mark.req("REQ-MST-01")
def test_one_run_finds_the_threshold_and_the_boost(
    desk: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = ARRANGED.replace("[master]", "[master]\nloudness = -16", 1)
    loaded = score.load_text(text)
    assert loaded.mastering is not None and loaded.mastering.loudness == -16
    monkeypatch.setattr(render, "load", lambda _: loaded)
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg), masters=True)
    here = desk.Here(cfg, runner(), home, fake.clock())
    said = desk.search(desk.arguments(["BM-ARR", "--glue", "2", "--beside"]), here)

    first, second = (job["songs"][0] for job in fake.performed)
    assert [len(first["renders"]), len(second["renders"])] == [2 + 9, 1 + 2 * (1 + 7)]
    assert first["save"].endswith("/work/master.xrns")  # never over the take's own song
    threshold = float(re.search(r"compressor = \{ threshold = (-?[\d.]+) \}", said)[1])  # type: ignore[index]
    row = [d for d in second["mix"]["master"]["devices"] if d["name"] == "Bus Compressor"]
    assert [d["params"][0]["value"] for d in row] == [threshold]
    glued = re.findall(r"boost = ([\d.]+), ceiling = (-?[\d.]+)", said)
    assert len(glued) == 2  # after the compressor, and beside it without
    assert float(glued[0][0]) == pytest.approx(float(glued[1][0]) + 2.0, abs=0.3)
    assert "the Maximizer after a compressor at" in said and "the Maximizer alone" in said
    # With no boost there is nothing to hold: what the ceiling turns down doesn't count.
    held = [line.split()[-1] for line in said.splitlines() if re.match(r"\s+0  -\d", line)]
    assert held == ["0.00", "0.00"]
    assert not list((cfg.data_dir / "renders").rglob("work/*.wav"))
    assert not list((cfg.data_dir / "renders").rglob("*.xrns"))


@pytest.mark.req("REQ-MST-01")
def test_a_take_with_no_maximizer_is_refused(
    desk: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    here = desk.Here(cfg_for(tmp_path), runner(), tmp_path)
    with pytest.raises((desk.MasterError, sc.RenderError)):
        desk.search(desk.arguments(["BM-DRUM-02"]), here)
    assert desk.main(["BM-NOPE-00"]) == 2
    assert "BM-NOPE-00" in capsys.readouterr().err
