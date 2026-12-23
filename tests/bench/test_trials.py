"""Trials: a take's master, rendered alone to listen to, and a take in full
with its stems and every check (spec/components/benchmarks.md, REQ-BEN-26)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from mph import config
from mph.bench import audio, bundle, commands, render, rerender
from mph.renoise import bridge
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.test_mastering import CLUB_FIRST, mastered
from tests.bench.test_render import cfg_for, renoise_ready, run_cli, runner
from tests.bench.test_rerender import rated
from tests.fakes import FakeRunner


def keeping_work(tmp_path: Path) -> config.Config:
    cfg = cfg_for(tmp_path)
    return replace(cfg, retention=replace(cfg.retention, keep_work=True))


def passes(fake: FakeRunner) -> int:
    """How many files scsynth rendered."""
    return sum("-N" in argv for argv, _ in fake.calls)


def master_of(outcome: render.Outcome) -> np.ndarray:
    return audio.read(outcome.folder / "master.wav")[0]


@pytest.mark.req("REQ-BEN-26")
@pytest.mark.parametrize("benchmark_id", ["BM-DRUM-02", "BM-SC-01", "BM-MIX"])
def test_a_supercollider_trial_renders_the_master_alone_and_the_same(
    benchmark_id: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A kit, a sidechain with no mix, and a mastered mix."""
    if benchmark_id == "BM-MIX":
        monkeypatch.setattr(render, "load", lambda _: mastered(CLUB_FIRST))
    cfg = keeping_work(tmp_path)
    fake = runner()
    trial = render.run(benchmark_id, cfg, fake, None, engine="supercollider", stems=False)
    assert passes(fake) == 2  # each sound once, for its level (REQ-BEN-09), and the master
    tried: Any = trial.report
    assert tried["trial"] is True and tried["passed"] is True
    assert not tried["files"]["stems"] and not (trial.folder / "stems").exists()
    assert (trial.folder / "sounds").is_dir()  # each sound alone, as its level was measured
    assert (trial.folder / tried["files"]["delivery"]).is_file()
    # What makes it is there to open, as for any take (REQ-BEN-23).
    assert (trial.folder / tried["files"]["supercollider"]).is_file()
    # Only what a master can answer is checked: no hit, note or dip.
    names = [m["name"] for m in tried["measurements"]]
    assert "lead-in before the first sound (ms)" in names
    assert not [n for n in names if n.startswith(("timing", "levels", "sidechain", "null test"))]
    heard = master_of(trial)
    fake = runner()
    full = render.run(benchmark_id, cfg, fake, None, engine="supercollider")
    assert passes(fake) > 3
    assert "trial" not in full.report and full.folder == trial.folder
    assert (full.folder / "stems").is_dir()
    assert np.allclose(master_of(full), heard, atol=2e-6)
    assert tried["levels"] == full.report["levels"]
    # A forced trial in its place takes the stems of the other render away.
    render.run(benchmark_id, cfg, runner(), None, engine="supercollider", stems=False)
    assert not (trial.folder / "stems").exists()


@pytest.mark.lua
@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-BEN-10")
def test_a_renoise_trial_renders_one_file(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    trial = render.run(
        "BM-DRUM-02", cfg, runner(), None, home=home, clock=fake.clock(), stems=False
    )
    tried: Any = trial.report
    assert tried["trial"] is True and tried["engine"] == "renoise"
    assert not tried["files"]["stems"] and not (trial.folder / "stems").exists()
    assert (trial.folder / tried["files"]["project"]).is_file()  # the song opens in Renoise
    (song,) = fake.performed[0]["songs"]  # no second song for the voices' templates
    assert [r["file"].rsplit("/", 1)[1] for r in song["renders"]] == ["warm-up.wav", "render.wav"]
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    full = render.run("BM-DRUM-02", cfg, runner(), None, home=home, clock=fake.clock())
    assert full.folder == trial.folder and full.report["levels"] == tried["levels"]


@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-BEN-14")
def test_a_trial_renders_again_only_when_its_stems_are_asked_for() -> None:
    now = "abc"
    trial, full = {"inputs": now, "trial": True}, {"inputs": now}
    for rating in (None, rated(4)):  # the sound is the same, so its rating doesn't hold it
        decision = rerender.decide(trial, rating, now, stems=True)
        assert (decision.render, decision.why) == (True, "never rendered with its stems")
        assert not rerender.decide(trial, rating, now).render
        assert not rerender.decide(full, rating, now).render  # a trial would say nothing new
        assert not rerender.decide(full, rating, now, stems=True).render


@pytest.mark.req("REQ-BEN-26")
def test_the_command_makes_trials_unless_it_is_asked_for_stems(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(tmp_path, "render", "BM-DRUM-02", "--variant", "supercollider") == 0
    assert "[supercollider]: pass, a trial: the master alone   score" in capsys.readouterr().out
    assert run_cli(tmp_path, "render", "BM-DRUM-02", "--variant", "supercollider") == 0
    assert "skipped" in capsys.readouterr().out
    assert run_cli(tmp_path, "render", "BM-DRUM-02", "--variant", "supercollider", "--stems") == 0
    said = capsys.readouterr().out
    assert "rendering, never rendered with its stems" in said
    assert "[supercollider]: pass   score" in said and "✓ timing" in said


@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-RET-06")
def test_the_pages_render_button_makes_a_trial(tmp_path: Path) -> None:
    commands.render_on_demand(cfg_for(tmp_path), runner(), tmp_path)("BM-DRUM-02", "supercollider")
    (path,) = (tmp_path / "data" / "renders" / "BM-DRUM-02").glob("*/report.json")
    assert json.loads(path.read_text("utf-8"))["trial"] is True


@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-FBK-09")
def test_a_saved_trial_says_it_is_one(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    trial = render.run("BM-DRUM-02", cfg, runner(), None, engine="supercollider", stems=False)
    made = bundle.make(
        trial.report, trial.folder, runner=FakeRunner(), conn=None, data_dir=cfg.data_dir
    )
    readme = made.entries[0].data.decode()
    assert "a trial, its master alone" in readme and "| `stems/`" not in readme
    assert "--stems" in readme  # how to have the rest
