"""A take's bundle (spec/components/feedback.md, REQ-FBK-09)."""

from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from mph import checkout
from mph.bench import bundle, contents, projects, render
from mph.catalogue import provenance
from mph.proc import Result
from tests.bench.test_render import add_sample, cfg_for, conn, runner
from tests.fakes import FakeRunner

__all__ = ["conn"]  # the catalogue fixture, from the render tests

DRUMS = checkout.ROOT / "examples" / "projects" / "drum-patterns"


def names(made: bundle.Bundle) -> list[str]:
    return [e.name for e in made.entries]


@pytest.mark.req("REQ-FBK-09")
@pytest.mark.req("REQ-BEN-23")
def test_a_supercollider_takes_bundle_holds_its_code_sounds_and_project(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cfg = cfg_for(tmp_path)
    add_sample(conn, tmp_path / "lib", "Loud Hat.wav", [("role", "hat")])
    outcome = render.run("BM-DRUM-01", cfg, runner(), conn, home=tmp_path)
    (outcome.folder / "work").mkdir(exist_ok=True)
    (outcome.folder / "work" / "left.osc").write_bytes(b"a work file")
    made = bundle.make(
        outcome.report, outcome.folder, runner=FakeRunner(), conn=conn, data_dir=cfg.data_dir
    )
    assert made.name == "BM-DRUM-01 Detroit four-to-the-floor (in SuperCollider)"
    listed = names(made)
    assert listed[0] == "README.md"
    assert len(listed) == len(set(listed))
    assert not any(n.startswith("work/") for n in listed)
    hat = "samples/chh/Loud Hat.wav"
    assert {"report.json", "master.wav", "BM-DRUM-01.aiff", "stems/chh.wav", hat} <= set(listed)
    code = {
        "supercollider/BM-DRUM-01.scd",
        "supercollider/score.scd",
        "supercollider/synthdefs.scd",
    }
    assert code <= set(listed)
    kit = {k["voice"]: k for k in outcome.report["kit"]}  # type: ignore[attr-defined]
    assert kit["chh"]["file"] == hat and "file" not in kit["kick"]  # a synth plays no file
    score_text = (outcome.folder / "supercollider" / "score.scd").read_text()
    assert f'"{hat}"' in score_text  # the code finds the sound where the bundle keeps it
    entry = next(e for e in made.entries if e.name == hat)
    assert entry.path == tmp_path / "lib" / "Loud Hat.wav"  # read from the source, in place
    # No commit in the report (this checkout's state isn't known): the project as it is now.
    assert "as it is now: the take's report doesn't name a commit" in made.entries[0].data.decode()
    project = {n for n in listed if n.startswith("project/")}
    assert project == {f"project/{p.name}" for p in DRUMS.iterdir() if p.is_file()}
    readme = made.entries[0].data.decode()
    assert "## Run it in SuperCollider" in readme and "sclang BM-DRUM-01.scd" in readme
    assert "the take's `master.wav`, sample for sample" in readme
    assert "`FAILURE IN SERVER /n_set Node … not found`" in readme  # harmless, and said so
    assert f"`{hat}`: chh, Loud Hat.wav" in readme
    assert "This copy is yours alone: these recordings aren't to be passed on" in readme
    assert "uv run mph bench render BM-DRUM-01 --variant supercollider" in readme
    assert "## Open it in Renoise" not in readme


def git_at(commit: str, files: dict[str, bytes]) -> FakeRunner:
    def git(argv: Sequence[str]) -> Result:
        if "ls-tree" in argv:
            assert commit in argv
            return Result(0, "\0".join(files) + "\0")
        if "show" in argv:
            return Result(0, data=files[argv[-1].removeprefix(f"{commit}:")])
        return Result(1)

    return FakeRunner(responses={"git": git})


@pytest.mark.req("REQ-FBK-09")
def test_the_project_is_as_it_was_at_the_commit_the_take_was_rendered_from(
    tmp_path: Path,
) -> None:
    folder = take_folder(tmp_path, {"checkout": {"commit": "29fcb13abc", "uncommitted": True}})
    inside = "examples/projects/drum-patterns"
    then = {f"{inside}/BM-DRUM-02.toml": b'title = "then"\n', f"{inside}/README.md": b"# old\n"}
    made = bundle.make(
        report_in(folder), folder, runner=git_at("29fcb13abc", then), conn=None, data_dir=tmp_path
    )
    project = {e.name: e.data for e in made.entries if e.name.startswith("project/")}
    assert project == {
        "project/BM-DRUM-02.toml": b'title = "then"\n',
        "project/README.md": b"# old\n",
    }
    readme = made.entries[0].data.decode()
    assert (
        "as it was at commit 29fcb13 (with changes not committed then), which the take was"
        " rendered from" in readme
    )
    gone = bundle.make(
        report_in(folder), folder, runner=FakeRunner(responses={"git": Result(128)}), conn=None,
        data_dir=tmp_path,
    )  # fmt: skip
    assert "project/BM-DRUM-02.toml" in names(gone)  # the commit isn't here: as it is now
    assert (
        "as it is now: this checkout doesn't have commit 29fcb13, which the take was rendered"
        " from" in gone.entries[0].data.decode()
    )
    # The commit is here, but the project wasn't committed yet: as it is now, saying so.
    new = bundle.make(
        report_in(folder), folder, runner=git_at("29fcb13abc", {}), conn=None, data_dir=tmp_path
    )
    assert "project/BM-DRUM-02.toml" in names(new)
    assert (
        "as it is now: it wasn't committed yet at commit 29fcb13, which the take was rendered"
        " from" in new.entries[0].data.decode()
    )


@pytest.mark.req("REQ-FBK-09")
def test_a_take_whose_project_is_off_is_bundled_without_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(projects, "current", lambda: projects.discover(projects.Settings(False)))
    folder = take_folder(tmp_path)
    made = bundle.make(report_in(folder), folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
    assert not any(n.startswith("project/") for n in names(made))
    assert "turned off" in made.entries[0].data.decode()


def take_folder(tmp_path: Path, extra: dict[str, Any] | None = None) -> Path:
    folder = tmp_path / "renders" / "BM-DRUM-02" / "0123456789abcdef"
    (folder / "stems").mkdir(parents=True)
    (folder / "stems" / "kick.wav").write_bytes(b"RIFF....stem")
    (folder / "BM-DRUM-02.aiff").write_bytes(b"FORM....aiff")
    report = {
        "id": "BM-DRUM-02",
        "title": "Jersey garage shuffle",
        "variant": "renoise",
        "variant_title": "in Renoise",
        "score_hash": folder.name,
        "rendered_at": "2026-12-12T21:03:07Z",
        "production_rate": 96000,
        "measurements": [{"name": "timing", "value": 0.1, "passed": True, "note": ""}],
        "levels": {"integrated_lufs": -14.2, "true_peak_dbtp": -1.0},
        "licence_marker": "licence:clear",
        "kit": [],
        "files": {"delivery": "BM-DRUM-02.aiff", "stems": ["stems/kick.wav"]},
        **(extra or {}),
    }
    (folder / "report.json").write_text(json.dumps(report))
    return folder


def report_in(folder: Path) -> dict[str, Any]:
    found: dict[str, Any] = json.loads((folder / "report.json").read_text())
    return found


@pytest.mark.req("REQ-FBK-09")
@pytest.mark.req("REQ-MST-01")
def test_a_renoise_takes_readme_says_what_to_install_and_what_plays_by_chance(
    tmp_path: Path,
) -> None:
    kit = [
        {"voice": "lead", "sound": "Surge XT: Leads/Bright.fxp", "hash": "ab" * 8, "turned": {}},
        {"voice": "hat", "sound": "mph_hat", "hash": "", "chance": {"drop": 0.1}},
    ]
    files = {"delivery": "BM-DRUM-02.aiff", "project": "BM-DRUM-02.xrns", "stems": []}
    folder = take_folder(tmp_path, {"kit": kit, "files": files, "delivery_gain_db": -0.4})
    (folder / "BM-DRUM-02.xrns").write_bytes(b"PK song")
    made = bundle.make(report_in(folder), folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
    readme = made.entries[0].data.decode()
    assert "Open `BM-DRUM-02.xrns` in Renoise 3.5 or later" in readme
    assert "It also says which folders on your computer they came from" in readme  # REQ-REL-11
    assert "need it installed: Surge XT (free: https://surge-synthesizer.github.io)" in readme
    assert "hat play by chance" in readme
    assert "| `BM-DRUM-02.xrns` | the Renoise song (below) |" in readme
    assert "then -0.4 dB on the way out" in readme
    assert not any(n.startswith("samples/") for n in names(made))  # a plug-in's patch isn't a file
    # mph finishes a master that Renoise made, which the song itself plays without.
    assert "It renders the master" not in readme  # and this one has none
    for low, first in (
        ({}, ""),
        ({"mono_below_hz": 120.0}, "summed what is under 120 Hz to mono and "),
    ):
        report = report_in(folder) | {"mastering": {**low, "maximizer_db": 12.0}}
        made = bundle.make(report, folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
        said = f"as it was before mph {first}put the middle of its wave on zero."
        assert f"It renders the master {said}" in made.entries[0].data.decode()


@pytest.mark.req("REQ-FBK-09")
@pytest.mark.req("REQ-BEN-23")
def test_a_mastered_supercollider_takes_code_renders_the_master_before_the_limiter(
    tmp_path: Path,
) -> None:
    note = "mastered by mph's limiter, 9.13 dB of boost (REQ-MST-08)"
    loudness = "integrated loudness as delivered (LUFS)"
    checks = [{"name": loudness, "value": -10.95, "passed": True, "note": note}]
    files = {"delivery": "BM-DRUM-02.aiff", "supercollider": "supercollider/BM-DRUM-02.scd"}
    folder = take_folder(tmp_path, {"measurements": checks, "files": files})
    (folder / "supercollider").mkdir()
    (folder / files["supercollider"]).write_text("// the take as code")
    made = bundle.make(report_in(folder), folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
    readme = made.entries[0].data.decode()
    assert "the master as it was before mph's limiter" in readme
    assert (
        "mph's own limiter then mastered it into `master.wav` with 9.13 dB of boost to -10.95"
        " LUFS as delivered, a 48 kHz / 24-bit AIFF." in readme
    )
    # A master already louder than asked was turned down: the README keeps the sign.
    cut = [{**checks[0], "note": note.replace("9.13", "-4.20")}]
    report = report_in(folder) | {"measurements": cut}
    assert "with -4.20 dB of boost" in bundle.limited(report)
    # The stages before the limiter are named, in their order (REQ-MST-10).
    worked = {"mono_below_hz": 120.0, "warmth_db": 1.5, "glue_db": 2.02, "boost_db": 9.13}
    staged = report_in(folder) | {"mastering": worked}
    assert bundle.limited(staged).startswith(
        "mph summed what is under 120 Hz to mono, bent its highest peaks 1.5 dB down over a"
        " soft curve, and turned its loudest three seconds down 2.02 dB with a slow compressor."
        " mph's own limiter then mastered it"
    )
    made = bundle.make(staged, folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
    assert (
        "the master as it was before mph's mastering. mph summed" in made.entries[0].data.decode()
    )
    # With no loudness to reach, its low end alone was summed (REQ-MST-09).
    low = report_in(folder) | {"mastering": {"mono_below_hz": 90.0}, "measurements": []}
    made = bundle.make(low, folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
    readme = made.entries[0].data.decode()
    assert "the master as it was before mph summed what is under 90 Hz to mono." in readme


@pytest.mark.req("REQ-FBK-09")
def test_a_sound_mph_made_comes_with_what_it_was_made_from(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    source = add_sample(conn, tmp_path / "lib", "Horn Stem.wav", [("role", "horn")])
    middle, made_hash = "1" * 64, "2" * 64
    with conn:
        conn.execute("INSERT INTO recipe VALUES ('r1', 'trim', 1, '{\"start\": 0.5}')")
        conn.execute("INSERT INTO recipe VALUES ('r2', 'gain', 1, '{\"db\": -3}')")
        for digest, recipe, inputs in ((middle, "r1", [source]), (made_hash, "r2", [middle])):
            conn.execute(
                "INSERT INTO asset (hash, bytes, origin) VALUES (?, 1, 'derivative')", (digest,)
            )
            conn.execute(
                "INSERT INTO derivation VALUES (?, ?, ?, 't')", (digest, recipe, json.dumps(inputs))
            )
    for digest in (middle, made_hash):
        cached = provenance.cache_path(data, digest)
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(b"RIFF" + digest.encode())
    kit = [
        {"voice": "horn", "sound": "gain(db=-3)", "hash": made_hash, "licence": "own"},
        {"voice": "vox", "sound": "Gone.wav", "hash": "3" * 64},
    ]
    folder = take_folder(tmp_path, {"kit": kit})
    made = bundle.make(report_in(folder), folder, runner=FakeRunner(), conn=conn, data_dir=data)
    samples = {e.name: e.path for e in made.entries if e.name.startswith("samples/")}
    assert samples == {
        f"samples/horn/{made_hash}.wav": provenance.cache_path(data, made_hash),
        f"samples/horn/from/{middle}.wav": provenance.cache_path(data, middle),
        "samples/horn/from/Horn Stem.wav": tmp_path / "lib" / "Horn Stem.wav",
    }
    readme = made.entries[0].data.decode()
    assert "made from `samples/horn/from/Horn Stem.wav`: lib:Horn Stem.wav" in readme
    assert "made from `samples/horn/from/" + middle + ".wav`: trim(start=0.5)" in readme
    assert "vox: Gone.wav (333333333333) isn't on this computer" in readme


@pytest.mark.req("REQ-FBK-09")
def test_a_bundle_is_written_whole_or_not_at_all(tmp_path: Path) -> None:
    folder = take_folder(tmp_path)
    made = bundle.make(report_in(folder), folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
    target = tmp_path / "out" / made.name
    stopped = target.with_name(target.name + bundle.PARTIAL)
    stopped.mkdir(parents=True)
    (stopped / "half.wav").write_bytes(b"from an export that stopped")
    assert bundle.write_folder(made, target) == target
    assert not stopped.exists()
    written = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    assert written == sorted(names(made))
    assert (target / "stems" / "kick.wav").read_bytes() == b"RIFF....stem"
    out = io.BytesIO()
    assert bundle.write_zip(made, out) == bundle.zip_length(made) == len(out.getvalue())
    with zipfile.ZipFile(out) as zipped:
        assert zipped.namelist() == [f"{made.name}/{n}" for n in names(made)]
        assert zipped.infolist()[0].date_time == (2026, 12, 12, 21, 3, 6)  # when it was made


@pytest.mark.req("REQ-FBK-09")
def test_a_project_of_the_users_own_goes_as_it_is_now(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mine = tmp_path / "mph-projects" / "forest"
    mine.mkdir(parents=True)
    (mine / "project.toml").write_text('name = "Forest"\n')
    (mine / "BM-DRUM-02.toml").write_text('id = "BM-DRUM-02"\n')
    settings = projects.Settings(False, (tmp_path / "mph-projects",))
    monkeypatch.setattr(projects, "current", lambda: projects.discover(settings))
    folder = take_folder(tmp_path, {"checkout": {"commit": "29fcb13abc"}})
    made = bundle.make(report_in(folder), folder, runner=FakeRunner(), conn=None, data_dir=tmp_path)
    assert {n for n in names(made) if n.startswith("project/")} == {
        "project/project.toml",
        "project/BM-DRUM-02.toml",
    }
    assert "a project of your own, as it is now" in made.entries[0].data.decode()


@pytest.mark.req("REQ-FBK-09")
def test_what_a_program_left_for_itself_stays_out_of_a_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mine = tmp_path / "mph-projects" / "forest"
    (mine / ".git" / "logs").mkdir(parents=True)  # a repository of its own, with its history
    (mine / ".git" / "logs" / "made.txt").write_text("whoever made it")
    (mine / "project.toml").write_text('name = "Forest"\n')
    (mine / "BM-DRUM-02.toml").write_text('id = "BM-DRUM-02"\n')
    settings = projects.Settings(False, (tmp_path / "mph-projects",))
    monkeypatch.setattr(projects, "current", lambda: projects.discover(settings))
    folder = take_folder(tmp_path, {})
    for left in (mine / ".DS_Store", folder / ".DS_Store", folder / "stems" / "kick.wav.asd"):
        left.write_bytes(b"what Finder and Ableton Live leave in a folder")
    report, git = report_in(folder), FakeRunner()
    whole = bundle.make(report, folder, runner=git, conn=None, data_dir=tmp_path)
    own = {"report.json", "stems/kick.wav", "project/project.toml", "project/BM-DRUM-02.toml"}
    assert set(names(whole)) == own | {"README.md", "BM-DRUM-02.aiff"}
    found = bundle.gathered(report, folder, runner=git, conn=None, data_dir=tmp_path)
    held = {name for row in contents.of_a_take(report, found) for name in row.files}
    assert held == own  # nor has a release's list a row for it
