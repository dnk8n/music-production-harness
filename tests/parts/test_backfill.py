"""A passed take becomes parts (spec/components/briefs.md: REQ-PRT-03)."""

from __future__ import annotations

import argparse
import json
import sqlite3
import tomllib
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from mph import cli, config, retention
from mph.bench import kit, projects, score
from mph.brief import turnaround
from mph.catalogue import db
from mph.parts import backfill, registry, scores, write
from mph.parts import commands as parts_commands
from tests.parts.samples import PARTS, write_parts
from tests.parts.takes import A_HAT, PINNED, ids, render


def downloaded(conn: sqlite3.Connection, digest: str, source: str, licence: str = "cc0") -> None:
    """Record a sound as one mph fetched, by its source and its id there."""
    name, remote_id = source.split(" ", 1)
    conn.execute("INSERT OR IGNORE INTO source VALUES (?, 'remote', '', 'varies', 0)", (name,))
    conn.execute(
        "INSERT OR IGNORE INTO asset (hash, bytes, container, origin) "
        "VALUES (?, 1, 'wav', 'source')",
        (digest,),
    )
    conn.execute(
        "INSERT INTO download VALUES (?, ?, ?, '', '', ?, ?, 'somebody', ?, '', '')",
        (name, remote_id, digest, f"https://{name}.org/s/{remote_id}/", "A sound", licence),
    )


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
def test_a_rating_of_the_render_before_a_score_changed_makes_no_parts(
    rated: tuple[Path, sqlite3.Connection],
) -> None:
    renders, conn = rated
    digest = render(renders, conn, "BM-DRUM-01", "supercollider", 4)
    conn.execute("UPDATE rating SET status = 'unresolved'")  # good, and still wanted more
    assert [t.variant for t in backfill.passed_takes(renders, conn, ["drum-patterns"])] == [
        "supercollider"
    ]
    report = json.loads((renders / "BM-DRUM-01" / digest / "report.json").read_text())
    moved = renders / "BM-DRUM-01" / ("f" * 16)  # its score changed, so it rendered again
    moved.mkdir()
    newer = {**report, "score_hash": "f" * 16, "rendered_at": "2026-12-03T00:00:00Z"}
    (moved / "report.json").write_text(json.dumps(newer))
    assert backfill.passed_takes(renders, conn, ["drum-patterns"]) == []  # Dean hasn't heard it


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
@pytest.mark.req("REQ-FBK-02")
def test_a_take_rated_again_changes_the_stars_of_its_parts(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    """Dean took BM-DRUM-09's first takes from 5 stars to 2, and their parts still had 5."""
    renders, conn = rated
    digest = render(renders, conn, "BM-DRUM-01", "supercollider", 5)
    render(renders, conn, "BM-SC-01", "supercollider", 3)  # the same kick
    folder = tmp_path / "parts"
    backfill.backfill(backfill.passed_takes(renders, conn), folder)
    before = registry.discover(root=folder).parts
    assert backfill.rated_again(conn, folder) == backfill.rated_again(None, folder) == []

    def rate(stars: int, scope: str, score_hash: str) -> None:
        conn.execute(
            "INSERT INTO rating (benchmark, score_hash, scope, stars, notes, created_at, take, "
            "via) VALUES ('BM-DRUM-01', ?, ?, ?, '', '2027-01-01T00:00:00Z', 'sc', 'page')",
            (score_hash, scope, stars),
        )

    rate(1, "take", "f" * 16)  # another render's rating says nothing of this one
    rate(4, "all", digest)  # nor does the whole benchmark's, beside the take's own
    assert backfill.rated_again(conn, folder) == []
    rate(2, "take", digest)
    done = backfill.rated_again(conn, folder)
    kick = registry.discover(root=folder).parts["pattern/kick/bm-drum-01"]
    assert [(s.benchmark, s.stars) for s in kick.sources] == [("BM-DRUM-01", 2), ("BM-SC-01", 3)]
    assert {d.take for d in done} == {"BM-DRUM-01 supercollider: 5 to 2"}
    now = registry.discover(root=folder).parts
    assert now.keys() == before.keys()  # a part that no longer passes stays, and counts for less
    assert {p.digest for p in now.values()} == {p.digest for p in before.values()}
    assert [t.benchmark for t in backfill.passed_takes(renders, conn)] == ["BM-SC-01"]
    rate(0, "take", digest)  # cleared, so the whole benchmark's 4 stars stand again
    assert {d.take for d in backfill.rated_again(conn, folder)} == {
        "BM-DRUM-01 supercollider: 2 to 4"
    }
    assert backfill.rated_again(conn, folder) == []


@pytest.mark.req("REQ-PRT-03")
def test_where_two_parts_are_one_the_take_goes_to_the_one_dean_has_heard(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    renders, conn = rated
    render(renders, conn, "BM-DRUM-01", "supercollider", 4)
    folder = tmp_path / "parts"
    backfill.backfill(backfill.passed_takes(renders, conn), folder)
    heard = folder / "pattern/kick/bm-drum-01.toml"
    part = registry.discover(root=folder).parts["pattern/kick/bm-drum-01"]
    for name in ("a-copy", "z-copy"):  # by name, one comes before it and one after
        copy = replace(part, id=f"pattern/kick/{name}", sources=(), made="by hand")
        heard.with_name(f"{name}.toml").write_text(write.text(copy), "utf-8")
    render(renders, conn, "BM-SC-01", "supercollider", 5)  # the same kick
    done = backfill.backfill(backfill.passed_takes(renders, conn), folder)
    assert part.id in ids(done, "added the take to")
    assert not any("-copy" in d.part for d in done)


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-ASM-21")
def test_a_phrase_that_someone_wrote_is_all_its_bars(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    """Only a track that mph assembled has bars that mph wrote out (REQ-PRT-05)."""
    renders, conn = rated
    render(renders, conn, "BM-RAVE-02", "supercollider", 5)
    folder = tmp_path / "parts"
    backfill.backfill(backfill.passed_takes(renders, conn), folder)
    grid = registry.discover(root=folder).parts["pattern/kick/bm-rave-02"].body["grid"]
    assert turnaround.turned({"grid": grid.split(" | ")[0]}, "kick")[0]["grid"] == grid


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
    fetched: dict[str, str] = {}
    for benchmark in score.available():
        loaded = score.load(benchmark)
        named = {v.name: v.sound for v in loaded.voices if v.sound.source}
        kit = [{"voice": n, "sound": "a file", "hash": s.hash} for n, s in named.items()]
        fetched.update({s.hash: s.source for s in named.values()})
        for variant in score.all_variants(loaded):
            render(renders, conn, benchmark, variant.name, 3, A_HAT, *kit)
    for digest, source in fetched.items():
        downloaded(conn, digest, source)
    folder = tmp_path / "parts"
    backfill.backfill(backfill.passed_takes(renders, conn), folder)
    found = registry.discover(root=folder)
    assert found.problems == ()
    assert {p.kind for p in found.parts.values()} == {"pattern", "sound", "mix", "form"}
    for part in found.parts.values():
        scores.score_of(part)
        assert write.text(part) == (folder / f"{part.id}.toml").read_text()


OTHER = "cd" * 32
RECORDED = f"""id = "BM-REC-00"
title = "Recordings"
bpm = 120
bars = 8
[voices.kalimba]
notes = "C5 - - - C5 - - - C5 - - - C5 - - -"
gate = "x - - . x - - . x - - . x - - ."
params = {{ release = 0.4 }}
[voices.kalimba.sound]
role = "kalimba"
hash = "{PINNED}"
from = "freesound 7"
root = "C5"
cents = -3
why = "one note"
[voices.choir]
notes = "C4 - - - - - - - - - - - - - - -"
gate = "x - - - - - - - - - - - - - - ."
params = {{ loop = 1, release = 0.8 }}
knobs = {{ release = [[1, 0.2], [9, 1]], cutoff = [[1, 800], [9, 3200]] }}
[voices.choir.sound]
role = "choir"
hash = "{PINNED}"
from = "freesound 7"
root = "C5"
why = "one note"
[voices.chop]
grid = "x . . . x . . . x . . . x . . ."
knobs = {{ dur = [[1, 0.25], [8, 0.25], [8, 0.05]] }}
[voices.chop.sound]
role = "vocal"
hash = "{PINNED}"
from = "freesound 7"
start = 0.5
why = "one word"
[voices.hat]
grid = "x . . . x . . . x . . . x . . ."
"""


RAINING = f"""{RECORDED}
[voices.place]
grid = "x . . . . . . . . . . . . . . ."
seconds = 2
knobs = {{ start = [[1, 3], [8, 17]] }}
[voices.place.sound]
role = "place"
hash = "{PINNED}"
from = "freesound 7"
start = 3
why = "rain"
"""


def takes_of_recordings(
    tmp_path: Path,
    rated: tuple[Path, sqlite3.Connection],
    *kit: dict[str, str],
    text: str = RECORDED,
) -> dict[str, registry.Part]:
    """The sounds a take of ``RECORDED`` gives, by role."""
    renders, conn = rated
    folder = tmp_path / "mine" / "recordings"
    folder.mkdir(parents=True)
    (folder / projects.PROJECT_FILE).write_text('name = "Recordings"\n')
    (folder / "BM-REC-00.toml").write_text(text)
    projects.use(projects.Settings(examples=False, folders=(folder.parent,)))
    render(renders, conn, "BM-REC-00", "supercollider", 5, *kit)
    backfill.backfill(backfill.passed_takes(renders, conn), tmp_path / "parts")
    found = registry.discover(root=tmp_path / "parts")
    assert found.problems == ()
    for part in found.parts.values():
        scores.score_of(part)
    return {p.role: p for p in found.of("sound")}


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-CAT-07")
def test_a_recordings_part_says_all_its_score_did_with_its_licence_and_credit(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    conn = rated[1]
    downloaded(conn, PINNED, "freesound 7")
    downloaded(conn, OTHER, "freesound 8", "cc-by")
    kit = [{"voice": v, "sound": "it", "hash": PINNED} for v in ("kalimba", "choir", "chop")]
    hat = {"voice": "hat", "sound": "a hat", "hash": OTHER, "why": "catalogue: best hat"}
    found = takes_of_recordings(tmp_path, rated, *kit, hat)
    assert found["kalimba"].body == {
        "params": {"release": 0.4},
        "sound": {
            "role": "kalimba",
            "hash": PINNED,
            "from": "freesound 7",
            "root": "C5",
            "cents": -3,
            "why": "one note",
        },
    }
    said = "A sound by somebody, https://freesound.org/s/7/"
    assert (found["kalimba"].licence, found["kalimba"].credit) == ("cc0", said)
    # The catalogue's own pick says where it is from too, so anyone can fetch it.
    assert found["hat"].body["sound"]["from"] == "freesound 8"
    assert found["hat"].licence == "cc-by" and found["hat"].credit.endswith("/s/8/")


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-BEN-24")
def test_a_knob_the_track_turns_is_held_at_the_middle_in_its_part(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    downloaded(rated[1], PINNED, "freesound 7")
    kit = [{"voice": v, "sound": "it", "hash": PINNED} for v in ("kalimba", "choir", "chop")]
    found = takes_of_recordings(tmp_path, rated, *kit)
    # Bar 4 of 8: frequencies move in octaves, and the rest evenly (REQ-MIX-03).
    held = {"release": 0.5, "cutoff": pytest.approx(800 * 4 ** (3 / 8), abs=0.001)}
    assert found["choir"].body["params"] == {"loop": 1, **held}
    assert found["chop"].body["seconds"] == 0.25  # and a chop's length is its seconds
    assert "params" not in found["chop"].body


@pytest.mark.req("REQ-PRT-01")
@pytest.mark.req("REQ-ASM-22")
def test_a_backgrounds_recording_says_how_long_it_is_and_starts_where_it_did(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    downloaded(rated[1], PINNED, "freesound 7")
    rated[1].execute("UPDATE asset SET duration_s = 61.788 WHERE hash = ?", (PINNED,))
    played = ("kalimba", "choir", "chop", "place")
    kit = [{"voice": v, "sound": "it", "hash": PINNED} for v in played]
    found = takes_of_recordings(tmp_path, rated, *kit, text=RAINING)
    assert found["place"].lasts == 61.7  # never more than there is
    assert found["place"].body["sound"]["start"] == 3
    assert found["place"].body["seconds"] == 2 and "params" not in found["place"].body
    assert found["chop"].lasts == found["kalimba"].lasts == 0  # nothing goes on in these


@pytest.mark.req("REQ-PRT-03")
def test_a_part_is_what_played_when_a_scores_recording_wasnt_there(
    tmp_path: Path, rated: tuple[Path, sqlite3.Connection]
) -> None:
    downloaded(rated[1], OTHER, "freesound 9")
    found = takes_of_recordings(
        tmp_path,
        rated,
        {"voice": "kalimba", "sound": "mph_kalimba", "hash": ""},
        {"voice": "choir", "sound": "mph_singer", "hash": ""},
        {"voice": "chop", "sound": "another", "hash": OTHER},
        {"voice": "hat", "sound": "mph_hat", "hash": ""},
    )
    assert found["kalimba"].body["sound"] == {"synth": "mph_kalimba"}
    assert found["hat"].body["sound"] == {}  # a search stays a search
    assert found["choir"].body == {
        "sound": {"synth": "mph_singer"},
        "params": {**kit.SYNTHS["choir"][1], "release": 0.5},  # it has no loop and no filter
    }
    assert found["choir"].licence == ""  # it is mph's own
    # Another recording has none of what the score said of the one it pins.
    assert found["chop"].body["sound"] == {
        "role": "vocal",
        "hash": OTHER,
        "from": "freesound 9",
        "why": "one word",
    }


@pytest.mark.req("REQ-PRT-03")
def test_a_takes_own_recording_has_none_of_what_its_score_said_of_the_first() -> None:
    raw = tomllib.loads(RECORDED)
    sound = {"hash": OTHER, "why": "another word"}
    raw["variants"] = {"another": {"voices": {"chop": {"sound": sound}}}}
    heard = {"voice": "chop", "sound": "it", "hash": OTHER}
    played = backfill.applied_variant(raw, "another", {"kit": [heard]})["voices"]
    assert played["chop"]["sound"] == {"role": "vocal", **sound}
    assert played["kalimba"]["sound"]["root"] == "C5"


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
        config.defaults(), {"paths": {"data_dir": str(tmp_path / "data")}, **extra}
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


@pytest.mark.req("REQ-PRT-01")
def test_the_list_of_parts_can_be_narrowed_by_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(registry, "ROOT", write_parts(tmp_path / "parts"))

    def listed(*words: str) -> list[str]:
        assert parts_commands.dispatch(args("list", *words), cfg_with(tmp_path)) == 0
        return [line.partition("  (")[0] for line in capsys.readouterr().out.splitlines()]

    assert listed() == sorted(PARTS)
    assert listed("kick") == ["pattern/kick/four-floor", "sound/kick/909"]
    assert listed("House", "kick", "pattern") == ["pattern/kick/four-floor"]  # one of its styles
    assert listed("mechanical") == ["pattern/kick/four-floor"]  # one of its tags
    (nothing,) = listed("kick", "banjo")
    assert nothing.endswith("tags: kick, banjo")
