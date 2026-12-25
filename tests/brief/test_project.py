"""The same brief gives the same project, and hand edits are kept
(spec/components/briefs.md: REQ-ASM-02, REQ-ASM-07)."""

from __future__ import annotations

import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mph.bench import projects
from mph.brief import assemble, brief, project, written
from mph.parts.registry import Registry
from tests.brief import samples
from tests.brief.samples import FOUR, OFFBEATS, grid, registry_of

TRACK, BLOCK = "BM-DEMOG-05.toml", "BM-DEMOG-01.toml"
FILES = {projects.PROJECT_FILE, TRACK, BLOCK}


def parts(*more: Any) -> Registry:
    kicks = [grid("kick", f"k{n}", FOUR, bpm=120.0 + n) for n in range(3)]
    return registry_of(*samples.groove(), *kicks, *more)


def folder_of(tmp_path: Path, name: str = "night-drive") -> Path:
    folder = tmp_path / name
    folder.mkdir(parents=True)
    (folder / projects.BRIEF_FILE).write_text("level = 1\nstyles = { detroit-techno = 1 }\n")
    return folder


def write(folder: Path, found: Registry, *, force: bool = False, **fields: Any) -> project.Outcome:
    return project.write(folder, samples.assembled(found, **fields), force=force)


def held(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


# --- the same brief, the same bytes (REQ-ASM-02) -----------------------------------------


@pytest.mark.req("REQ-ASM-02")
def test_the_same_brief_seed_and_parts_give_the_same_bytes(tmp_path: Path) -> None:
    one, two = folder_of(tmp_path, "one"), folder_of(tmp_path, "two")
    write(one, parts())
    write(two, Registry(dict(reversed(list(parts().parts.items())))))  # found in another order
    assert held(one) == held(two)
    before = held(one)
    assert set(write(one, parts()).files.values()) == {project.SAME}
    assert held(one) == before


@pytest.mark.req("REQ-ASM-02")
def test_another_seed_is_another_one_that_still_meets_the_brief(tmp_path: Path) -> None:
    form = ["intro 8: kick", "groove 16"]
    tracks = {
        samples.assembled(parts(), form=form, bpm=126, seed=seed).voices[0].pattern.part.id
        for seed in range(1, 13)
    }
    assert len(tracks) > 1
    for seed in range(1, 13):
        found = samples.assembled(parts(), form=form, bpm=126, seed=seed)
        assert (found.track["bpm"], found.track["bars"]) == (126, 24)
        assert found.track["seed"] == seed


@pytest.mark.req("REQ-ASM-02")
def test_the_record_names_every_part_by_its_hash_and_every_file(tmp_path: Path) -> None:
    folder = folder_of(tmp_path)
    lent = grid("shaker", "played", OFFBEATS, **samples.PLAYED)
    found = samples.assembled(parts(lent))
    project.write(folder, found)
    record = project.record(folder)
    used = {p["id"]: p for p in record["part"]}
    kick, hat = (next(v for v in found.voices if v.name == n) for n in ("kick", "chh"))
    assert used[kick.pattern.part.id]["hash"] == kick.pattern.part.digest
    assert used[kick.pattern.part.id]["stars"] == 5
    assert used[lent.id]["plays"] == ["chh's feel"] and hat.feel is not None
    assert set(used) == {u.part.id for u in found.used()}
    assert record["files"] == {n: project.digest((folder / n).read_bytes()) for n in FILES}
    assert (record["level"], record["seed"], record["block"]) == (1, 1, [1, 32])


@pytest.mark.req("REQ-ASM-02")
def test_an_assembly_that_comes_out_different_says_what_changed(tmp_path: Path) -> None:
    folder = folder_of(tmp_path)
    assert write(folder, registry_of(*samples.groove())).changes == ()  # the first one
    changed = [p for p in samples.groove() if p.role != "kick" and p.id != "pattern/ohh/offbeats"]
    again = registry_of(
        *changed,
        grid("kick", "four", OFFBEATS),  # the part itself
        samples.sound("kick", "909", "mph_kick909", stars=4),  # its stars
        grid("ohh", "other", OFFBEATS),  # another part in its place
    )
    assert write(folder, again).changes == (
        "pattern/kick/four itself changed",
        "pattern/ohh/offbeats is no longer used",
        "pattern/ohh/other is used now",
        "sound/kick/909 went from 5 to 4 stars",
    )
    (folder / projects.BRIEF_FILE).write_text("level = 1\nstyles = { house = 1 }\n")
    assert write(folder, again, seed=2).changes == ("the brief changed", "the seed changed")
    louder = replace(samples.TARGETS, target_lufs_integrated=-7.0)
    made = assemble.assemble(samples.brief_of(seed=2), again, louder, samples.AUDIO)
    assert project.write(folder, made).changes == ("mph itself or its config changed",)


# --- hand edits (REQ-ASM-07) -------------------------------------------------------------


@pytest.mark.req("REQ-ASM-07")
def test_a_file_someone_changed_is_kept_until_it_is_forced(tmp_path: Path) -> None:
    folder = folder_of(tmp_path)
    write(folder, parts())
    edited = (folder / TRACK).read_text("utf-8").replace("bpm = 120", "bpm = 121")
    (folder / TRACK).write_text(edited, "utf-8")
    outcome = write(folder, parts(), seed=2)
    assert outcome.kept == (TRACK,) and outcome.files[BLOCK] != project.KEPT
    assert (folder / TRACK).read_text("utf-8") == edited
    assert TRACK not in project.record(folder)["files"]  # it isn't mph's any more
    again = write(folder, parts(), seed=2)
    assert again.kept == (TRACK,) and again.changes == ()  # nor the next time
    forced = write(folder, parts(), seed=2, force=True)
    assert forced.files[TRACK] == project.WRITTEN and forced.kept == ()
    assert write(folder, parts(), seed=3).kept == ()  # and it is mph's again


@pytest.mark.req("REQ-ASM-07")
def test_a_project_file_written_by_hand_is_kept_and_mphs_own_start_isnt(tmp_path: Path) -> None:
    by_hand = folder_of(tmp_path / "a", "night-drive")
    (by_hand / projects.PROJECT_FILE).write_text('name = "By hand"\nabout = "mine"\n')
    assert write(by_hand, parts()).kept == (projects.PROJECT_FILE,)
    started = brief.new(tmp_path / "b", "night-drive", level=1, styles={"detroit-techno": 1.0})
    assert write(started, parts()).files[projects.PROJECT_FILE] == project.WRITTEN


@pytest.mark.req("REQ-ASM-01")
def test_the_files_load_before_any_is_written(tmp_path: Path) -> None:
    folder = folder_of(tmp_path)
    broken = [p for p in samples.groove() if p.id != "sound/kick/909"]
    params = {"params": {"decay": "long"}}
    bad = samples.sound("kick", "odd", "mph_kick", body=params)
    with pytest.raises(brief.BriefError, match="its parts don't make a score mph can play"):
        write(folder, registry_of(*broken, bad))
    assert [p.name for p in folder.iterdir()] == [projects.BRIEF_FILE]


@pytest.mark.req("REQ-ASM-01")
def test_a_project_says_what_it_is_for_unless_the_brief_does() -> None:
    found = samples.assembled(parts(), name="Night drive")
    made = tomllib.loads(written.project_text(found))
    assert made["name"] == "Night drive"
    assert made["about"].startswith("Assembled by mph from a level-1 brief")
    assert "Detroit techno (100%) at 120 bpm" in made["about"]
    about = samples.assembled(parts(), about="For the last hour.")
    assert tomllib.loads(written.project_text(about))["about"] == "For the last hour."


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.req("REQ-MST-12")
def test_a_project_says_what_its_finished_track_is(tmp_path: Path) -> None:
    said = {"artist": "Someone", "genre": "Techno"}
    styles = {"house": 0.3, "detroit-techno": 0.7}
    found = samples.assembled(parts(), name="Night drive", key="A minor", styles=styles)
    made = tomllib.loads(written.project_text(found))["release"]
    assert made == {
        "title": "Night drive",
        "genre": "Detroit techno",
        "key": "A minor",
        "tags": "detroit techno, house",
        "about": "",  # what mph wrote for the project says how it was made
    }
    folder = folder_of(tmp_path)
    made = samples.assembled(
        parts(), name="Night drive", about="A drive.", key="A minor", release=said
    )
    project.write(folder, made)
    kept = projects.read(folder, example=False)
    rest = {"title": "Night drive", "key": "A minor", "tags": "detroit techno"}
    assert kept.release == {**rest, **said} and not kept.problem
