"""Why a take's stems have to be rendered, and what renders them
(spec/components/benchmarks.md: REQ-BEN-14, REQ-BEN-26)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from mph.bench import feedback, render, stems
from mph.bench.stems import Wanted
from mph.renoise import bridge
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.test_render import cfg_for, conn, renoise_ready, run_cli, runner

__all__ = ["conn"]  # the catalogue fixture, from the render tests

ID, TAKE = "BM-DRUM-02", "supercollider"
CHANGED = "its score, engine, audio settings or render code changed"


def why(tmp_path: Path, conn: sqlite3.Connection | None = None) -> Wanted | None:
    return stems.wanted(cfg_for(tmp_path), conn, ID, TAKE, tmp_path)


def rendered(tmp_path: Path, *words: str) -> Path:
    """The take's render folder, once the ``mph`` command with these words has run."""
    assert run_cli(tmp_path, *words[1:]) == 0
    (folder,) = (tmp_path / "data" / "renders" / ID).iterdir()
    return folder


def said(folder: Path, **more: Any) -> None:
    """Has the render's report say something else."""
    path = folder / "report.json"
    path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | more), "utf-8")


@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-BEN-14")
def test_a_trial_and_a_stem_that_is_gone_want_a_render_and_its_command_makes_them(
    tmp_path: Path,
) -> None:
    assert why(tmp_path) is None  # never rendered: nothing to say of its stems
    folder = rendered(tmp_path, "bench", "render", ID, f"--variant={TAKE}")
    trial = why(tmp_path)
    assert trial == Wanted(trial=True, gone=0, changed="", chance=(), forced=False, cannot="")
    rendered(tmp_path, *stems.words(ID, TAKE, trial))
    assert (folder / "stems" / "kick.wav").is_file() and why(tmp_path) is None
    (folder / "stems" / "kick.wav").unlink()
    gone = why(tmp_path)
    assert gone is not None and (gone.trial, gone.gone, gone.changed) == (False, 1, "")
    rendered(tmp_path, *stems.words(ID, TAKE, gone))  # a plain render would skip it
    assert (folder / "stems" / "kick.wav").is_file() and why(tmp_path) is None


@pytest.mark.req("REQ-BEN-14")
def test_stems_from_before_a_change_are_wanted_again_unless_the_take_is_a_pass(
    tmp_path: Path, conn: sqlite3.Connection
) -> None:
    folder = rendered(tmp_path, "bench", "render", ID, f"--variant={TAKE}", "--stems")
    said(folder, inputs="of an older score")
    found = why(tmp_path, conn)
    assert found is not None
    assert (found.trial, found.gone, found.changed, found.forced) == (False, 0, CHANGED, False)
    rating = {"id": ID, "scope": "take", "score_hash": folder.name, "stars": 4, "notes": ""}
    feedback.rate(conn, tmp_path / "data" / "renders", rating)
    assert why(tmp_path, conn) is None  # a pass is a pass, and its stems are its own
    (folder / "stems" / "kick.wav").unlink()
    found = why(tmp_path, conn)
    assert found is not None and (found.gone, found.changed, found.forced) == (1, CHANGED, True)
    said(
        folder,
        trial=True,
        files=json.loads((folder / "report.json").read_text())["files"] | {"stems": []},
    )
    found = why(tmp_path, conn)  # only its master was heard, and that is what comes out anew
    assert found is not None and (found.trial, found.changed, found.forced) == (
        True,
        CHANGED,
        False,
    )


@pytest.mark.req("REQ-BEN-26")
@pytest.mark.req("REQ-RET-08")
def test_the_voices_that_play_by_chance_are_named(tmp_path: Path) -> None:
    folder = rendered(tmp_path, "bench", "render", ID, f"--variant={TAKE}")
    kit = json.loads((folder / "report.json").read_text("utf-8"))["kit"]
    said(folder, kit=[kit[0] | {"chance": True}, *kit[1:]])
    found = why(tmp_path)
    assert found is not None and found.chance == (kit[0]["voice"],)


@pytest.mark.lua
@pytest.mark.req("REQ-BEN-26")
def test_a_take_that_cant_render_here_says_why(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    clock = FakeRenoise(bridge.jobs_dir(cfg)).clock()
    trial = render.run(ID, cfg, runner(), None, home=home, clock=clock, stems=False)
    ready = stems.wanted(cfg, None, ID, "renoise", home)
    assert ready is not None and ready.trial and not ready.cannot
    elsewhere = stems.wanted(cfg, None, ID, "renoise", tmp_path / "another")
    assert elsewhere is not None and elsewhere.trial and not elsewhere.changed
    assert elsewhere.cannot.startswith("Renoise can't render yet: run `mph renoise install`")
    trial.folder.parent.rename(trial.folder.parent.with_name("BM-GONE-00"))
    unknown = stems.wanted(cfg, None, "BM-GONE-00", "renoise", home)
    assert unknown is not None and unknown.cannot == "this checkout can't render it"
    said(tmp_path / "data" / "renders" / "BM-GONE-00" / trial.folder.name, trial=False)
    assert stems.wanted(cfg, None, "BM-GONE-00", "renoise", home) is None  # as good as it gets
