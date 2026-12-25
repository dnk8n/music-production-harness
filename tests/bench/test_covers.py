"""A track's cover, drawn from the track itself (spec/components/release.md: REQ-REL-06,
REQ-REL-07, REQ-REL-09)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from mph import cli, setart
from mph.bench import covers, releases, score
from mph.bench.covers import FULL
from mph.config import Config
from tests.bench.test_handover import ID, music
from tests.bench.test_render import cfg_for
from tests.fake_setart import GitHub, github, picture_of

__all__ = ["github", "music"]  # the fixtures: Setart on a made-up GitHub, and a track

BLOCK = f'id = "BM-BLOCK"\nexcerpt = {{ of = "{ID}", bars = [1, 2] }}\n'


def cover(cfg: Config, runner: GitHub, *argv: str) -> int:
    return covers.dispatch(cli.build_parser().parse_args(["cover", *argv]), cfg, runner)


def drawings(runner: GitHub) -> int:
    return sum("render" in call for call in runner.calls)


@pytest.mark.req("REQ-REL-07")
def test_six_covers_are_drawn_to_choose_from_and_six_more(
    tmp_path: Path, music: Path, github: GitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    assert cover(cfg, github, ID) == 0
    here = cfg.data_dir / "releases" / ID
    found = covers.drawn(cfg.data_dir, ID)
    assert list(found) == [0, 1, 2, 3, 4, 5]
    assert found[4] == here / "covers" / "4.jpg"
    assert found[4].read_bytes() == picture_of("night-bus 4-x0.2")
    out = capsys.readouterr().out
    assert str(found[4]) in out and f"`mph cover {ID} --pick N`" in out and "`--from 6`" in out
    assert cover(cfg, github, ID, "--from", "6") == 0
    assert list(covers.drawn(cfg.data_dir, ID)) == list(range(12))
    drawn_from = json.loads((here / "track.json").read_text())
    assert (drawn_from["title"], drawn_from["key"]) == ("Night bus", "C# minor")  # as released
    assert drawn_from["voices"] and "link" not in drawn_from  # its score isn't on GitHub


@pytest.mark.req("REQ-REL-07")
@pytest.mark.req("REQ-REL-06")
def test_a_picked_cover_is_the_tracks_artwork_at_full_size(
    tmp_path: Path, music: Path, github: GitHub
) -> None:
    cfg = cfg_for(tmp_path)
    releases.save(cfg.data_dir, ID, releases.Release({"genre": "Electro"}, text="mine"))
    assert cover(cfg, github, ID, "--pick", "4") == 0
    full = cfg.data_dir / "releases" / ID / FULL
    assert full.read_bytes() == picture_of("night-bus 4")
    typed = releases.load(cfg.data_dir, ID)
    assert typed.said == {"genre": "Electro", "artwork": FULL} and typed.text == "mine"
    assert typed.drawn is not None and (typed.drawn.seed, typed.drawn.setart) == (4, "dnk8n/setart")
    assert covers.is_drawn(typed) and covers.drawn_by(typed) == "https://github.com/dnk8n/setart"
    assert releases.said(cfg, score.load(ID), "", {})["artwork"].value == str(full)
    given = replace(typed, said={**typed.said, "artwork": "mine.png"})
    assert not covers.is_drawn(given) and covers.drawn_by(given) == ""


@pytest.mark.req("REQ-REL-07")
def test_a_cover_is_drawn_again_when_the_track_has_changed(
    tmp_path: Path, music: Path, github: GitHub
) -> None:
    cfg = cfg_for(tmp_path)
    said: list[str] = []

    def brought_up_to_date() -> tuple[int, str]:
        before = drawings(github)
        why = covers.brought_up_to_date(cfg, github, score.load(ID), said.append)
        return drawings(github) - before, why

    assert brought_up_to_date() == (0, "")  # no cover was picked
    assert cover(cfg, github, ID) == 0 and cover(cfg, github, ID, "--pick", "2") == 0
    assert brought_up_to_date() == (0, "")  # it is as it was
    changed = (music / f"{ID}.toml").read_text().replace("bpm = 120", "bpm = 124")
    (music / f"{ID}.toml").write_text(changed)
    assert brought_up_to_date() == (1, "")
    assert said[0] == "drawing cover 2 again, as the track has changed since"
    assert covers.drawn(cfg.data_dir, ID) == {}  # the small ones were of the older version
    assert brought_up_to_date() == (0, "")
    full = cfg.data_dir / "releases" / ID / FULL
    (music / f"{ID}.toml").write_text(changed.replace("bpm = 124", "bpm = 126"))
    github.draws = False
    assert "couldn't be drawn again, so it is the older one: " in brought_up_to_date()[1]
    assert full.is_file()
    full.unlink()
    assert "couldn't be drawn, so it has none: " in brought_up_to_date()[1]
    typed = releases.load(cfg.data_dir, ID)
    assert "artwork" not in typed.said and typed.drawn is None


@pytest.mark.req("REQ-REL-06")
def test_a_picture_of_ones_own_is_kept_square_with_the_release(
    tmp_path: Path, music: Path, github: GitHub
) -> None:
    cfg = cfg_for(tmp_path)
    picture = tmp_path / "mine.jpg"
    picture.write_bytes(picture_of("mine"))
    kept = covers.given(cfg, github, ID, picture)
    assert kept == cfg.data_dir / "releases" / ID / covers.GIVEN
    assert kept.read_bytes() == picture_of("mine")  # a square JPEG already


@pytest.mark.req("REQ-REL-07")
def test_covers_of_an_older_version_of_the_track_are_known(
    tmp_path: Path, music: Path, github: GitHub
) -> None:
    cfg = cfg_for(tmp_path)
    assert not covers.outdated(cfg, score.load(ID))  # none are drawn yet
    assert not setart.is_here(cfg.data_dir, cfg.artwork)
    assert cover(cfg, github, ID) == 0
    assert setart.is_here(cfg.data_dir, cfg.artwork)
    assert not covers.outdated(cfg, score.load(ID))
    releases.save(cfg.data_dir, ID, releases.Release({"title": "Last bus"}))
    assert covers.outdated(cfg, score.load(ID))  # its title is what they are drawn under


@pytest.mark.req("REQ-REL-07")
def test_a_cover_chosen_in_a_form_is_drawn_when_the_release_is_made(
    tmp_path: Path, music: Path, github: GitHub
) -> None:
    cfg, found = cfg_for(tmp_path), score.load(ID)
    said: list[str] = []
    assert cover(cfg, github, ID, "--pick", "2") == 0
    before = releases.load(cfg.data_dir, ID)
    assert covers.chosen(cfg, before, 2) == before  # it is this one already
    typed = covers.chosen(cfg, before, 5)
    assert covers.is_drawn(typed) and covers.drawn_by(typed) == "https://github.com/dnk8n/setart"
    releases.save(cfg.data_dir, ID, typed)
    assert covers.brought_up_to_date(cfg, github, found, said.append) == ""
    assert said == ["drawing cover 5 at full size"]
    full = cfg.data_dir / "releases" / ID / FULL
    assert full.read_bytes() == picture_of("night-bus 5")
    releases.save(cfg.data_dir, ID, covers.chosen(cfg, typed, 1))
    github.draws = False
    why = covers.brought_up_to_date(cfg, github, found, said.append)
    assert "it has none" in why  # not the picture of another one


@pytest.mark.req("REQ-REL-05")
@pytest.mark.req("REQ-REL-07")
def test_what_is_changed_while_a_cover_is_drawn_stays(
    tmp_path: Path, music: Path, github: GitHub
) -> None:
    cfg, found = cfg_for(tmp_path), score.load(ID)
    releases.save(cfg.data_dir, ID, covers.chosen(cfg, releases.Release({"genre": "House"}), 5))

    def meanwhile(change: releases.Release) -> str:
        """Drawing says what it does before it starts: somebody changes the form then."""
        first = iter([True])

        def say(_: str) -> None:
            if next(first, False):
                releases.save(cfg.data_dir, ID, change)

        return covers.brought_up_to_date(cfg, github, found, say)

    typed = releases.load(cfg.data_dir, ID)
    assert meanwhile(replace(typed, said={**typed.said, "genre": "Electro"})) == ""
    now = releases.load(cfg.data_dir, ID)
    assert now.said["genre"] == "Electro" and now.drawn is not None and now.drawn.track
    releases.save(cfg.data_dir, ID, covers.chosen(cfg, now, 2))
    another = covers.chosen(cfg, now, 3)
    assert meanwhile(another) == ""
    assert releases.load(cfg.data_dir, ID) == another  # it is drawn when its turn comes
    github.draws = False
    releases.save(cfg.data_dir, ID, covers.chosen(cfg, now, 1))
    assert "it has none" in meanwhile(another)
    assert releases.load(cfg.data_dir, ID) == another


@pytest.mark.req("REQ-REL-07")
def test_a_blocks_cover_is_its_whole_tracks(tmp_path: Path, music: Path, github: GitHub) -> None:
    (music / "BM-BLOCK.toml").write_text(BLOCK)
    cfg = cfg_for(tmp_path)
    assert cover(cfg, github, "BM-BLOCK") == 0
    assert len(covers.drawn(cfg.data_dir, ID)) == covers.AT_ONCE
    assert not (cfg.data_dir / "releases" / "BM-BLOCK").exists()


@pytest.mark.req("REQ-REL-09")
def test_a_picked_cover_goes_back_to_setart_as_a_pull_request(
    tmp_path: Path, music: Path, github: GitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    assert cover(cfg, github, ID, "--offer") == 1
    assert f"no cover is picked for {ID}" in capsys.readouterr().err
    assert covers.offered(cfg.data_dir, ID) is None
    assert cover(cfg, github, ID, "--pick", "4") == 0
    assert cover(cfg, github, ID, "--offer") == 0
    (pull,) = github.pulls
    assert (pull["repo"], pull["title"]) == ("dnk8n/setart", 'Cover for "Night bus"')
    assert "`albums/night_bus/brief.md`" in pull["body"] and "no picture" in pull["body"]
    branch = github.files("someone/setart", "mph/night-bus")
    assert "Seed 4" in branch["albums/night_bus/brief.md"]
    assert not [name for name in branch if name.endswith(".jpg")]
    offered = covers.offered(cfg.data_dir, ID)
    assert offered is not None and offered.url == pull["url"] and not offered.failed
    assert f"offered: {pull['url']}" in capsys.readouterr().out


@pytest.mark.req("REQ-REL-09")
def test_a_cover_that_cant_be_offered_says_why_and_is_kept(
    tmp_path: Path, music: Path, github: GitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    assert cover(cfg, github, ID, "--pick", "4") == 0
    github.signed_in = False
    assert cover(cfg, github, ID, "--offer") == 1
    offered = covers.offered(cfg.data_dir, ID)
    assert offered is not None and offered.failed and "gh auth login" in offered.why
    assert "not offered: " in capsys.readouterr().out
    assert covers.is_drawn(releases.load(cfg.data_dir, ID))


@pytest.mark.req("REQ-REL-08")
def test_a_track_or_a_setart_that_isnt_there_is_named(
    tmp_path: Path, music: Path, github: GitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    assert cover(cfg, github, "BM-NOPE") == 1
    assert "no such benchmark: BM-NOPE" in capsys.readouterr().err
    github.offline = True
    assert cover(cfg, github, ID) == 1
    assert "dnk8n/setart" in capsys.readouterr().err
    assert covers.drawn(cfg.data_dir, ID) == {}
