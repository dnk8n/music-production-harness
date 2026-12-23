"""The text for a track's Bandcamp page (spec/components/release.md: REQ-REL-02,
REQ-REL-03, REQ-REL-04)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from mph import checkout
from mph.bench import bandcamp
from mph.bench.bandcamp import Made
from mph.bench.credits import Instrument, Recording
from mph.proc import Result
from mph.release import Said
from tests.fakes import FakeRunner

SETART = "https://github.com/dnk8n/setart"
ZERO = "https://creativecommons.org/publicdomain/zero/1.0/"
COMMIT = "767a591d47e0cd78226bdb1ff2989d0e105175b4"
AT = f"https://github.com/someone/music-production-harness/blob/{COMMIT[:7]}"


def says(**fields: str) -> dict[str, Said]:
    return {name: Said(value, "typed") for name, value in fields.items()}


def sound(plays: str, title: str, number: int = 1, **more: Any) -> Recording:
    known = {"by": "Maker", "site": "Freesound", "licence": "cc0", "terms": ZERO}
    return Recording((plays,), title, link=f"https://freesound.org/s/{number}/", **(known | more))


@pytest.mark.req("REQ-REL-02")
@pytest.mark.req("REQ-REL-03")
def test_the_whole_text_of_a_track_made_in_supercollider() -> None:
    made = Made(
        recordings=[
            sound("Voice", "All aboard", 1),
            sound("Atmosphere", "Rain", 2),
            sound("Voice", "Mind the gap", 3),
            sound("Bell", "Chime", 4, licence="cc-by", terms="https://creativecommons.org/licenses/by/4.0/"),
            Recording(
                ("Congas",),
                "Tumbao 3",
                licence="commercial-pack",
                pack="Latin Pack",
                kind="congas loop, 120 BPM",
            ),
            Recording(("Kalimba",), "Kitchen take", licence="own"),
            Recording(("Live drums",), "Old break", licence="public-domain"),
            Recording(("Horns",), "Somebody's", licence="private"),
        ],
        synths=("Kick", "Hats", "Acid line"),
        synth_code=f"{AT}/synthdefs.scd",
        brief=f"{AT}/brief.toml",
        score=f"{AT}/BM-X-01.toml",
    )  # fmt: skip
    found = says(
        title="Night bus", about="A bus.\nAt night.", genre="Electro", bpm="128", key="C minor"
    )
    assert (
        bandcamp.text(found, 330.6, made, SETART)
        == f"""\
A bus.
At night.

Electro, 128 BPM, C minor, 5:31

Recordings from Freesound, public domain (CC0):
- Voice: "All aboard" by Maker, https://freesound.org/s/1/
- Voice: "Mind the gap" by Maker, https://freesound.org/s/3/
- Atmosphere: "Rain" by Maker, https://freesound.org/s/2/

Recordings from Freesound, CC BY 4.0:
- Bell: "Chime" by Maker, https://freesound.org/s/4/
- Licence: https://creativecommons.org/licenses/by/4.0/

Recordings from sample packs:
- Congas: "Tumbao 3" from Latin Pack, congas loop, 120 BPM

Recordings of my own:
- Kalimba: "Kitchen take"

Recordings, public domain:
- Live drums: "Old break"

Recordings:
- Horns: "Somebody's"

Synthesised in SuperCollider:
- Kick, hats and acid line
- Code: {AT}/synthdefs.scd

The track as text:
- Brief: {AT}/brief.toml
- Score: {AT}/BM-X-01.toml

Cover: drawn from the track by Setart, {SETART}
"""
    )


@pytest.mark.req("REQ-REL-02")
def test_the_text_of_a_track_made_in_renoise() -> None:
    plugged = [
        Instrument(("Bass", "Lead"), "Surge XT", "Acid Classic"),
        Instrument(("Pad",), "Vital"),
    ]
    made = Made(renoise="3.5.4", plugins=plugged)
    assert bandcamp.text(says(title="Night bus", bpm="128"), 60, made) == (
        "128 BPM, 1:00\n\nArranged and mixed in Renoise 3.5.4, with:\n"
        '- Bass and lead: Surge XT, from its patch "Acid Classic"\n- Pad: Vital\n'
    )
    assert "Renoise 3.5.4\n" in bandcamp.text(says(title="Night bus"), 60, Made(renoise="3.5.4"))


@pytest.mark.req("REQ-REL-02")
def test_what_isnt_there_leaves_nothing_behind() -> None:
    bare = bandcamp.text(says(title="Night bus", about="", genre="", key="", bpm=""), 59.6, Made())
    assert bare == "1:00\n"
    unread = bandcamp.text(says(title="Night bus"), 61, Made(synths=("Kick",)))
    assert unread == "1:01\n\nSynthesised in SuperCollider:\n- Kick\n"  # no code to link to


@pytest.mark.req("REQ-REL-02")
def test_a_take_that_isnt_rendered_yet_has_no_length() -> None:
    assert bandcamp.text(says(title="Night bus", bpm="128"), 0, Made()) == "128 BPM\n"


OWN = "A bus.\n\nElectro, 5:31\n\nSynthesised in SuperCollider:\n- Kick\n"
REST = OWN.removeprefix("A bus.\n\n")


@pytest.mark.req("REQ-REL-05")
@pytest.mark.parametrize(
    ("typed", "text", "about"),
    [
        (OWN, "", "A bus."),
        (f"\n{OWN}\n\n", "", "A bus."),  # a gap at an end changes nothing
        (f"Rain.\n\nAt night.\n\n{REST}", "", "Rain.\n\nAt night."),
        (REST, "", ""),  # it is about nothing, then
        (OWN.replace("Kick", "Kick, by me"), OWN.replace("Kick", "Kick, by me"), "A bus."),
        ("Just this.", "Just this.\n", "A bus."),
        ("", "\n", "A bus."),
    ],
)
def test_the_credits_follow_the_track_when_only_the_first_words_were_changed(
    typed: str, text: str, about: str
) -> None:
    assert bandcamp.changed(typed, OWN, "A bus.") == (text, about)


@pytest.mark.req("REQ-REL-05")
def test_a_track_that_was_about_nothing_can_be_about_something() -> None:
    assert bandcamp.changed(f"A bus.\n\n{REST}", REST, "") == ("", "A bus.")
    assert bandcamp.changed(REST, REST, "") == ("", "")


@pytest.mark.req("REQ-REL-02")
def test_bandcamps_tags_are_the_users_or_else_the_genre() -> None:
    assert bandcamp.tags(says(genre="Electro", tags="electro, dub techno")) == "electro, dub techno"
    assert bandcamp.tags(says(genre="Electro")) == "Electro"
    assert bandcamp.tags(says(genre="Electro", tags="")) == ""  # emptied, so there are none
    assert bandcamp.tags({}) == ""


def on_github(*there: str) -> FakeRunner:
    """A checkout of a fork, whose commit was pushed with the files ``there``."""

    def git(argv: Sequence[str]) -> Result:
        if "get-url" in argv:
            return Result(0, "git@github.com:someone/music-production-harness.git\n")
        if "--contains" in argv:
            return Result(0, "  origin/main\n")
        return Result(0, "blob\n") if argv[-1].endswith(there) else Result(128)

    return FakeRunner(responses={"git": git})


@pytest.mark.req("REQ-REL-04")
def test_it_links_to_the_track_as_it_was_where_anyone_can_open_it() -> None:
    report: dict[str, Any] = {
        "id": "BM-ACL-05",
        "engine": "supercollider",
        "checkout": {"commit": COMMIT, "uncommitted": False},
        "kit": [{"voice": "kick", "sound": "mph_kick909", "hash": ""}],
    }
    made = bandcamp.made(report, None, on_github("brief.toml", "BM-ACL-05.toml", "synthdefs.scd"))
    folder = f"{AT}/examples/projects/acid-clave"
    assert (made.brief, made.score) == (f"{folder}/brief.toml", f"{folder}/BM-ACL-05.toml")
    assert made.synth_code == f"{AT}/src/mph/bench/synthdefs.scd"
    assert made.renoise == "" and made.synths == ("Kick",)
    no_brief = bandcamp.made(report, None, on_github("BM-ACL-05.toml"))
    assert (no_brief.brief, no_brief.score) == ("", f"{folder}/BM-ACL-05.toml")
    changed = {**report, "checkout": {"commit": COMMIT, "uncommitted": True}}
    for taken, runner in (
        (changed, on_github("toml")),
        ({**report, "checkout": None}, on_github("toml")),
    ):
        found = bandcamp.made(taken, None, runner)  # the files there may not be what it played
        assert (found.brief, found.score, found.synth_code) == ("", "", "")
        assert "http" not in bandcamp.text(says(title="Acid clave"), 60, found)


@pytest.mark.req("REQ-REL-02")
def test_a_renoise_take_says_which_renoise() -> None:
    report = {"id": "BM-ACL-05", "engine": "renoise", "tools": {"renoise": "3.5.4"}, "kit": []}
    assert bandcamp.made(report, None, FakeRunner()).renoise == "3.5.4"


@pytest.mark.req("REQ-REL-02")
def test_nothing_in_it_needs_markdown_to_be_read(tmp_path: Path) -> None:
    """Bandcamp shows a description as it is typed."""
    assert bandcamp.SYNTHS.is_file() and bandcamp.SYNTHS.is_relative_to(checkout.ROOT)
    made = Made(
        [sound("Voice", "All aboard")],
        ("Kick",),
        "https://a.example/x",
        brief="https://a.example/y",
    )
    text = bandcamp.text(says(title="Night bus", about="A bus."), 60, made, SETART)
    assert not re.search(r"\*\*|\]\(|^#|`|\|", text, re.MULTILINE)
