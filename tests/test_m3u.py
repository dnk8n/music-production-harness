"""Playlists for a music player (spec/components/release.md, REQ-REL-12)."""

from __future__ import annotations

from pathlib import Path

import pytest

from mph import m3u
from mph.m3u import Playlist, Track

HERE = Path("/Users/someone/Music")


@pytest.mark.req("REQ-REL-12")
def test_a_playlist_says_of_each_file_what_a_player_shows_and_what_its_user_wants_to_know() -> None:
    made = Playlist(
        "Night bus",
        (
            Track(
                HERE / "rain.wav", "Night rain", "maker", 61.4, "Recordings", ("plays: Rain", "CC0")
            ),
            Track(HERE / "slap.wav", "Slap", seconds=0.3, group="Recordings"),
            Track(HERE / "stems" / "rain.wav", "Rain", group="Stems"),
        ),
        album="The night",
        artist="The Whole Project",
        picture=Path("/Users/someone/Cover art.jpg"),
        first=("for you alone",),
        last=("its song: /Users/someone/bus.xrns",),
    )
    of_each = (
        "#EXTALB:The night\n#EXTART:The Whole Project\n"
        "#EXTALBUMARTURL:file:///Users/someone/Cover%20art.jpg\n"
    )
    assert m3u.written(made) == (
        "#EXTM3U\n#PLAYLIST:Night bus\n# for you alone\n\n#EXTGRP:Recordings\n\n"
        f"# plays: Rain\n# CC0\n{of_each}#EXTINF:61,maker - Night rain\n{HERE}/rain.wav\n\n"
        f"{of_each}#EXTINF:1,Slap\n{HERE}/slap.wav\n\n"  # a player that reads 0 may pass it over
        f"#EXTGRP:Stems\n\n{of_each}#EXTINF:-1,Rain\n{HERE}/stems/rain.wav\n\n"
        "# its song: /Users/someone/bus.xrns\n"
    )


@pytest.mark.req("REQ-REL-12")
def test_every_file_is_one_line_that_a_player_reads_as_a_file() -> None:
    odd = [
        "Ciudad de México.wav",  # as it is: the file is UTF-8
        "two\nlines.wav",
        "a\u2028line of its own.wav",  # which some readers take for the end of one
        "a space at the end ",
    ]
    made = Playlist("Odd names", tuple(Track(HERE / name, f"called {name}") for name in odd))
    text = m3u.written(made)
    assert m3u.files(text) == [
        f"{HERE}/Ciudad de México.wav",
        f"file://{HERE}/two%0Alines.wav",
        f"file://{HERE}/a%E2%80%A8line%20of%20its%20own.wav",
        f"file://{HERE}/a%20space%20at%20the%20end%20",
    ]
    assert "#EXTINF:-1,called two lines.wav\n" in text
