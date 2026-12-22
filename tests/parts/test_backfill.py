"""A passed take becomes parts (spec/components/briefs.md: REQ-PRT-03)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest

from mph import cli, config, retention
from mph.bench import kit, projects, score
from mph.catalogue import db
from mph.parts import backfill, registry, scores, write
from mph.parts import commands as parts_commands
from tests.parts.samples import PARTS, write_parts

PINNED = "ab" * 32


def render(
    renders: Path, conn: sqlite3.Connection, benchmark: str, variant: str, stars: int
) -> str:
    """A report for one take, rated with ``stars``."""
    digest = hashlib.sha1(f"{benchmark} {variant}".encode()).hexdigest()[:16]  # noqa: S324
    folder = renders / benchmark / digest
    folder.mkdir(parents=True)
    kit = [{"voice": "chh", "sound": "a hat", "hash": PINNED, "why": "the hat Dean liked"}]
    report = {
        "id": benchmark,
        "variant": variant,
        "score_hash": digest,
        "rendered_at": "2026-12-01T00:00:00Z",
        "engine": "renoise" if variant == "renoise" else "supercollider",
        "kit": kit,
        "files": {"delivery": f"{benchmark}.aiff"},
    }
    (folder / "report.json").write_text(json.dumps(report))
    conn.execute(
        "INSERT INTO rating (benchmark, score_hash, scope, stars, status, notes, created_at, "
        "take, via) VALUES (?, ?, 'take', ?, NULL, '', '2026-12-02T00:00:00Z', ?, 'page')",
        (benchmark, digest, stars, variant),
    )
    return digest


@pytest.fixture
def rated(tmp_path: Path) -> Iterator[tuple[Path, sqlite3.Connection]]:
    conn = db.connect(tmp_path / "catalogue.sqlite")
    yield tmp_path / "renders", conn
    conn.close()


def ids(done: list[backfill.Done], action: str) -> list[str]:
    return [d.part for d in done if d.action == action]


@pytest.mark.req("REQ-PRT-03")
def test_a_passed_take_becomes_a_pattern_and_sound_per_voice(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    renders, conn = rated
    digest = render(renders, conn, "BM-DRUM-01", "supercollider", 4)
    render(renders, conn, "BM-DRUM-02", "supercollider", 2)  # a fail gives nothing
    takes = backfill.passed_takes(renders, conn, ["drum-patterns"])
    assert [(t.benchmark, t.variant) for t in takes] == [("BM-DRUM-01", "supercollider")]
    done = backfill.backfill(takes, tmp_path / "parts")
    assert sorted(ids(done, "wrote")) == [
        "pattern/chh/bm-drum-01",
        "pattern/clap/bm-drum-01",
        "pattern/kick/bm-drum-01",
        "sound/chh/bm-drum-01",
        "sound/clap/bm-drum-01",
        "sound/kick/bm-drum-01",
    ]
    found = registry.discover(root=tmp_path / "parts")
    assert found.problems == ()
    kick = found.parts["pattern/kick/bm-drum-01"]
    assert kick.body == {"grid": "X . . . X . . . X . . . X . . ."}
    assert kick.styles == {"detroit-techno": 1.0}  # from its score
    assert kick.sources == (registry.Source("BM-DRUM-01", "supercollider", digest, "kick", 4),)
    assert kick.bpm == 130
    hat = found.parts["sound/chh/bm-drum-01"]
    assert hat.body["sound"] == {"role": "hat", "hash": PINNED, "why": "the hat Dean liked"}
    assert hat.body["seconds"] == 0.25
    for part in found.parts.values():
        scores.score_of(part)


@pytest.mark.req("REQ-PRT-03")
def test_the_same_body_gains_the_take_instead_of_a_second_part(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    renders, conn = rated
    render(renders, conn, "BM-DRUM-01", "supercollider", 4)
    render(renders, conn, "BM-SC-01", "supercollider", 5)  # the same kick, clap and hats
    folder = tmp_path / "parts"
    done = backfill.backfill(backfill.passed_takes(renders, conn), folder)
    kick = registry.discover(root=folder).parts["pattern/kick/bm-drum-01"]
    assert [(s.benchmark, s.stars) for s in kick.sources] == [("BM-DRUM-01", 4), ("BM-SC-01", 5)]
    assert kick.stars == 5
    assert "pattern/kick/bm-drum-01" in ids(done, "added the take to")
    again = backfill.backfill(backfill.passed_takes(renders, conn), folder)
    assert Counter(d.action for d in again) == {"already had": len(again)}  # nothing twice


@pytest.mark.req("REQ-PRT-03")
def test_a_part_fits_what_every_take_that_played_it_fits(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    """A four to the floor that passed in a garage take and a techno one fits both."""
    renders, conn = rated
    for benchmark in ("BM-DRUM-02", "BM-DRUM-12", "BM-DRUM-01"):
        render(renders, conn, benchmark, "supercollider", 4)
    takes = backfill.passed_takes(renders, conn)
    folder = tmp_path / "parts"
    backfill.backfill(takes, folder)
    clap = registry.discover(root=folder).parts["pattern/clap/bm-drum-01"]
    of = {t.benchmark: t.raw["styles"] for t in takes}
    assert [s.benchmark for s in clap.sources] == ["BM-DRUM-01", "BM-DRUM-02"]
    assert clap.styles == {**of["BM-DRUM-01"], **of["BM-DRUM-02"]}
    # where two takes fit a style unlike, the part fits it as well as the better of them
    assert backfill._most({"a": 0.5, "b": 1.0}, {"a": 0.8}) == {"a": 0.8, "b": 1.0}


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-BEN-05")
def test_a_synth_kits_open_hat_keeps_ringing(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    """The kit plays an open hat with the closed one's synth, left to ring longer."""
    renders, conn = rated
    digest = render(renders, conn, "BM-DRUM-02", "synth-kit", 4)
    report = renders / "BM-DRUM-02" / digest / "report.json"
    said = json.loads(report.read_text())
    said["kit"] = [{"voice": v, "sound": "mph_hat"} for v in ("chh", "ohh")]
    report.write_text(json.dumps(said))
    folder = tmp_path / "parts"
    backfill.backfill(backfill.passed_takes(renders, conn), folder)
    found = registry.discover(root=folder).parts
    closed, opened = (found[f"sound/{v}/bm-drum-02"].body for v in ("chh", "ohh"))
    assert opened["sound"] == closed["sound"] == {"synth": "mph_hat"}
    assert opened["params"] == kit.SYNTHS["hat_open"][1] == {"decay": 0.45}
    assert closed["params"] == kit.SYNTHS["hat"][1] == {"decay": 0.06}


@pytest.mark.req("REQ-PRT-03")
def test_a_variant_is_applied_so_a_part_is_what_dean_heard(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    renders, conn = rated
    render(renders, conn, "BM-SC-01", "exaggerated", 4)
    render(renders, conn, "BM-SC-01", "fresh-take", 4)
    folder = tmp_path / "parts"
    backfill.backfill(backfill.passed_takes(renders, conn, ["sidechain"]), folder)
    found = registry.discover(root=folder).parts
    duck = found["mix/detroit-techno/bm-sc-01"]
    assert duck.tags == (registry.PRODUCTION,)  # its variant's: Dean's pick for production
    assert found["pattern/kick/bm-sc-01"].tags == ()  # which says nothing of a kick
    raw = score.load("BM-SC-01")
    exaggerated = next(v for v in raw.variants if v.name == "exaggerated")
    assert duck.body["sidechain"]["depth_db"] == dict(exaggerated.sidechain)["depth_db"]
    picked = found["sound/kick/bm-sc-01-fresh-take"]
    assert picked.body["sound"]["role"] == "kick" and "hash" in picked.body["sound"]
    assert found["mix/detroit-techno/bm-sc-01-fresh-take"].tags == ()  # its score's


@pytest.mark.req("REQ-PRT-03")
def test_a_track_gives_its_form_and_mix_and_its_excerpts_share_them(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    renders, conn = rated
    render(renders, conn, "BM-LTFS-01", "supercollider", 3)  # an excerpt
    render(renders, conn, "BM-LTFS-05", "supercollider", 4)  # its track
    folder = tmp_path / "parts"
    takes = backfill.passed_takes(renders, conn, ["love-train-remix-1-free-synthesised"])
    done = backfill.backfill(takes, folder)
    found = registry.discover(root=folder).parts
    form = found["form/detroit-techno/bm-ltfs-05"]
    assert all(":" not in p for s in form.body["sections"] for p in s["play"])  # no cues
    assert form.styles == {"detroit-techno": 0.6, "jersey-garage": 0.4}
    mix = found["mix/detroit-techno/bm-ltfs-05"]
    assert [s.benchmark for s in mix.sources] == ["BM-LTFS-05", "BM-LTFS-01"]
    assert mix.tags == (registry.PRODUCTION,) and form.tags == ()  # made to carry a track
    assert not [d for d in done if d.part.endswith("bm-ltfs-01")]  # named after the track
    assert "renoise" not in found["sound/bass/bm-ltfs-05"].body  # a SuperCollider take
    assert found["sound/bass/bm-ltfs-05"].pitched
    for part in found.values():
        scores.score_of(part)


@pytest.mark.req("REQ-PRT-03")
def test_every_take_of_every_example_backfills_into_parts_that_play(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    renders, conn = rated
    for benchmark in score.available():
        for variant in score.all_variants(score.load(benchmark)):
            render(renders, conn, benchmark, variant.name, 3)
    folder = tmp_path / "parts"
    backfill.backfill(backfill.passed_takes(renders, conn), folder)
    found = registry.discover(root=folder)
    assert found.problems == ()
    assert {p.kind for p in found.parts.values()} == {"pattern", "sound", "mix", "form"}
    for part in found.parts.values():
        scores.score_of(part)
        assert write.text(part) == (folder / f"{part.id}.toml").read_text()


@pytest.mark.req("REQ-PRT-01")
def test_a_part_written_reads_back_the_same(tmp_path: Path) -> None:
    deans = registry.discover(root=write_parts(tmp_path / "a")).parts
    for part_id, part in deans.items():
        copy = tmp_path / "b" / f"{part_id}.toml"
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(write.text(part))
        again = registry.read(copy, tmp_path / "b")
        assert (again.body, again.sources, again.styles, again.why) == (
            part.body,
            part.sources,
            part.styles,
            part.why,
        )
    assert len(deans) == len(PARTS)


def cfg_with(tmp_path: Path, **extra: object) -> config.Config:
    raw = config.deep_merge(
        config._defaults(), {"paths": {"data_dir": str(tmp_path / "data")}, **extra}
    )
    return config.parse(raw)


def args(*argv: str) -> argparse.Namespace:
    return cli.build_parser().parse_args(["parts", *argv])


@pytest.mark.req("REQ-PRT-03")
def test_backfill_writes_only_into_its_parts_folder_and_says_what(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mine = tmp_path / "my-parts"
    cfg = cfg_with(tmp_path, parts={"folders": [str(mine)]})
    cfg.data_dir.mkdir(parents=True)
    conn = db.connect(cfg.data_dir / db.FILENAME)
    render(cfg.data_dir / retention.RENDERS, conn, "BM-BASS-01", "supercollider", 5)
    conn.commit()
    conn.close()
    deans = tmp_path / "repo-parts"
    monkeypatch.setattr(registry, "ROOT", deans)
    before = {p for p in tmp_path.rglob("*") if p.is_file()}
    assert parts_commands.dispatch(args("backfill", "bass", "--own"), cfg) == 0
    out = capsys.readouterr().out
    assert "wrote pattern/acid/bm-bass-01 (BM-BASS-01 supercollider)" in out
    assert "1 passed takes: wrote 2 parts" in out
    made = {p for p in tmp_path.rglob("*") if p.is_file()} - before
    made = {p for p in made if not p.name.startswith(db.FILENAME)}  # SQLite's own index
    assert made and all(p.is_relative_to(mine) for p in made)
    assert parts_commands.dispatch(args("backfill", "bass"), cfg) == 0  # into parts/
    assert (deans / "pattern" / "acid" / "bm-bass-01.toml").is_file()
    assert parts_commands.dispatch(args("list"), cfg) == 0
    assert (
        "pattern/acid/bm-bass-01  (acid-house, detroit-techno; 5★, yours)"
        in capsys.readouterr().out
    )
    nowhere = cfg_with(tmp_path)
    assert parts_commands.dispatch(args("backfill", "--own"), nowhere) == 2
    assert parts_commands.dispatch(args("backfill", "no-such-project"), cfg) == 2


@pytest.mark.req("REQ-PRT-03")
def test_backfill_needs_no_catalogue_and_finds_no_take_without_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(registry, "ROOT", tmp_path / "repo-parts")
    projects.use(projects.Settings())
    assert parts_commands.dispatch(args("backfill"), cfg_with(tmp_path)) == 0
    assert "0 passed takes: wrote 0 parts" in capsys.readouterr().out
