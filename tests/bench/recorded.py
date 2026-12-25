"""A mastered track that plays mph's synths and recordings, for the tests of what of it may
be passed on (spec/components/release.md, REQ-REL-11 and REQ-REL-12)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from mph.bench import projects
from mph.catalogue import provenance
from tests.bench.test_handover import MASTER, RELEASE
from tests.bench.test_render import add_sample

ID = "BM-REC"
SCORE = """
id = "BM-REC"
title = "A track with recordings"
bpm = 120
bars = 4

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = {{ synth = "mph_kick909" }}
mix = {{ level = -2 }}

[voices.stab]
gate  = ". . x - - - x - - - x - - - x -"
notes = "C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4 C4"
sound = {{ synth = "mph_stab" }}
mix = {{ level = -8 }}

[voices.rain]
grid = "X . . . . . . . . . . . . . . ."
sound = {{ role = "place", hash = "{rain}", why = "rain" }}
mix = {{ level = -14 }}

[voices.conga]
grid = ". . x . . . . x . . x . . . . ."
sound = {{ role = "conga", hash = "{cut}", why = "one slap" }}
mix = {{ level = -10 }}

[voices.conga_far]
grid = ". . . . x . . . . . . . x . . ."
sound = {{ role = "conga", hash = "{cut}", why = "the same slap" }}
mix = {{ level = -16 }}
{master}
"""


@dataclass(frozen=True, slots=True)
class Sounds:
    """The recordings that the track plays, by their hashes, and where each file is."""

    rain: str  # a download from Freesound
    loop: str  # one of the user's own, from a pack,
    cut: str  # and what mph cut out of it, which is what plays
    files: dict[str, Path]


def sounds(conn: sqlite3.Connection, tmp_path: Path) -> Sounds:
    data = tmp_path / "data"
    store = data / "downloads" / "freesound"
    rain = add_sample(conn, store, "Night rain.wav", [("role", "place")], noise=True)
    lib = tmp_path / "music" / "samples"
    loop = add_sample(
        conn, lib / "Latin Pack", "Tumbao 3.wav", [("role", "conga")], form="loop", seconds=1.0
    )
    cut = add_sample(conn, tmp_path / "made", "cut.wav", [("role", "conga")], freq=300.0)
    held = provenance.cache_path(data, cut)
    held.parent.mkdir(parents=True)
    (tmp_path / "made" / "cut.wav").rename(held)
    with conn:
        conn.execute(
            "INSERT INTO source VALUES ('freesound', 'remote', ?, 'varies', NULL)", (str(store),)
        )
        conn.execute("UPDATE source SET location = ? WHERE id = 'lib'", (str(lib),))
        conn.execute("UPDATE source_file SET source_id = 'freesound' WHERE asset_hash = ?", (rain,))
        conn.execute(
            "UPDATE source_file SET rel_path = 'Latin Pack/Tumbao 3.wav' WHERE asset_hash = ?",
            (loop,),
        )
        conn.execute("DELETE FROM source_file WHERE asset_hash = ?", (cut,))
        conn.execute("UPDATE asset SET origin = 'derivative' WHERE hash = ?", (cut,))
        conn.execute(
            "INSERT INTO recipe VALUES ('r1', 'trim', 1, ?)",
            (json.dumps({"start": 0.25, "end": 0.55}),),
        )
        conn.execute("INSERT INTO derivation VALUES (?, 'r1', ?, 't')", (cut, json.dumps([loop])))
        conn.execute(
            "INSERT INTO download VALUES ('freesound', '380651', ?, 'Night rain.wav', 'u', "
            "'https://freesound.org/people/maker/sounds/380651/', 'Night rain.wav', 'maker', "
            "'cc0', 'http://creativecommons.org/publicdomain/zero/1.0/', 't')",
            (rain,),
        )
    files = {rain: store / "Night rain.wav", loop: lib / "Latin Pack" / "Tumbao 3.wav", cut: held}
    return Sounds(rain, loop, cut, files)


def project(tmp_path: Path, known: Sounds) -> Path:
    """A project of the user's own with the track in it."""
    folder = tmp_path / "music" / "projects" / "night-bus"
    folder.mkdir(parents=True)
    release = RELEASE.replace("BM-MIX", ID)
    (folder / "project.toml").write_text(f'name = "Night bus"\n{release}')
    text = SCORE.format(rain=known.rain, cut=known.cut, master=MASTER)
    (folder / f"{ID}.toml").write_text(text)
    projects.use(projects.Settings(examples=False, folders=(folder.parent,)))
    return folder
