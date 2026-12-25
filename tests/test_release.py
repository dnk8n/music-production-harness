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
    assert release.missing(found) == ["genre", "key", "artwork"]


@pytest.mark.req("REQ-MST-12")
def test_an_empty_value_says_that_a_field_doesnt_apply() -> None:
    found = said({"mix": "", "artist": "", "bpm": 127.5, "key": "F# major", "title": ""})
    assert release.title(found) == "The night bus, whole"  # a track always has a title
    assert found["artist"] == Said("", "table 0")
    assert "artist" not in release.missing(found)  # somebody said that there is none
    texts = release.texts(found)
    assert (texts["TBPM"], texts["TKEY"]) == ("127.5", "F#")
    assert "TPE1" not in texts  # and there is no stand-in for it
    assert "artist" in release.missing(said())
    assert release.short_key("Eb minor") == "Ebm"


@pytest.mark.req("REQ-MST-12")
def test_what_is_for_the_page_stays_out_of_the_file() -> None:
    page = {"about": "A bus.\nAt night.", "tags": "electro, dub", "credits": "Mixed by nobody"}
    found = said(page)
    assert {name: found[name].value for name in release.PAGE} == page
    assert set(release.texts(found)) == {"TIT2", "TBPM"}


@pytest.mark.req("REQ-MST-12")
def test_a_table_is_checked_field_by_field() -> None:
    raw = {
        "artist": 3,
        "colour": "red",
        "year": 26,
        "bpm": True,
        "key": "H minor",
        "label": "Two\nlines",
        "BM-ONE-00": {"title": "One", "track": "first"},
        "BM-TWO-00": {"title": "Two"},
    }
    found = release.problems(raw, tracks=["BM-ONE-00"])
    told = "\n".join(found)
    assert len(found) == 8
    assert "[release]: artist is a text" in told
    assert "[release]: unknown field 'colour' (it takes title, artist," in told
    assert "and a table for each of BM-ONE-00)" in told
    assert "[release]: year is a number from 1000 to 9999" in told
    assert "[release]: bpm is a number from 20 to 400" in told
    assert '[release]: key is one such as "A minor"' in told
    assert "[release]: label is one line" in told
    assert "[release.BM-ONE-00]: track is a number from 1 to 999" in told
    assert "unknown field 'BM-TWO-00'" in told  # no such track in the project
    assert release.problems("Someone") == ['[release] is a table such as artist = "..."']
    assert release.problems({"artist": "Someone", "track": 2, "key": "C minor"}) == []
    assert release.problems(dict.fromkeys(release.FIELDS, "")) == []  # none of them applies


@pytest.mark.req("REQ-MST-12")
@pytest.mark.parametrize(
    ("name", "text", "value", "wrong"),
    [
        ("bpm", "128", 128, ""),
        ("bpm", "127,5", 127.5, ""),
        ("bpm", "fast", "fast", "is a number from 20 to 400"),
        ("bpm", "nan", None, "is a number from 20 to 400"),
        ("year", "", "", ""),
        ("title", "128", "128", ""),
        ("key", "A min", "A min", 'is one such as "A minor" or "F# major"'),
    ],
)
def test_what_a_person_types_is_read_as_a_table_has_it(
    name: str, text: str, value: object, wrong: str
) -> None:
    read = release.read(name, text)
    assert value is None or (read == value and type(read) is type(value))
    assert release.wrong(name, read) == wrong
