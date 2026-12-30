"""`mph assemble` and `mph brief log` (spec/components/briefs.md: REQ-ASM-01,
REQ-ASM-03, REQ-ASM-04, REQ-ASM-07, REQ-ASM-16, REQ-BRF-04, REQ-BRF-05)."""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from mph import cli, config
from mph.bench import projects
from mph.brief import commands, runs
from mph.catalogue import db
from mph.components import Context
from mph.parts import registry
from mph.platform_info import Host
from tests.fakes import FakeRunner
from tests.parts.samples import PARTS, write_parts

BRIEF = 'level = 1\nstyles = { detroit-techno = 1 }\ncode = "DEMOG"\n'
TRACK, BLOCK = "BM-DEMOG-05", "BM-DEMOG-01"
SC_ON_PATH = {"sclang": "/usr/bin/sclang", "scsynth": "/usr/bin/scsynth"}
REPO_PARTS = registry.ROOT


@pytest.fixture
def mine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project folder of the user's own, with one brief and the sample parts."""
    monkeypatch.setattr(registry, "ROOT", write_parts(tmp_path / "parts"))
    folder = tmp_path / "mine" / "night-drive"
    folder.mkdir(parents=True)
    (folder / projects.PROJECT_FILE).write_text('name = "night-drive"\n')
    (folder / projects.BRIEF_FILE).write_text(BRIEF)
    return folder


def run(tmp_path: Path, *argv: str, examples: bool = False) -> int:
    raw = {
        "paths": {"data_dir": str(tmp_path / "data")},
        "projects": {"examples": examples, "folders": [str(tmp_path / "mine")]},
    }
    cfg = config.parse(config.deep_merge(config.defaults(), raw))
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    ctx = Context(FakeRunner(on_path=dict(SC_ON_PATH)), Host("Linux", "x86_64", home, ()))
    return commands.dispatch(parsed(*argv), cfg, ctx)


def parsed(*argv: str) -> argparse.Namespace:
    return cli.build_parser().parse_args(list(argv))


def files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


# --- mph assemble ------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-01")
def test_assemble_writes_the_project_and_says_what_to_do_next(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "assemble", "night-drive") == 0
    out = capsys.readouterr().out
    assert f"night-drive: level 1, seed 1: {TRACK}, 12 bars" in out
    assert f"its first block is {BLOCK}, bars 5 to 12" in out
    assert f"mph bench render {BLOCK} --variant supercollider" in out
    assert set(files(mine)) == {
        projects.BRIEF_FILE,
        projects.PROJECT_FILE,
        projects.ASSEMBLED_FILE,
        f"{TRACK}.toml",
        f"{BLOCK}.toml",
    }
    assert (mine / projects.BRIEF_FILE).read_text() == BRIEF  # the brief is the user's
    before = files(mine)
    assert run(tmp_path, "assemble") == 0  # every brief there is
    assert files(mine) == before


@pytest.mark.req("REQ-ASM-01")
def test_an_example_is_assembled_only_when_it_is_named(
    tmp_path: Path, mine: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    example = projects.EXAMPLES / "acid-clave"
    before = files(example)
    assert run(tmp_path, "assemble", examples=True) == 0  # from these parts it would differ
    out = capsys.readouterr().out
    assert "night-drive: level 1" in out and example.name not in out
    (mine / projects.BRIEF_FILE).unlink()
    assert run(tmp_path, "assemble", examples=True) == 0
    assert "no project of yours has a brief" in capsys.readouterr().out
    monkeypatch.setattr(registry, "ROOT", REPO_PARTS)  # it pins parts of the repo's
    assert run(tmp_path, "assemble", example.name, "--explain", examples=True) == 0
    assert f"{example.name}: level 1" in capsys.readouterr().out
    assert files(example) == before


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.req("REQ-CLI-03")
def test_a_brief_that_cant_be_assembled_writes_nothing_and_exits_1(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (mine / projects.BRIEF_FILE).write_text(BRIEF + '[parts]\nkick = "pattern/kick/none"\n')
    before = files(mine)
    assert run(tmp_path, "assemble", "night-drive") == 1
    assert "✗ the part pinned for kick, pattern/kick/none, doesn't exist" in capsys.readouterr().out
    assert run(tmp_path, "assemble", "nowhere") == 2
    (mine / projects.BRIEF_FILE).write_text("level = 1\n")
    assert run(tmp_path, "assemble", "night-drive") == 2
    assert "needs styles or a source" in capsys.readouterr().err
    (mine / projects.BRIEF_FILE).write_text(before[projects.BRIEF_FILE].decode())
    assert files(mine) == before and not runs.path_of(tmp_path / "data").exists()


@pytest.mark.req("REQ-ASM-13")
@pytest.mark.parametrize("action", [("assemble",), ("brief", "check")])
def test_a_knob_that_cant_be_read_stops_a_check_as_it_stops_an_assembly(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str], action: tuple[str, ...]
) -> None:
    (mine / projects.BRIEF_FILE).write_text(f"{BRIEF}[knobs.bass]\ncutoff = [0, 900]\n")
    before = files(mine)
    assert run(tmp_path, *action, "night-drive") == 2
    said = capsys.readouterr().err
    assert "[knobs.bass] cutoff needs a frequency from 10 to 30000 Hz, not 0" in said
    assert files(mine) == before


@pytest.mark.req("REQ-ASM-04")
def test_explain_writes_nothing_and_logs_nothing(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = files(mine)
    assert run(tmp_path, "assemble", "night-drive", "--explain") == 0
    out = capsys.readouterr().out
    assert "pattern  pattern/kick/four-floor  (1.00, 5 stars, BM-GRV-00 supercollider)" in out
    assert "nothing written" in out
    assert files(mine) == before and not (tmp_path / "data").exists()


@pytest.mark.req("REQ-ASM-07")
def test_a_changed_file_is_kept_and_the_command_says_how_to_keep_the_change(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(tmp_path, "assemble", "night-drive")
    track = mine / f"{TRACK}.toml"
    track.write_text(track.read_text("utf-8") + "# mine\n", "utf-8")
    capsys.readouterr()
    assert run(tmp_path, "assemble", "night-drive") == 0
    out = capsys.readouterr().out
    assert f"! {TRACK}.toml was changed since it was assembled, so it is kept" in out
    assert "[parts], [tags] or [knobs]" in out and "--force" in out
    assert track.read_text("utf-8").endswith("# mine\n")
    assert run(tmp_path, "assemble", "night-drive", "--force") == 0
    assert not track.read_text("utf-8").endswith("# mine\n")


@pytest.mark.req("REQ-ASM-16")
def test_a_track_keeps_its_parts_until_it_is_asked_for_fresh_ones(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(tmp_path, "assemble", "night-drive")
    first = (mine / f"{TRACK}.toml").read_bytes()
    worn = {i: text.replace("stars = 5", "stars = 1") for i, text in PARTS.items()}
    better = PARTS["pattern/kick/four-floor"].replace("X . . . X . . .", "X . . . X . x .")
    write_parts(registry.ROOT, {**worn, "pattern/kick/newer": better})
    capsys.readouterr()
    run(tmp_path, "assemble", "night-drive")
    said = capsys.readouterr().out
    assert "since the last time: pattern/kick/four-floor went from 5 to 1 stars" in said
    assert (
        "1 part is kept from the last time, where its seed would draw another now: "
        "`mph assemble night-drive --fresh` draws them all again" in said
    )
    assert b"X . . . X . . . X" in (mine / f"{TRACK}.toml").read_bytes()
    before = files(mine)
    for more, mark in (([], "(0.20, kept, 1 stars"), (["--fresh"], "pattern/kick/newer  (1.00, ")):
        assert run(tmp_path, "assemble", "night-drive", "--explain", *more) == 0
        assert mark in capsys.readouterr().out and files(mine) == before
    run(tmp_path, "assemble", "night-drive", "--fresh")
    assert "kept from the last time" not in capsys.readouterr().out
    assert (mine / f"{TRACK}.toml").read_bytes() not in (first, before[f"{TRACK}.toml"])
    kept = files(mine)
    run(tmp_path, "assemble", "night-drive")  # and what it drew then is what it has now
    assert files(mine) == kept


# --- the catalogue's stars (REQ-ASM-03) --------------------------------------------------


@pytest.mark.req("REQ-ASM-03")
def test_a_parts_stars_are_the_catalogues_where_it_has_any(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    conn = db.connect(data / db.FILENAME)
    conn.execute(
        "INSERT INTO rating (benchmark, score_hash, scope, stars, status, notes, created_at, "
        "take, via) VALUES ('BM-GRV-00', '0123456789abcdef', 'take', 3, NULL, '', "
        "'2026-12-21T00:00:00Z', 'supercollider', 'page')"
    )
    conn.commit()
    conn.close()
    assert run(tmp_path, "assemble", "night-drive", "--explain") == 0
    out = capsys.readouterr().out
    assert "pattern  pattern/kick/four-floor  (0.60, 3 stars, " in out  # it recorded five
    assert "sound    sound/kick/909  (0.60, unrated, written by hand for the tests)" in out


# --- level 1 calls nothing (REQ-BRF-04) --------------------------------------------------


@pytest.mark.req("REQ-BRF-04")
@pytest.mark.req("REQ-ASM-01")
def test_a_level_1_run_makes_no_network_request_and_starts_no_process(
    tmp_path: Path, mine: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*_: object, **__: object) -> None:
        raise AssertionError("a level-1 run reached outside mph")

    monkeypatch.setattr(socket, "socket", refused)
    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(subprocess, "Popen", refused)
    assert run(tmp_path, "assemble", "night-drive") == 0


@pytest.mark.req("REQ-BRF-04")
def test_the_assembler_imports_no_http_client() -> None:
    """Nothing it is made of could call a model, whatever the brief's level."""
    code = (
        "import sys; import mph.brief.assemble, mph.brief.project, mph.brief.explain, "
        "mph.brief.runs, mph.brief.check; "
        "print(sorted({'http.client', 'urllib.request', 'httpx', 'requests', 'aiohttp', "
        "'openai', 'anthropic', 'mph.net'} & set(sys.modules)))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[]"


# --- the log (REQ-BRF-05) ----------------------------------------------------------------


@pytest.mark.req("REQ-BRF-05")
def test_each_assembly_is_logged_with_its_parts_and_gaps(
    tmp_path: Path, mine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "brief", "log") == 0
    assert "no runs yet" in capsys.readouterr().out
    run(tmp_path, "assemble", "night-drive")
    (mine / projects.BRIEF_FILE).write_text(BRIEF + "seed = 4\n[tags]\nkick = ['odd']\n")
    run(tmp_path, "assemble", "night-drive")
    first, second = (
        json.loads(line) for line in runs.path_of(tmp_path / "data").read_text().splitlines()
    )
    assert (first["project"], first["level"], first["seed"]) == ("night-drive", 1, 1)
    assert first["by"] == "mph assemble" and first["benchmarks"] == [TRACK, BLOCK]
    assert first["time"].endswith("+00:00")
    parts = registry.discover().parts
    assert {p["id"]: p["hash"] for p in first["parts"]} == {i: p.digest for i, p in parts.items()}
    assert (first["gaps"], second["seed"]) == ([], 4)
    assert second["gaps"] == ["no kick part carries the tag odd"]
    capsys.readouterr()
    assert run(tmp_path, "brief", "log", "night-drive") == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2 and lines[1].endswith(
        "night-drive: mph assemble, level 1, seed 4, 6 parts, 1 gap"
    )
    assert run(tmp_path, "brief", "log", "nowhere") == 2
