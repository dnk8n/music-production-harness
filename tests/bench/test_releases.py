"""What was typed for a track's release, kept (spec/components/release.md, REQ-REL-05)."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mph import release
from mph.bench import releases, score
from mph.bench.releases import Drawn, Release
from mph.release import Said
from tests.bench.test_handover import ID, music, write
from tests.bench.test_render import cfg_for

__all__ = ["music"]  # a mastered track in a project of the user's own

REPORT = {"score_hash": "abc123", "rendered_at": "2025-06-01T10:00:00+00:00"}


@pytest.mark.req("REQ-REL-05")
def test_what_was_typed_is_kept_as_it_was_typed(tmp_path: Path) -> None:
    assert releases.load(tmp_path, ID) == Release()
    typed = Release(
        said={"title": "Ünter den Linden", "genre": "", "about": "A bus.\nAt night."},
        text="My own words",
        drawn=Drawn(4, "d1", "dnk8n/setart", "c0ffee"),
        to="~/Music",
        with_stems=True,
        own="/a/mine.wav",
        project_file="/a/mine.xrns",
        offer=False,
    )
    path = releases.save(tmp_path, ID, typed)
    assert path == tmp_path / "releases" / ID / "release.json"
    assert releases.load(tmp_path, ID) == typed
    assert "Ünter den Linden" in path.read_text("utf-8")  # to be read by a person, too
    assert [p.name for p in path.parent.iterdir()] == ["release.json"]


@pytest.mark.req("REQ-REL-05")
@pytest.mark.req("REQ-UX-18")
def test_stems_that_were_on_until_turned_off_are_off_now(tmp_path: Path) -> None:
    path = releases.save(tmp_path, ID, Release({"title": "Last bus"}))
    path.write_text(path.read_text().replace('"with_stems": false', '"stems": true'))
    assert '"stems": true' in path.read_text()
    assert releases.load(tmp_path, ID) == Release({"title": "Last bus"})


@pytest.mark.req("REQ-REL-05")
@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("not json", "isn't one that mph wrote"),
        ('{"nonsense": 1}', "isn't one that mph wrote"),
        ('{"said": {"key": "H minor"}}', 'key is one such as "A minor"'),
    ],
)
def test_a_file_that_mph_cant_read_is_named_and_left(tmp_path: Path, text: str, said: str) -> None:
    path = releases.save(tmp_path, ID, Release())
    path.write_text(text)
    with pytest.raises(releases.ReleaseError, match=r"release\.json") as raised:
        releases.load(tmp_path, ID)
    assert said in str(raised.value) and path.read_text() == text


@pytest.mark.req("REQ-REL-05")
@pytest.mark.req("REQ-MST-12")
def test_what_was_typed_comes_before_the_project_and_the_config(
    tmp_path: Path, music: Path
) -> None:
    write(music, '[release]\nartist = "The Whole Project"\ngenre = "House"\nartwork = "a.png"\n')
    cfg = replace(cfg_for(tmp_path), release={"label": "Own Label", "artist": "Someone"})
    found = score.load(ID)

    def said() -> dict[str, Said]:
        return releases.said(cfg, found, "supercollider", REPORT)

    before = said()
    assert before["artist"] == Said("The Whole Project", "[release] in its project")
    assert before["label"] == Said("Own Label", "[release] in your config")
    assert before["artwork"].value == str(music / "a.png")
    assert before["year"] == Said("2025", "the day it was rendered")
    assert before["comment"].value == f"{ID}, supercollider take abc123, made with mph"
    releases.save(
        cfg.data_dir, ID, Release({"genre": "Electro", "label": "", "artwork": "cover.jpg"})
    )
    after = said()
    assert after["genre"] == Said("Electro", releases.TYPED)
    assert after["artist"] == before["artist"]  # it wasn't touched, so it follows its project
    assert after["label"].value == ""  # it was emptied, and stays empty
    assert after["artwork"].value == str(cfg.data_dir / "releases" / ID / "cover.jpg")


@pytest.mark.req("REQ-REL-05")
def test_only_what_differs_from_mphs_own_words_is_kept(tmp_path: Path, music: Path) -> None:
    write(music, '[release]\ngenre = "House"\nlabel = "Own Label"\n')
    cfg, found = cfg_for(tmp_path), score.load(ID)
    releases.save(cfg.data_dir, "BM-LAST", Release({"artist": "Someone", "label": "Old Label"}))
    releases.save(cfg.data_dir, ID, Release({"genre": "Electro"}))
    own = releases.said(cfg, found, "", {}, typed=False)
    assert own["genre"].value == "House"
    started = releases.starts(cfg, ID, own)
    assert started == {"artist": "Someone"}  # its project names a label itself
    left_alone = {name: own[name].value for name in ("title", "genre", "label", "bpm")}
    form = left_alone | {"artist": "Someone", "year": "", "key": ""}
    assert releases.differing(form, own, started) == {"artist": "Someone"}  # it goes on
    changed = {"genre": "", "label": "New", "bpm": "121,5", "artist": "", "track": "3"}
    kept = releases.differing(form | changed, own, started)
    assert kept == {"genre": "", "label": "New", "bpm": 121.5, "artist": "", "track": 3}
    assert releases.differing({"bpm": "120.0"}, own, started) == {}
    assert releases.differing({"bpm": "fast"}, own, started) == {"bpm": "fast"}  # to be refused


@pytest.mark.req("REQ-REL-02")
@pytest.mark.req("REQ-REL-05")
def test_a_track_is_about_what_its_project_is_about_unless_someone_says(
    tmp_path: Path, music: Path
) -> None:
    (music / "project.toml").write_text('name = "Night bus"\nabout = "The last bus home."\n')
    cfg, found = cfg_for(tmp_path), score.load(ID)
    assert releases.said(cfg, found, "", {})[release.ABOUT].value == "The last bus home."
    assert "year" not in releases.said(cfg, found, "", {})  # it hasn't been rendered yet
    releases.save(cfg.data_dir, ID, Release({"about": "Rain."}))
    assert releases.said(cfg, found, "", {})[release.ABOUT].value == "Rain."


@pytest.mark.req("REQ-REL-10")
def test_a_version_of_ones_own_says_what_it_was_started_from(tmp_path: Path, music: Path) -> None:
    found = releases.said(cfg_for(tmp_path), score.load(ID), "renoise", REPORT, by_hand=True)
    assert found["comment"].value == f"started from {ID}, renoise take abc123, made with mph"
    assert found["year"].value == f"{datetime.now(UTC):%Y}"


@pytest.mark.req("REQ-REL-05")
def test_the_next_release_can_start_from_the_last_one(tmp_path: Path) -> None:
    assert releases.last(tmp_path, ID) == Release()
    for number, name in enumerate(("BM-OLD", "BM-NEW", ID, "BM-BROKEN")):
        path = releases.save(tmp_path, name, Release({"artist": name}))
        os.utime(path, (number, number))
    assert releases.last(tmp_path, "BM-BROKEN").said == {"artist": ID}
    path.write_text("not json")
    os.utime(path, (9, 9))
    assert releases.last(tmp_path, ID) == Release()  # nothing to start from, and no failure


@pytest.mark.req("REQ-REL-01")
def test_a_title_makes_the_name_of_a_file() -> None:
    def named(title: str, mix: str = "Club master") -> str:
        return releases.file_name({"title": Said(title, ""), release.MIX: Said(mix, "")})

    assert named("Acid clave") == "Acid clave (Club master)"
    assert named("Either/Or: 1?", "") == "Either-Or- 1-"
    assert named(" Vol. 2. ", "") == "Vol. 2"
