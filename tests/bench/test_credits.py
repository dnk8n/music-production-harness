"""Who made what plays in a take (spec/components/release.md, REQ-REL-03)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from mph.bench import credits, kit
from mph.bench.credits import Instrument, Recording
from mph.bench.played import File
from tests.bench.test_render import add_sample, conn

__all__ = ["conn"]  # the catalogue fixture, from the render tests

BY = "https://creativecommons.org/licenses/by/4.0/"


def fetched(
    conn: sqlite3.Connection,
    digest: str,
    number: str,
    title: str,
    *,
    licence: str = "cc0",
    terms: str = "http://creativecommons.org/publicdomain/zero/1.0/",
    site: str = "freesound",
) -> str:
    """A sound from a free source, as the catalogue keeps where it came from."""
    page = f"https://{site}.example/{number}"
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO source VALUES (?, 'remote', 'd', 'mixed', NULL)", (site,)
        )
        conn.execute(
            "INSERT OR IGNORE INTO asset (hash, bytes, origin) VALUES (?, 1, 'download')", (digest,)
        )
        conn.execute(
            "INSERT INTO download VALUES (?, ?, ?, 'x', 'u', ?, ?, 'Maker', ?, ?, 't')",
            (site, number, digest, page, title, licence, terms),
        )  # fmt: skip
    return digest


def made_from(
    conn: sqlite3.Connection,
    digest: str,
    *inputs: str,
    recipe: str = "trim",
    params: Mapping[str, Any] = MappingProxyType({}),
) -> str:
    with conn:
        made = (f"r {digest}", recipe, json.dumps(dict(params)))
        conn.execute("INSERT INTO recipe VALUES (?, ?, 1, ?)", made)
        conn.execute(
            "INSERT INTO asset (hash, bytes, origin) VALUES (?, 1, 'derivative')", (digest,)
        )
        conn.execute(
            "INSERT INTO derivation VALUES (?, ?, ?, 't')", (digest, made[0], json.dumps(inputs))
        )
    return digest


def plays(voice: str, digest: str = "", role: str = "", **more: Any) -> dict[str, Any]:
    """A voice of a take, as its report has it."""
    asked = {"role": role} if role else {}
    return {"voice": voice, "sound": "x.wav", "hash": digest, "request": asked, **more}


@pytest.mark.req("REQ-REL-03")
def test_a_download_is_credited_by_its_title_maker_licence_and_short_link(
    conn: sqlite3.Connection,
) -> None:
    fetched(conn, "a" * 64, "380651", "Light rain on street.wav")
    fetched(conn, "b" * 64, "12", "Bus", licence="cc-by", terms=BY, site="archive")
    report = {"kit": [plays("rain", "a" * 64, "place"), plays("bus", "b" * 64, "place")]}
    rain, bus = credits.recordings(report, conn)
    assert rain == Recording(
        ("Atmosphere",), "Light rain on street.wav", "Maker", "Freesound",
        "https://freesound.org/s/380651/", "cc0", "https://creativecommons.org/publicdomain/zero/1.0/",
    )  # fmt: skip
    assert rain.licence_name == "public domain (CC0)"
    assert (bus.site, bus.link) == ("the Internet Archive", "https://archive.example/12")
    assert bus.licence_name == "CC BY 4.0"
    assert credits.unreleasable([rain, bus]) == []


@pytest.mark.req("REQ-REL-03")
@pytest.mark.req("REQ-CAT-06")
def test_what_mph_made_is_credited_by_what_it_was_made_from_and_each_file_once(
    conn: sqlite3.Connection,
) -> None:
    song = fetched(conn, "a" * 64, "7", "A choir")
    trimmed = made_from(conn, "c" * 64, made_from(conn, "b" * 64, song))
    kit = [
        plays("choir", trimmed, "vocal"),
        plays("choir_far", trimmed, "vocal"),
        plays("pad", song, "pad"),
        plays("kick", role="kick", sound="mph_kick909"),  # a synth is no recording
    ]
    (found,) = credits.recordings({"kit": kit}, conn)
    assert (found.title, found.plays) == ("A choir", ("Voice", "Pad"))


@pytest.mark.req("REQ-REL-03")
def test_ones_own_sound_is_its_name_its_pack_and_what_it_is_and_no_path(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    labels = [("role", "conga"), ("form", "loop"), ("bpm", "120"), ("key", "A:minor")]
    lib = tmp_path / "private" / "lib"
    (lib / "Latin Pack" / "Loops").mkdir(parents=True)
    loop = add_sample(conn, lib, "Latin Pack/Loops/Tumbao 3.wav", labels, licence="commercial-pack")
    hit = add_sample(conn, lib, "Slap.wav", [("role", "conga"), ("form", "oneshot"), ("bpm", "99")])
    report = {"kit": [plays("congas", loop, "conga"), plays("slap", hit, "conga")]}
    tumbao, slap = credits.recordings(report, conn)
    assert tumbao == Recording(
        ("Congas",), "Tumbao 3", licence="commercial-pack", pack="Latin Pack",
        kind="congas loop, 120 BPM, A minor",
    )  # fmt: skip
    assert (slap.title, slap.pack, slap.kind) == ("Slap", "", "congas one-shot")
    assert "private" not in repr((tumbao, slap))
    assert credits.unreleasable([tumbao, slap]) == []


@pytest.mark.req("REQ-REL-11")
@pytest.mark.req("REQ-REL-12")
def test_a_sound_is_said_in_words_with_what_mph_made_of_it(conn: sqlite3.Connection) -> None:
    song = fetched(conn, "a" * 64, "7", "A choir")
    part = {"model": "htdemucs_ft", "part": "vocals"}
    voices = made_from(conn, "b" * 64, song, recipe="stems", params=part)
    line = made_from(conn, "c" * 64, voices, params={"start": 1.5, "end": 3})

    def played_as(digest: str) -> File:
        return File("choir", "samples/choir/x.wav", digest, "x", None, "unknown")

    one, steps = credits.of(conn, played_as(line))
    assert (one.title, one.by, steps) == ("A choir", "Maker", ("1.5 to 3 s", "the vocals"))
    assert credits.said(conn, played_as(line)) == (
        '1.5 to 3 s of the vocals of "A choir" by Maker, Freesound, public domain (CC0), '
        "https://freesound.org/s/7/"
    )
    assert credits.said(conn, played_as(song)).startswith('"A choir" by Maker, Freesound')
    assert credits.said(None, played_as(line)) == '"x", unknown'  # no catalogue to ask


@pytest.mark.req("REQ-TRK-05")
@pytest.mark.req("REQ-MST-04")
def test_a_report_has_the_licence_of_the_file_that_a_credit_names(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    """A trim was listed as unknown, so a take that played one of a free recording was marked
    as private."""
    choir = fetched(conn, "a" * 64, "7", "A choir")
    part = {"model": "htdemucs_ft", "part": "vocals"}
    voices = made_from(conn, "b" * 64, choir, recipe="stems", params=part)
    line = made_from(conn, "c" * 64, voices, params={"start": 1.5, "end": 3})
    loop = add_sample(conn, tmp_path / "lib", "Loop.wav", [], licence="commercial-pack")
    cut = made_from(conn, "d" * 64, loop)
    for made, licence, came_from in ((line, "cc0", choir), (cut, "commercial-pack", loop)):
        assert kit.licensed(conn, made) == (licence, came_from)
        assert credits.in_catalogue(conn, made)[0].licence == kit.licence_of(conn, made) == licence
    gone = made_from(conn, "e" * 64, "f" * 64)  # what it was made from left the catalogue
    assert kit.licensed(conn, gone) == ("unknown", "f" * 64)


@pytest.mark.req("REQ-REL-03")
@pytest.mark.req("REQ-CAT-07")
def test_a_sound_that_may_not_be_released_is_named(conn: sqlite3.Connection) -> None:
    terms = "https://creativecommons.org/licenses/by-nc/3.0/"
    fetched(conn, "a" * 64, "9", "Tram", licence="cc-by-nc", terms=terms)
    kit = [
        plays("tram", "a" * 64, "place"),
        plays("vox", "d" * 64, sound="Gone.wav", licence="unknown"),
    ]
    found = credits.recordings({"kit": kit}, conn)
    assert credits.unreleasable(found) == [
        '"Tram" by Maker (atmosphere) has a licence that doesn\'t allow a release: CC BY-NC 3.0, '
        "https://freesound.org/s/9/",
        '"Gone" (other) has a licence that doesn\'t allow a release: unknown',
    ]
    assert credits.recordings({"kit": kit[1:]}, None)[0].title == "Gone"  # with no catalogue


@pytest.mark.req("REQ-REL-03")
def test_synths_and_plug_ins_are_named_by_what_they_play() -> None:
    surge: dict[str, Any] = {
        "turned": {"cutoff": 0.4},
        "sound": "Surge XT: Basses/Acid Classic.fxp",
    }
    kit = [
        plays("kick", sound="mph_kick909", role="kick"),
        plays("bass", role="bass", **surge),
        plays("bass_low", role="sub", **surge),
        plays("lead", role="lead", turned={}, sound="Another synth"),
        plays("weather", sound="mph_weather"),
    ]
    assert credits.synths({"kit": kit}) == ("Kick", "Atmosphere")
    assert credits.plugins({"kit": kit}) == [
        Instrument(("Bass", "Sub bass"), "Surge XT", "Acid Classic"),
        Instrument(("Lead",), "Another synth"),
    ]
    assert credits.in_words(("Kick", "Hats", "Sub bass")) == "Kick, hats and sub bass"
    assert credits.in_words(("Voice",)) == "Voice"
