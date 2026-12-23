"""What a finished track says about itself (spec/components/mastering.md, REQ-MST-12)."""

from __future__ import annotations

from typing import Any

import pytest

from mph import release
from mph.release import Said

KNOWN = {
    "title": Said("The night bus, whole", "its score"),
    "mix": Said("Club master", "its loudness"),
    "bpm": Said("128", "its score"),
}


def said(*tables: dict[str, Any]) -> dict[str, Said]:
    return release.said([(f"table {n}", table) for n, table in enumerate(tables)], KNOWN)


@pytest.mark.req("REQ-MST-12")
def test_the_nearest_table_wins_and_mph_fills_in_what_it_knows() -> None:
    found = said({"title": "Night bus"}, {"title": "Another", "artist": "Someone", "track": 3})
    assert found["title"] == Said("Night bus", "table 0")
    assert (found["artist"], found["track"]) == (Said("Someone", "table 1"), Said("3", "table 1"))
    assert found["bpm"] == KNOWN["bpm"]  # nobody said another
    assert release.title(found) == "Night bus (Club master)"
    assert release.texts(found) == {
        "TIT2": "Night bus (Club master)",
        "TPE1": "Someone",
        "TRCK": "3",
        "TBPM": "128",
    }
    assert release.missing(found) == ["album", "label", "genre", "key", "artwork"]


@pytest.mark.req("REQ-MST-12")
def test_an_empty_text_leaves_a_field_out_and_only_the_artist_has_a_stand_in() -> None:
    found = said({"mix": "", "artist": "", "bpm": 127.5, "key": "F# major"})
    assert release.title(found) == "The night bus, whole"
    assert found["artist"].value == "Unknown Artist" and "artist" in release.missing(found)
    texts = release.texts(found)
    assert (texts["TBPM"], texts["TKEY"], texts["TPE1"]) == ("127.5", "F#", "Unknown Artist")
    assert release.short_key("Eb minor") == "Ebm"


@pytest.mark.req("REQ-MST-12")
def test_a_table_is_checked_field_by_field() -> None:
    raw = {
        "artist": 3,
        "colour": "red",
        "year": 26,
        "bpm": True,
        "key": "H minor",
        "BM-ONE-00": {"title": "One", "track": "first"},
        "BM-TWO-00": {"title": "Two"},
    }
    found = release.problems(raw, tracks=["BM-ONE-00"])
    told = "\n".join(found)
    assert len(found) == 7
    assert "[release]: artist is a text" in told
    assert "[release]: unknown field 'colour' (it takes title, artist," in told
    assert "and a table for each of BM-ONE-00)" in told
    assert "[release]: year is a number from 1000 to 9999" in told
    assert "[release]: bpm is a number from 20 to 400" in told
    assert '[release]: key is one such as "A minor"' in told
    assert "[release.BM-ONE-00]: track is a number from 1 to 999" in told
    assert "unknown field 'BM-TWO-00'" in told  # no such track in the project
    assert release.problems("Someone") == ['[release] is a table such as artist = "..."']
    assert release.problems({"artist": "Someone", "track": 2, "key": "C minor"}) == []
