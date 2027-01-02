"""The demo library (spec/components/companion-app.md, REQ-APP-25): made-up
sounds, projects, takes with renders and reports, ratings and ideas, and a
fake renderer and Renoise, written only into the folder it is given."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from mph.app import demo, demo_sounds, views
from mph.bench import feedback, projects, score, stems
from mph.catalogue import provenance
from mph.query import answers

pytestmark = pytest.mark.req("REQ-APP-25")


def test_it_writes_only_into_its_folder(tmp_path: Path) -> None:
    root = tmp_path / "demo"
    made = demo.make(root)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["demo"]
    assert made.lib.db_file.is_relative_to(root) and made.lib.data_dir.is_relative_to(root)
    assert demo.size_of(root) < 10 * 1024 * 1024  # small enough to make for every test run


def test_it_holds_every_kind_of_thing_the_views_show(tmp_path: Path) -> None:
    made = demo.make(tmp_path / "demo")
    projects.use(made.settings)
    assert {p.name for p in projects.current().projects} == {"Demo drums", "Demo track"}
    assert {"BM-DEMO-01", "BM-DEMO-02", "BM-DEMO-03", "BM-DEMOT-05"} <= set(score.available())
    renders = made.lib.renders
    assert feedback.latest(renders, "BM-DEMO-01", "renoise") is not None
    assert feedback.latest(renders, "BM-DEMOX-01", "renoise") is not None  # another branch's
    assert feedback.latest(renders, "BM-DEMO-03", "renoise") is None  # not rendered yet
    # Each sound the takes play alone: catalogue samples, synths' one-shots,
    # and a plug-in's hit, whose hash is its patch's (REQ-REN-15).
    plugged = feedback.latest(renders, "BM-DEMO-01", "renoise")
    assert plugged is not None
    hat = next(k for k in plugged["kit"] if k["voice"] == "ohh")
    assert hat["sound"].startswith("Surge XT: ") and len(hat["hash"]) == 16
    assert feedback.kept(renders, plugged, feedback.made_sound("ohh"))
    synths = feedback.latest(renders, "BM-DEMO-01", "supercollider")
    assert synths is not None
    assert all(feedback.kept(renders, synths, s) for s in feedback.made_sounds(synths))
    with made.lib.connect() as conn:
        # A take with its stems, a trial, and one that has changed since (REQ-BEN-26).
        found = {
            take: stems.wanted(made.cfg, conn, benchmark_id, take, made.home)
            for benchmark_id, take in (
                ("BM-DEMO-01", "renoise"),
                ("BM-DEMO-02", "supercollider"),
                ("BM-DEMO-01", "synth-kit"),
            )
        }
        trial, changed = found["supercollider"], found["synth-kit"]
        assert found["renoise"] is None
        assert trial is not None and trial.trial and not trial.changed
        assert changed is not None and changed.changed and not changed.trial
        assert conn.execute("SELECT count(*) FROM asset").fetchone()[0] >= 5
        assert conn.execute("SELECT count(*) FROM rating").fetchone()[0] >= 3
        assert conn.execute("SELECT count(*) FROM idea").fetchone()[0] == 3
        assert {r[0] for r in conn.execute("SELECT DISTINCT location FROM source")} == {
            str(tmp_path / "demo" / "sounds"),
            str(demo_sounds.store(made.lib.data_dir)),
        }


@pytest.mark.req("REQ-UX-11", "REQ-UX-13", "REQ-UX-14")
def test_it_holds_every_kind_of_sound_the_sound_views_show(tmp_path: Path) -> None:
    made = demo.make(tmp_path / "demo")
    sounds = made.sounds()
    data_dir = made.lib.data_dir
    with made.lib.connect() as conn:
        origin = dict(conn.execute("SELECT hash, origin FROM asset").fetchall())

        def there(digest: str) -> bool:
            path = provenance.locate(conn, data_dir, digest)
            return path is not None and path.is_file()

        assert origin[sounds.rain] == "download" and there(sounds.rain)
        fetched = conn.execute(
            "SELECT licence, creator FROM download WHERE asset_hash = ?", (sounds.rain,)
        ).fetchone()
        assert tuple(fetched) == ("cc-by", "A Made-Up Recordist")
        made_by_mph = (sounds.beat, sounds.half, sounds.cut, *sounds.stems.values())
        assert {origin[d] for d in made_by_mph} == {"derivative"}
        assert set(sounds.stems) == set(demo_sounds.PARTS)
        assert not there(sounds.stems[demo_sounds.EMPTIED])  # emptied, and no stash keeps it
        assert all(there(d) for part, d in sounds.stems.items() if part != demo_sounds.EMPTIED)
        stashed = conn.execute("SELECT name FROM stash WHERE asset_hash = ?", (sounds.beat,))
        assert [r[0] for r in stashed] == [demo_sounds.PICKS]
        assert origin[sounds.shaker] == "source" and not there(sounds.shaker)  # moved
        assert there(sounds.groove) and there(sounds.bass) and there(sounds.song)
        embedded = conn.execute(
            "SELECT count(*) FROM embedded WHERE asset_hash = ?", (sounds.bass,)
        ).fetchone()[0]
        assert embedded == 1  # what the file says about itself
        beat = provenance.lineage_tree(conn, sounds.beat)
        (stem,) = beat.inputs
        (song,) = stem.inputs
        assert beat.label.startswith("trim(") and stem.label.startswith("stems(")
        assert (song.digest, song.kind) == (sounds.song, "source")
    track = answers.renders_using(made.lib.renders, sounds.cut)
    assert [(played["benchmark"], played["voice"]) for played in track] == [("BM-DEMOT-05", "ohh")]


def test_its_fake_tools_record_what_they_were_asked(tmp_path: Path) -> None:
    runner = demo.DemoRunner()
    assert runner.run(["open", "-a", "Renoise", "song.xrns"]).ok
    assert runner.calls == [("open", "-a", "Renoise", "song.xrns")]
    assert not runner.capture(["ffmpeg", "-i", "x.aif"]).ok  # it decodes nothing
    assert runner.which("ffmpeg") is None


def test_a_copy_plays_its_own_sounds(tmp_path: Path) -> None:
    demo.make(tmp_path / "first")
    shutil.copytree(tmp_path / "first", tmp_path / "copy")
    copy = demo.opened(tmp_path / "copy")
    with copy.lib.connect() as conn:
        locations = {r[0] for r in conn.execute("SELECT location FROM source")}
    assert locations == {
        str(tmp_path / "copy" / "sounds"),
        str(demo_sounds.store(copy.lib.data_dir)),  # its downloads too
    }
    assert copy.lib.data_dir.is_relative_to(tmp_path / "copy")


def test_it_can_be_made_as_big_as_a_big_library(tmp_path: Path) -> None:
    made = demo.make(tmp_path / "demo", benchmarks=3, sounds=40)
    projects.use(made.settings)
    assert {"BM-DEMOA-01", "BM-DEMOA-03"} <= set(score.available())
    with made.lib.connect() as conn:
        assert conn.execute("SELECT count(*) FROM asset").fetchone()[0] >= 45
    found = views.projects_view(made.lib)
    many = next(p for p in found.projects if p.name == "Demo, many benchmarks")
    assert many.benchmarks == 3
